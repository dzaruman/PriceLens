import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
import zipfile
from dataclasses import dataclass
from pathlib import Path

import requests

from pricelens.version import __version__

DEFAULT_REPO = "dzaruman/PriceLens"
USER_AGENT = f"PriceLens/{__version__} (+https://github.com/dzaruman/PriceLens)"
API_URL = "https://api.github.com/repos/{repo}/releases/latest"
EXE_NAME = "PriceLens.exe"
PRESERVED = ("config.json", "cache", "overlay.log", "update.log", ".update")
_VERSION_RE = re.compile(r"(\d+(?:\.\d+)*)")


def normalize_version(value: str) -> str:
    text = str(value or "").strip()
    if text[:1] in ("v", "V"):
        text = text[1:]
    return text.strip()


def version_key(value: str) -> tuple[int, ...]:
    normalized = normalize_version(value)
    match = _VERSION_RE.search(normalized)
    if not match:
        return (0,)
    parts = [int(part) for part in match.group(1).split(".")]
    while len(parts) > 1 and parts[-1] == 0:
        parts.pop()
    return tuple(parts)


def is_newer(candidate: str, current: str) -> bool:
    return version_key(candidate) > version_key(current)


@dataclass(frozen=True)
class UpdateInfo:
    version: str
    tag: str
    asset_url: str
    asset_name: str
    size: int = 0
    notes: str = ""


def parse_release(data: dict, current_version: str) -> UpdateInfo | None:
    if not isinstance(data, dict):
        return None
    tag = str(data.get("tag_name") or data.get("name") or "").strip()
    version = normalize_version(tag)
    if not version or not is_newer(version, current_version):
        return None
    assets = data.get("assets") if isinstance(data.get("assets"), list) else []
    candidates = []
    for asset in assets:
        if not isinstance(asset, dict):
            continue
        name = str(asset.get("name") or "")
        url = asset.get("browser_download_url") or asset.get("url")
        if name.lower().endswith(".zip") and url:
            candidates.append(asset)
    if not candidates:
        return None

    def priority(asset):
        name = str(asset.get("name") or "").lower()
        return (0 if name.startswith("pricelens") else 1, len(name))

    asset = sorted(candidates, key=priority)[0]
    try:
        size = int(asset.get("size") or 0)
    except (TypeError, ValueError):
        size = 0
    return UpdateInfo(
        version=version,
        tag=tag,
        asset_url=str(asset.get("browser_download_url") or asset.get("url")),
        asset_name=str(asset.get("name") or ""),
        size=size,
        notes=str(data.get("body") or ""),
    )


def resolve_update_token(config: dict | None = None) -> str:
    config = config or {}
    for key in ("GITHUB_TOKEN", "GH_TOKEN"):
        value = os.environ.get(key)
        if value:
            return value.strip()
    return str(config.get("update_token") or "").strip()


def _headers(token: str = "", accept: str = "application/vnd.github+json") -> dict:
    headers = {"User-Agent": USER_AGENT, "Accept": accept}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def check_for_update(
    current_version: str,
    repo: str = DEFAULT_REPO,
    session=None,
    token: str = "",
    timeout: int = 10,
) -> UpdateInfo | None:
    session = session or requests.Session()
    url = API_URL.format(repo=repo)
    try:
        response = session.get(url, headers=_headers(token), timeout=timeout)
    except Exception:
        return None
    if getattr(response, "status_code", 0) != 200:
        return None
    try:
        data = response.json()
    except Exception:
        return None
    return parse_release(data, current_version)


def download_asset(
    url: str,
    dest_path: str | Path,
    token: str = "",
    session=None,
    timeout: int = 60,
    chunk_size: int = 256 * 1024,
) -> Path:
    dest = Path(dest_path)
    dest.parent.mkdir(parents=True, exist_ok=True)
    session = session or requests.Session()
    headers = {"User-Agent": USER_AGENT}
    if token and str(url).startswith(("https://api.github.com/", "https://github.com/")):
        headers["Authorization"] = f"Bearer {token}"
        headers["Accept"] = "application/octet-stream"
    tmp = dest.with_name(dest.name + ".part")
    try:
        with session.get(url, headers=headers, timeout=timeout, stream=True) as response:
            response.raise_for_status()
            with open(tmp, "wb") as fh:
                for chunk in response.iter_content(chunk_size=chunk_size):
                    if chunk:
                        fh.write(chunk)
        os.replace(tmp, dest)
    except Exception:
        try:
            tmp.unlink()
        except OSError:
            pass
        raise
    return dest


