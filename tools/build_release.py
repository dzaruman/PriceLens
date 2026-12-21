"""Сборка версионированного релиза PriceLens (onedir: exe-запускатор + файлы рядом).

Использование:
    python tools/build_release.py            # бампит patch-версию, гоняет тесты, собирает onedir-сборку
    python tools/build_release.py --no-bump  # пересобрать текущую версию без бампа
    python tools/build_release.py --publish  # после сборки загрузить zip в GitHub Releases
"""

import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VERSION_FILE = ROOT / "pricelens" / "version.py"
RELEASES_DIR = ROOT / "releases"
BUILD_DIR = ROOT / "build" / "pyinstaller"
DIST_DIR = ROOT / "build" / "dist"
EXE_NAME = "PriceLens.exe"
DIST_NAME = "PriceLens"
RUNTIME_DATA = ("config.json", "cache", "assets")
DEFAULT_UPDATE_REPO = "dzaruman/PriceLens"
ZIP_EXCLUDED = ("overlay.log", "update.log", ".update", "debug")

_VERSION_RE = re.compile(r'__version__\s*=\s*"(\d+)\.(\d+)\.(\d+)"')


def read_version(path: Path = VERSION_FILE) -> str:
    text = Path(path).read_text(encoding="utf-8")
    match = _VERSION_RE.search(text)
    if not match:
        raise ValueError(f"Не найдена версия в {path}")
    return ".".join(match.groups())


def write_version(version: str, path: Path = VERSION_FILE) -> None:
    Path(path).write_text(f'__version__ = "{version}"\n', encoding="utf-8")


def bump_patch(version: str) -> str:
    major, minor, patch = (int(part) for part in version.split("."))
    return f"{major}.{minor}.{patch + 1}"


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
            archive.write(path, rel.as_posix())
    return zip_path


def publish_github_release(version: str, zip_path: Path, repo: str = DEFAULT_UPDATE_REPO) -> int:
    tag = f"v{version}"
    view = subprocess.run(
        ["gh", "release", "view", tag, "--repo", repo],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
    )
    if view.returncode == 0:
        return _run(["gh", "release", "upload", tag, str(zip_path), "--repo", repo, "--clobber"])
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
            f"PriceLens v{version}",
            "--latest",
        ]
    )


def build(bump: bool = True, publish: bool = False, repo: str = DEFAULT_UPDATE_REPO) -> int:
    current = read_version()
    version = bump_patch(current) if bump else current
    if bump:
        write_version(version)
        print(f"Версия: {current} -> {version}", flush=True)

    if _run([sys.executable, "-m", "pytest", "tests", "-q"]) != 0:
        if bump:
            write_version(current)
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
        if bump:
            write_version(current)
        print("PyInstaller завершился с ошибкой — версия возвращена.", file=sys.stderr)
        return 1

    RELEASES_DIR.mkdir(parents=True, exist_ok=True)
    release_dir = RELEASES_DIR / f"PriceLens-v{version}"
    if release_dir.exists():
        shutil.rmtree(release_dir)
    shutil.copytree(built_dir, release_dir)
    copied_runtime = copy_runtime_data(ROOT, release_dir)
    (RELEASES_DIR / "latest.txt").write_text(release_dir.name + "\n", encoding="utf-8")
    zip_path = create_release_zip(release_dir, RELEASES_DIR / f"{release_dir.name}.zip")

    root_exe = ROOT / EXE_NAME
    root_internal = ROOT / "_internal"
    built_internal = built_dir / "_internal"
    try:
        if root_internal.exists():
            shutil.rmtree(root_internal)
        shutil.copy2(built_exe, root_exe)
        if built_internal.exists():
            shutil.copytree(built_internal, root_internal)
        root_note = "корневой запускатор PriceLens.exe (+ _internal) обновлён"
    except OSError as exc:
        root_note = f"корневой запускатор не обновлён ({exc.__class__.__name__}: возможно, запущен exe)"

    size_mb = _dir_size_mb(release_dir)
    zip_mb = zip_path.stat().st_size / (1024 * 1024)
    print(
        f"Релиз собран: {release_dir} ({size_mb:.1f} МБ); архив: {zip_path.name} ({zip_mb:.1f} МБ); "
        f"переносимые данные: {', '.join(copied_runtime) or 'нет'}; {root_note}",
        flush=True,
    )
    if publish:
        print(f"Публикую v{version} в {repo}...", flush=True)
        rc = publish_github_release(version, zip_path, repo)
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
