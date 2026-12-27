"""Сборка версионированного релиза PriceLens (onedir: exe-запускатор + файлы рядом).

Использование:
    python tools/build_release.py            # бампит patch-версию, гоняет тесты, собирает onedir-сборку
    python tools/build_release.py --no-bump  # пересобрать текущую версию без бампа
    python tools/build_release.py --publish  # после сборки загрузить zip в GitHub Releases
"""

import os
import re
import shutil
import subprocess
import sys
import zipfile
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VERSION_FILE = ROOT / "pricelens" / "version.py"
CHANGELOG_FILE = ROOT / "CHANGELOG.md"
UNRELEASED_LABEL = "Unreleased"
RELEASES_DIR = ROOT / "releases"
BUILD_DIR = ROOT / "build" / "pyinstaller"
DIST_DIR = ROOT / "build" / "dist"
EXE_NAME = "PriceLens.exe"
DIST_NAME = "PriceLens"
RUNTIME_DATA = ("config.json", "cache", "assets", CHANGELOG_FILE.name)
DEFAULT_UPDATE_REPO = "dzaruman/PriceLens"
ZIP_EXCLUDED = ("overlay.log", "update.log", ".update", "debug")
CACHE_ZIP_INCLUDE = (
    "ru_names.json",
    "icons",
    "mod_stats.json",
    "base_types.json",
    "mod_translations.json",
    "trade2_bases.json",
)
CACHE_COPY_EXCLUDE = ("zh_names.json",)

_VERSION_RE = re.compile(r'__version__\s*=\s*"(\d+)\.(\d+)\.(\d+)"')


def read_version(path: Path = VERSION_FILE) -> str:
    text = Path(path).read_text(encoding="utf-8")
    match = _VERSION_RE.search(text)
    if not match:
        raise ValueError(f"Не найдена версия в {path}")
    return ".".join(match.groups())


def write_version(version: str, path: Path = VERSION_FILE) -> None:
    target = Path(path)
    try:
        text = target.read_text(encoding="utf-8")
    except OSError:
        text = ""
    if re.search(r"^__version__\s*=.*$", text, flags=re.M):
        text = re.sub(r"^__version__\s*=.*$", f'__version__ = "{version}"', text, count=1, flags=re.M)
    else:
        text = f'__version__ = "{version}"\n' + text
    target.write_text(text, encoding="utf-8")


def bump_patch(version: str) -> str:
    major, minor, patch = (int(part) for part in version.split("."))
    return f"{major}.{minor}.{patch + 1}"


_CHANGELOG_HEADING_RE = re.compile(r"^## \[(?P<label>[^\]]+)\]")
_CHANGELOG_PLAIN_HEADING_RE = re.compile(r"^##\s+(?!\[).+")


def _section_bounds(lines: list[str], label: str) -> tuple[int, int] | None:
    """Индексы строки заголовка секции и следующего заголовка (или конца файла)."""
    start = None
    for index, line in enumerate(lines):
        match = _CHANGELOG_HEADING_RE.match(line)
        if not match:
            continue
        if start is not None:
            return start, index
        if match.group("label") == label:
            start = index
    if start is None:
        return None
    return start, len(lines)


def _section_body(lines: list[str], start: int, end: int) -> list[str]:
    body = list(lines[start + 1:end])
    while body and not body[0].strip():
        body.pop(0)
    while body and not body[-1].strip():
        body.pop()
    return body


def move_unreleased_to_version(version: str, date_str: str, path: Path = CHANGELOG_FILE) -> bool:
    """Перенести содержимое раздела Unreleased в раздел новой версии.

    Возвращает False, если changelog отсутствует или раздел Unreleased пуст.
    """
    path = Path(path)
    if not path.exists():
        return False
    lines = path.read_text(encoding="utf-8").splitlines()
    bounds = _section_bounds(lines, UNRELEASED_LABEL)
    if bounds is None:
        return False
    start, end = bounds
    body = _section_body(lines, start, end)
    if not body:
        return False
    if _section_bounds(lines, version) is not None:
        raise ValueError(f"Раздел версии {version} уже есть в {path}")
    block = ["", f"## [{version}] - {date_str}", ""] + body + [""]
    updated = lines[:start + 1] + block + lines[end:]
    path.write_text("\n".join(updated).rstrip("\n") + "\n", encoding="utf-8")
    return True


def changelog_notes(version: str, path: Path = CHANGELOG_FILE) -> str:
    """Текст раздела changelog для версии (для описания GitHub-релиза).

    Для плоского changelog без версий возвращает весь раздел изменений.
    """
    path = Path(path)
    if not path.exists():
        return ""
    lines = path.read_text(encoding="utf-8").splitlines()
    bounds = _section_bounds(lines, version)
    if bounds is not None:
        start, end = bounds
        return "\n".join(_section_body(lines, start, end))
    start = next((i for i, line in enumerate(lines) if _CHANGELOG_PLAIN_HEADING_RE.match(line)), None)
    if start is None:
        return ""
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("## ")), len(lines))
    return "\n".join(_section_body(lines, start, end))


