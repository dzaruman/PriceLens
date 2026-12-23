from __future__ import annotations

import ctypes
import time

VK_SHIFT = 0x10
VK_CONTROL = 0x11
VK_MENU = 0x12
VK_LWIN = 0x5B
VK_RWIN = 0x5C
VK_C = 0x43
KEYEVENTF_KEYUP = 0x0002


def read_text() -> str | None:
    try:
        import win32clipboard
    except Exception:
        return None
    for _ in range(5):
        try:
            win32clipboard.OpenClipboard()
        except Exception:
            time.sleep(0.01)
            continue
        try:
            if win32clipboard.IsClipboardFormatAvailable(win32clipboard.CF_UNICODETEXT):
                data = win32clipboard.GetClipboardData(win32clipboard.CF_UNICODETEXT)
                return str(data) if data else None
            return None
        except Exception:
            return None
        finally:
            try:
                win32clipboard.CloseClipboard()
            except Exception:
                pass
    return None


def write_text(text: str) -> bool:
    try:
        import win32clipboard
    except Exception:
        return False
    for _ in range(5):
        try:
            win32clipboard.OpenClipboard()
        except Exception:
            time.sleep(0.01)
            continue
        try:
            win32clipboard.EmptyClipboard()
            win32clipboard.SetClipboardText(str(text), win32clipboard.CF_UNICODETEXT)
            return True
        except Exception:
            return False
        finally:
            try:
                win32clipboard.CloseClipboard()
            except Exception:
                pass
    return False


def _key_down(vk: int) -> bool:
    try:
        return bool(ctypes.windll.user32.GetAsyncKeyState(int(vk)) & 0x8000)
    except Exception:
        return False


def modifiers_down() -> bool:
    return any(_key_down(vk) for vk in (VK_SHIFT, VK_CONTROL, VK_MENU, VK_LWIN, VK_RWIN))


def wait_modifiers_released(timeout: float = 0.5, poll: float = 0.01, sleep=time.sleep, clock=time.monotonic) -> bool:
    deadline = clock() + max(0.0, float(timeout))
    while clock() < deadline:
        if not modifiers_down():
            return True
        sleep(poll)
    return not modifiers_down()


def send_ctrl_c() -> bool:
    try:
        user32 = ctypes.windll.user32
        for vk in (VK_MENU, VK_SHIFT):
            if _key_down(vk):
                user32.keybd_event(vk, 0, KEYEVENTF_KEYUP, 0)
        user32.keybd_event(VK_CONTROL, 0, 0, 0)
        user32.keybd_event(VK_C, 0, 0, 0)
        user32.keybd_event(VK_C, 0, KEYEVENTF_KEYUP, 0)
        user32.keybd_event(VK_CONTROL, 0, KEYEVENTF_KEYUP, 0)
        return True
    except Exception:
        return False


def fetch_item_text(
    timeout: float = 0.8,
    poll: float = 0.03,
    read=read_text,
    write=write_text,
    wait=wait_modifiers_released,
    send=send_ctrl_c,
    sleep=time.sleep,
    clock=time.monotonic,
    restore: bool = False,
) -> str | None:
    old = read() or ""
    if not write(""):
        return None
    wait()
    if not send():
        if old:
            write(old)
        return None
    deadline = clock() + max(0.0, float(timeout))
    while clock() < deadline:
        sleep(poll)
        text = read()
        if text is None:
            continue
        if text.strip():
            if restore and old:
                write(old)
            return text
    if not (read() or "").strip() and old:
        write(old)
    return None
