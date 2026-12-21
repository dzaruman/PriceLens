import sys

from pricelens.app import PROJECT_ROOT, run


def _ensure_logs() -> None:
    if sys.stdout is not None and sys.stderr is not None:
        return
    try:
        log = open(PROJECT_ROOT / "overlay.log", "a", encoding="utf-8", buffering=1)
    except OSError:
        return
    if sys.stdout is None:
        sys.stdout = log
    if sys.stderr is None:
        sys.stderr = log


if __name__ == "__main__":
    _ensure_logs()
    run()