def _run(cmd: list[str]) -> int:
    print("$", " ".join(cmd), flush=True)
    return subprocess.run(cmd, cwd=str(ROOT)).returncode


def _dir_size_mb(path: Path) -> float:
    return sum(p.stat().st_size for p in path.rglob("*") if p.is_file()) / (1024 * 1024)


def copy_runtime_data(src_root: Path, release_dir: Path) -> list[str]:
    copied: list[str] = []
    for name in RUNTIME_DATA:
        src = Path(src_root) / name
        dst = Path(release_dir) / name
        if not src.exists():
            continue
        if src.is_dir():
            if dst.exists():
                shutil.rmtree(dst)
            shutil.copytree(src, dst)
            for excluded in CACHE_COPY_EXCLUDE:
                extra = dst / excluded
                if extra.exists():
                    extra.unlink()
        else:
            if dst.exists():
                dst.unlink()
            shutil.copy2(src, dst)
        copied.append(name)
    return copied


def create_release_zip(release_dir: Path, zip_path: Path) -> Path:
    release_dir = Path(release_dir)
    zip_path = Path(zip_path)
    zip_path.parent.mkdir(parents=True, exist_ok=True)
    if zip_path.exists():
        zip_path.unlink()
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for path in sorted(release_dir.rglob("*")):
            if not path.is_file():
                continue
            rel = path.relative_to(release_dir)
            if rel.parts and rel.parts[0] in ZIP_EXCLUDED:
                continue
            if rel.parts and rel.parts[0] == "cache":
                if len(rel.parts) < 2 or rel.parts[1] not in CACHE_ZIP_INCLUDE:
                    continue
            archive.write(path, rel.as_posix())
    return zip_path


def swap_directory(staged: Path, target: Path) -> None:
    """Заменить папку target заранее подготовленной staged, не ломая target при ошибке.

    Если target занята (например, из неё запущен PriceLens.exe), переименование
    завершится ошибкой OSError, а прежняя папка останется на месте целиком.
    """
    staged = Path(staged)
    target = Path(target)
    backup = target.with_name(f".{target.name}.old-{os.getpid()}")
    if backup.exists():
        shutil.rmtree(backup, ignore_errors=True)
    if not target.exists():
        staged.rename(target)
        return
    target.rename(backup)
    try:
        staged.rename(target)
    except OSError:
        backup.rename(target)
        raise
    shutil.rmtree(backup, ignore_errors=True)
    if backup.exists():
        print(
            f"Старая папка релиза осталась: {backup} — удалите её вручную после закрытия PriceLens.",
            file=sys.stderr,
        )


def install_release_dir(built_dir: Path, release_dir: Path, runtime_root: Path) -> list[str]:
    """Подготовить релиз во временной папке и безопасно заменить им папку релиза."""
    built_dir = Path(built_dir)
    release_dir = Path(release_dir)
    runtime_root = Path(runtime_root)
    release_dir.parent.mkdir(parents=True, exist_ok=True)
    staging = release_dir.with_name(f".{release_dir.name}.new-{os.getpid()}")
    if staging.exists():
        shutil.rmtree(staging, ignore_errors=True)
    try:
        shutil.copytree(built_dir, staging)
        copied = copy_runtime_data(runtime_root, staging)
        swap_directory(staging, release_dir)
        return copied
    finally:
        if staging.exists():
            shutil.rmtree(staging, ignore_errors=True)


def publish_github_release(
    version: str,
    zip_path: Path,
    repo: str = DEFAULT_UPDATE_REPO,
    notes: str | None = None,
) -> int:
    tag = f"v{version}"
    body = (notes or "").strip() or f"PriceLens v{version}"
    view = subprocess.run(
        ["gh", "release", "view", tag, "--repo", repo],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
    )
    if view.returncode == 0:
        rc = _run(["gh", "release", "upload", tag, str(zip_path), "--repo", repo, "--clobber"])
        if rc != 0:
            return rc
        return _run(["gh", "release", "edit", tag, "--repo", repo, "--notes", body])
    return _run(
        [
            "gh",
            "release",
            "create",
            tag,
            str(zip_path),
            "--repo",
            repo,
            "--title",
            f"PriceLens v{version}",
            "--notes",
            body,
            "--latest",
        ]
    )