def extract_update(zip_path: str | Path, dest_dir: str | Path) -> Path:
    dest = Path(dest_dir)
    dest.mkdir(parents=True, exist_ok=True)
    root = dest.resolve()
    with zipfile.ZipFile(zip_path) as archive:
        for info in archive.infolist():
            name = info.filename.replace("\\", "/")
            if not name or name.startswith("/") or ".." in Path(name).parts:
                raise ValueError(f"Недопустимый путь в архиве: {info.filename}")
            target = (dest / name).resolve()
            if target != root and root not in target.parents:
                raise ValueError(f"Недопустимый путь в архиве: {info.filename}")
            if info.is_dir():
                target.mkdir(parents=True, exist_ok=True)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(info) as src, open(target, "wb") as out:
                    shutil.copyfileobj(src, out)

    payload = dest
    if not (payload / EXE_NAME).exists():
        subdirs = [p for p in dest.iterdir() if p.is_dir() and (p / EXE_NAME).exists()]
        if len(subdirs) == 1:
            payload = subdirs[0]
    if not (payload / EXE_NAME).exists():
        raise ValueError(f"В архиве обновления нет {EXE_NAME}")
    if not (payload / "_internal").is_dir():
        raise ValueError("В архиве обновления нет папки _internal")
    return payload


def _ps_quote(value) -> str:
    return "'" + str(value).replace("'", "''") + "'"


def build_apply_script(
    staging_dir: str | Path,
    install_dir: str | Path,
    exe_name: str = EXE_NAME,
    parent_pid: int | None = None,
    version: str = "",
    preserved=PRESERVED,
    restart: bool = True,
) -> str:
    preserved_list = ", ".join(_ps_quote(name) for name in preserved)
    pid = int(parent_pid) if parent_pid is not None else 0
    restart_flag = "$true" if restart else "$false"
    return f"""$ErrorActionPreference = 'Stop'
$parentPid = {pid}
$installDir = {_ps_quote(install_dir)}
$stagingDir = {_ps_quote(staging_dir)}
$exeName = {_ps_quote(exe_name)}
$version = {_ps_quote(version)}
$preserved = @({preserved_list})
$restart = {restart_flag}
$log = Join-Path $installDir 'update.log'
function Write-UpdateLog([string]$message) {{
    try {{
        Add-Content -LiteralPath $log -Value ("{{0}} {{1}}" -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $message) -Encoding UTF8
    }} catch {{ }}
}}
try {{
    if ($parentPid -gt 0) {{
        $deadline = (Get-Date).AddSeconds(60)
        while ((Get-Process -Id $parentPid -ErrorAction SilentlyContinue) -and ((Get-Date) -lt $deadline)) {{
            Start-Sleep -Milliseconds 250
        }}
        Start-Sleep -Milliseconds 400
    }}
    Write-UpdateLog ("Начало обновления до v" + $version)
    Get-ChildItem -LiteralPath $stagingDir -Force | ForEach-Object {{
        if ($_.Name -eq 'cache') {{
            $cacheTarget = Join-Path $installDir 'cache'
            if (-not (Test-Path -LiteralPath $cacheTarget)) {{
                New-Item -ItemType Directory -Force -Path $cacheTarget | Out-Null
            }}
            $cacheKeep = @('prices.json', 'etags.json')
            Get-ChildItem -LiteralPath $_.FullName -Force | ForEach-Object {{
                if ($cacheKeep -contains $_.Name) {{ return }}
                $cacheFile = Join-Path $cacheTarget $_.Name
                if (Test-Path -LiteralPath $cacheFile) {{
                    Remove-Item -LiteralPath $cacheFile -Recurse -Force
                }}
                Move-Item -LiteralPath $_.FullName -Destination $cacheFile -Force
            }}
            return
        }}
        if ($preserved -contains $_.Name) {{ return }}
        $target = Join-Path $installDir $_.Name
        if (Test-Path -LiteralPath $target) {{
            Remove-Item -LiteralPath $target -Recurse -Force
        }}
        Move-Item -LiteralPath $_.FullName -Destination $target -Force
    }}
    Write-UpdateLog ("Обновление до v" + $version + " установлено")
}} catch {{
    Write-UpdateLog ("Ошибка обновления: " + $_.Exception.Message)
}}
try {{
    Remove-Item -LiteralPath $stagingDir -Recurse -Force -ErrorAction SilentlyContinue
}} catch {{ }}
if ($restart) {{
    try {{
        Start-Process -FilePath (Join-Path $installDir $exeName) -WorkingDirectory $installDir
    }} catch {{
        Write-UpdateLog ("Не удалось запустить приложение: " + $_.Exception.Message)
    }}
}}
try {{
    Remove-Item -LiteralPath $PSScriptRoot -Recurse -Force -ErrorAction SilentlyContinue
}} catch {{ }}
"""


