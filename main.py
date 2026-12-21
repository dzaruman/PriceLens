import sys

from pricelens.app import PROJECT_ROOT, run
from pricelens.single_instance import SingleInstance, show_already_running_warning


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
    instance = SingleInstance()
    if not instance.acquire():
        print("PriceLens уже запущен — второй экземпляр не будет открыт.", file=sys.stderr)
        show_already_running_warning()
        raise SystemExit(0)
    try:
        run()
    finally:
        instance.release()
