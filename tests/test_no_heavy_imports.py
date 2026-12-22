import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_runtime_modules_do_not_import_cv2_or_numpy_at_load():
    code = (
        "import sys; "
        "import pricelens.app, pricelens.hotkey, pricelens.settings_window, pricelens.screen, pricelens.recognizer, pricelens.tray, pricelens.updater; "
        "bad = [m for m in ('cv2', 'numpy') if m in sys.modules]; "
        "print(bad); "
        "raise SystemExit(1 if bad else 0)"
    )
    result = subprocess.run(
        [sys.executable, "-c", code],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        cwd=str(ROOT),
    )
    assert result.returncode == 0, result.stdout + result.stderr