def build(bump: bool = True, publish: bool = False, repo: str = DEFAULT_UPDATE_REPO) -> int:
    current = read_version()
    version = bump_patch(current) if bump else current
    changelog_before = None
    if bump:
        write_version(version)
        changelog_before = CHANGELOG_FILE.read_text(encoding="utf-8") if CHANGELOG_FILE.exists() else None
        if move_unreleased_to_version(version, date.today().isoformat()):
            print(f"CHANGELOG.md: раздел Unreleased перенесён в v{version}", flush=True)
        else:
            print(f"CHANGELOG.md: раздел Unreleased не найден или пуст — v{version} без раздела версии.", flush=True)
        print(f"Версия: {current} -> {version}", flush=True)

    def rollback() -> None:
        if not bump:
            return
        write_version(current)
        if changelog_before is not None:
            CHANGELOG_FILE.write_text(changelog_before, encoding="utf-8")

    if _run([sys.executable, "-m", "pytest", "tests", "-q"]) != 0:
        rollback()
        print("Тесты не прошли — сборка отменена, версия возвращена.", file=sys.stderr)
        return 1

    rc = _run(
        [
            sys.executable,
            "-m",
            "PyInstaller",
            "--noconfirm",
            "--onedir",
            "--noconsole",
            "--name",
            DIST_NAME,
            "--icon",
            "assets/app.ico",
            "--distpath",
            str(DIST_DIR),
            "--workpath",
            str(BUILD_DIR),
            "--hidden-import",
            "pystray._win32",
            "--collect-submodules",
            "winrt",
            "--exclude-module",
            "cv2",
            "--exclude-module",
            "numpy",
            "--exclude-module",
            "cryptography",
            "--exclude-module",
            "PIL.AvifImagePlugin",
            "main.py",
        ]
    )
    built_dir = DIST_DIR / DIST_NAME
    built_exe = built_dir / EXE_NAME
    if rc != 0 or not built_exe.exists():
        rollback()
        print("PyInstaller завершился с ошибкой — версия возвращена.", file=sys.stderr)
        return 1

    RELEASES_DIR.mkdir(parents=True, exist_ok=True)
    release_dir = RELEASES_DIR / f"PriceLens-v{version}"
    try:
        copied_runtime = install_release_dir(built_dir, release_dir, ROOT)
    except OSError as exc:
        rollback()
        print(
            f"Не удалось заменить папку релиза {release_dir}: {exc}. "
            "Если из неё запущен PriceLens.exe, закройте его и повторите сборку; прежняя папка не тронута.",
            file=sys.stderr,
        )
        return 1
    (RELEASES_DIR / "latest.txt").write_text(release_dir.name + "\n", encoding="utf-8")
    zip_path = create_release_zip(release_dir, RELEASES_DIR / f"{release_dir.name}.zip")

    root_exe = ROOT / EXE_NAME
    root_internal = ROOT / "_internal"
    built_internal = built_dir / "_internal"
    staged_exe = ROOT / f".{EXE_NAME}.new-{os.getpid()}"
    staged_internal = ROOT / f"._internal.new-{os.getpid()}"
    try:
        shutil.copy2(built_exe, staged_exe)
        if built_internal.exists():
            if staged_internal.exists():
                shutil.rmtree(staged_internal)
            shutil.copytree(built_internal, staged_internal)
        os.replace(staged_exe, root_exe)
        if staged_internal.exists():
            swap_directory(staged_internal, root_internal)
        root_note = "корневой запускатор PriceLens.exe (+ _internal) обновлён"
    except OSError as exc:
        root_note = f"корневой запускатор не обновлён ({exc.__class__.__name__}: возможно, запущен exe)"
    finally:
        for leftover in (staged_exe, staged_internal):
            if leftover.is_dir():
                shutil.rmtree(leftover, ignore_errors=True)
            elif leftover.exists():
                try:
                    leftover.unlink()
                except OSError:
                    pass

    size_mb = _dir_size_mb(release_dir)
    zip_mb = zip_path.stat().st_size / (1024 * 1024)
    print(
        f"Релиз собран: {release_dir} ({size_mb:.1f} МБ); архив: {zip_path.name} ({zip_mb:.1f} МБ); "
        f"переносимые данные: {', '.join(copied_runtime) or 'нет'}; {root_note}",
        flush=True,
    )
    notes = changelog_notes(version)
    if publish:
        print(f"Публикую v{version} в {repo}...", flush=True)
        rc = publish_github_release(version, zip_path, repo, notes=notes)
        if rc != 0:
            print("Публикация релиза не удалась.", file=sys.stderr)
            return rc
    return 0


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    repo = DEFAULT_UPDATE_REPO
    if "--repo" in args:
        index = args.index("--repo")
        if index + 1 < len(args):
            repo = args[index + 1]
    return build(bump="--no-bump" not in args, publish="--publish" in args, repo=repo)


if __name__ == "__main__":
    raise SystemExit(main())
