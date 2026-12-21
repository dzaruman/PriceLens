import ctypes
import os
from ctypes import wintypes

MUTEX_NAME = "Local\\PriceLensSingleInstance"
ERROR_ALREADY_EXISTS = 183
ALREADY_RUNNING_MESSAGE = (
    "PriceLens уже запущен.\n\n"
    "Закройте его через значок в системном трее, чтобы запустить заново."
)


class SingleInstance:
    """Не даёт запустить второй экземпляр PriceLens в текущей сессии Windows."""

    def __init__(self, name: str = MUTEX_NAME) -> None:
        self.name = name
        self._handle = None
        self._kernel32 = None

    def acquire(self) -> bool:
        if self._handle is not None:
            return True
        if os.name != "nt":
            return True
        try:
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            kernel32.CreateMutexW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR]
            kernel32.CreateMutexW.restype = wintypes.HANDLE
            kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
            kernel32.CloseHandle.restype = wintypes.BOOL
            handle = kernel32.CreateMutexW(None, False, self.name)
            already_exists = ctypes.get_last_error() == ERROR_ALREADY_EXISTS
            if not handle:
                return True
            if already_exists:
                try:
                    kernel32.CloseHandle(handle)
                except Exception:
                    pass
                return False
            self._handle = handle
            self._kernel32 = kernel32
            return True
        except Exception:
            return True

    def release(self) -> None:
        handle = self._handle
        kernel32 = self._kernel32
        self._handle = None
        self._kernel32 = None
        if handle is not None and kernel32 is not None:
            try:
                kernel32.CloseHandle(handle)
            except Exception:
                pass


def show_already_running_warning(message_box=None, text: str = ALREADY_RUNNING_MESSAGE, title: str = "PriceLens") -> None:
    box = message_box
    if box is None:
        try:
            box = ctypes.windll.user32.MessageBoxW
        except Exception:
            return
    try:
        MB_ICONWARNING = 0x30
        MB_TOPMOST = 0x40000
        box(0, text, title, MB_ICONWARNING | MB_TOPMOST)
    except Exception:
        pass