def apply_update(
    staging_dir: str | Path,
    install_dir: str | Path,
    exe_name: str = EXE_NAME,
    parent_pid: int | None = None,
    version: str = "",
    spawn: bool = True,
    temp_root: str | Path | None = None,
    restart: bool = True,
) -> Path:
    script_dir = Path(tempfile.mkdtemp(prefix="pricelens_update_", dir=temp_root))
    script_path = script_dir / "apply_update.ps1"
    script = build_apply_script(
        staging_dir, install_dir, exe_name, parent_pid, version, restart=restart
    )
    script_path.write_text(script, encoding="utf-8-sig")
    if spawn:
        flags = 0
        if os.name == "nt":
            # DETACHED_PROCESS заставляет powershell -File сразу выйти, не выполнив скрипт.
            flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(
                subprocess, "CREATE_NEW_PROCESS_GROUP", 0
            )
        subprocess.Popen(
            [
                "powershell.exe",
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-WindowStyle",
                "Hidden",
                "-File",
                str(script_path),
            ],
            creationflags=flags,
            close_fds=True,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    return script_path


class UpdateManager:
    def __init__(
        self,
        current_version: str,
        repo: str = DEFAULT_REPO,
        app_dir: str | Path | None = None,
        exe_name: str = EXE_NAME,
        token: str = "",
        check_interval_minutes: float = 60,
        on_state=None,
        parent_pid: int | None = None,
        check_fn=check_for_update,
        download_fn=download_asset,
        extract_fn=extract_update,
        apply_fn=apply_update,
        session_factory=requests.Session,
    ) -> None:
        self.current_version = current_version
        self.repo = repo
        self.app_dir = Path(app_dir) if app_dir is not None else None
        self.exe_name = exe_name
        self.token = token
        self.check_interval_minutes = float(check_interval_minutes or 60)
        self.on_state = on_state
        self.parent_pid = parent_pid
        self.check_fn = check_fn
        self.download_fn = download_fn
        self.extract_fn = extract_fn
        self.apply_fn = apply_fn
        self.session_factory = session_factory
        self.status = "idle"
        self.latest: UpdateInfo | None = None
        self.error = ""
        self.last_checked = 0.0
        self._lock = threading.Lock()
        self._check_lock = threading.Lock()
        self._apply_lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._apply_thread: threading.Thread | None = None

    def snapshot(self) -> dict:
        with self._lock:
            return {
                "status": self.status,
                "latest": self.latest,
                "error": self.error,
                "last_checked": self.last_checked,
            }

    def _set_state(self, status: str, latest: UpdateInfo | None = None, error: str = "") -> None:
        with self._lock:
            self.status = status
            self.latest = latest
            self.error = error
            state = {
                "status": status,
                "latest": latest,
                "error": error,
                "last_checked": self.last_checked,
            }
        if self.on_state is not None:
            try:
                self.on_state(state)
            except Exception:
                pass

    def start(self) -> None:
        if self._thread is not None:
            return
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def _loop(self) -> None:
        self.check()
        interval = max(1.0, self.check_interval_minutes * 60.0)
        while not self._stop.wait(interval):
            self.check()

    def stop(self) -> None:
        self._stop.set()

    def check(self) -> UpdateInfo | None:
        if not self._check_lock.acquire(blocking=False):
            return None
        try:
            with self._lock:
                previous = self.latest
                busy = self.status in ("downloading", "applying")
            if not busy:
                self._set_state("checking", previous, "")
            session = self.session_factory()
            info = self.check_fn(self.current_version, self.repo, session=session, token=self.token)
            self.last_checked = time.time()
            if info is not None:
                self._set_state("available", info, "")
                return info
            if previous is not None and is_newer(previous.version, self.current_version):
                self._set_state("available", previous, "")
                return previous
            self._set_state("idle", None, "")
            return None
        except Exception as exc:
            with self._lock:
                previous = self.latest
            self._set_state("error", previous, str(exc))
            return None
        finally:
            self._check_lock.release()

    def check_async(self) -> None:
        threading.Thread(target=self.check, daemon=True).start()

    def apply_async(self, on_quit=None) -> bool:
        if not self._apply_lock.acquire(blocking=False):
            return False
        self._apply_thread = threading.Thread(target=self._apply_worker, args=(on_quit,), daemon=True)
        self._apply_thread.start()
        return True

    def _apply_worker(self, on_quit=None) -> None:
        tmp_dir = None
        try:
            with self._lock:
                info = self.latest
            if info is None:
                raise RuntimeError("Нет доступного обновления")
            if self.app_dir is None:
                raise RuntimeError("Не задана папка установки")
            self._set_state("downloading", info, "")
            tmp_dir = Path(tempfile.mkdtemp(prefix="pricelens_dl_"))
            zip_path = tmp_dir / (info.asset_name or "update.zip")
            self.download_fn(
                info.asset_url,
                zip_path,
                token=self.token,
                session=self.session_factory(),
            )
            staging = self.app_dir / ".update"
            if staging.exists():
                shutil.rmtree(staging)
            payload = self.extract_fn(zip_path, staging)
            self.apply_fn(
                payload,
                self.app_dir,
                exe_name=self.exe_name,
                parent_pid=self.parent_pid,
                version=info.version,
            )
            self._set_state("applying", info, "")
            if on_quit is not None:
                on_quit()
        except Exception as exc:
            with self._lock:
                info = self.latest
            self._set_state("error", info, str(exc))
        finally:
            if tmp_dir is not None:
                shutil.rmtree(tmp_dir, ignore_errors=True)
            self._apply_lock.release()
