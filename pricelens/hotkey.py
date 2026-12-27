from __future__ import annotations

import ctypes
import threading
import time

MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000

WM_HOTKEY = 0x0312
WM_QUIT = 0x0012
HOTKEY_ID = 0x504C

ERROR_HOTKEY_ALREADY_REGISTERED = 1409

FOREGROUND_POLL_SECONDS = 0.03
REGISTER_RETRY_SECONDS = 1.0

VK_LBUTTON = 0x01
VK_RBUTTON = 0x02
VK_MBUTTON = 0x04
VK_XBUTTON1 = 0x05
VK_XBUTTON2 = 0x06
MOUSE_VKS = (VK_LBUTTON, VK_RBUTTON, VK_MBUTTON, VK_XBUTTON1, VK_XBUTTON2)
MOUSE_NAMES = {
    VK_LBUTTON: "MOUSE1",
    VK_RBUTTON: "MOUSE2",
    VK_MBUTTON: "MOUSE3",
    VK_XBUTTON1: "MOUSE4",
    VK_XBUTTON2: "MOUSE5",
}
MOUSE_LABELS = {
    "MOUSE1": "ЛКМ",
    "MOUSE2": "ПКМ",
    "MOUSE3": "СКМ",
    "MOUSE4": "Мышь 4",
    "MOUSE5": "Мышь 5",
}

OEM_VK = {
    "OEM_3": 0xC0,
    "OEM_MINUS": 0xBD,
    "OEM_PLUS": 0xBB,
    "OEM_4": 0xDB,
    "OEM_6": 0xDD,
    "OEM_5": 0xDC,
    "OEM_1": 0xBA,
    "OEM_7": 0xDE,
    "OEM_COMMA": 0xBC,
    "OEM_PERIOD": 0xBE,
    "OEM_2": 0xBF,
}

SOLO_VKS = frozenset(
    list(OEM_VK.values())
    + [
        0x14,
        0x90,
        0x91,
        0x2C,
        0x13,
        0x2D,
        0x2E,
        0x24,
        0x23,
        0x21,
        0x22,
        0x26,
        0x28,
        0x25,
        0x27,
        0x20,
        0x09,
        0x0D,
        0x08,
        0x5D,
    ]
    + list(range(0x60, 0x70))
)

KEY_LABELS = {
    "TILDE": "~",
    "MINUS": "-",
    "EQUALS": "=",
    "LBRACKET": "[",
    "RBRACKET": "]",
    "BACKSLASH": "\\",
    "SEMICOLON": ";",
    "QUOTE": "'",
    "COMMA": ",",
    "PERIOD": ".",
    "SLASH": "/",
    "CAPSLOCK": "Caps Lock",
    "NUMLOCK": "Num Lock",
    "SCROLLLOCK": "Scroll Lock",
    "PAUSE": "Pause",
    "PRINTSCREEN": "Print Screen",
    "SPACE": "Пробел",
    "TAB": "Tab",
    "ENTER": "Enter",
    "ESC": "Esc",
    "BACKSPACE": "Backspace",
    "INSERT": "Insert",
    "DELETE": "Delete",
    "HOME": "Home",
    "END": "End",
    "PAGEUP": "Page Up",
    "PAGEDOWN": "Page Down",
    "UP": "↑",
    "DOWN": "↓",
    "LEFT": "←",
    "RIGHT": "→",
    "CONTEXTMENU": "Menu",
    "MULTIPLY": "Num *",
    "ADD": "Num +",
    "SUBTRACT": "Num -",
    "DECIMAL": "Num .",
    "DIVIDE": "Num /",
}

_SYMBOL_ALIASES = {
    "~": "TILDE",
    "`": "TILDE",
    "-": "MINUS",
    "_": "MINUS",
    "=": "EQUALS",
    "[": "LBRACKET",
    "{": "LBRACKET",
    "]": "RBRACKET",
    "}": "RBRACKET",
    "\\": "BACKSLASH",
    "|": "BACKSLASH",
    ";": "SEMICOLON",
    ":": "SEMICOLON",
    "'": "QUOTE",
    '"': "QUOTE",
    ",": "COMMA",
    "<": "COMMA",
    ".": "PERIOD",
    ">": "PERIOD",
    "/": "SLASH",
    "?": "SLASH",
}


def _build_keys() -> dict[str, int]:
    keys: dict[str, int] = {}
    for i in range(1, 25):
        keys[f"F{i}"] = 0x6F + i
    for code in range(ord("A"), ord("Z") + 1):
        keys[chr(code)] = code
    for ch in "0123456789":
        keys[ch] = ord(ch)
    keys.update(
        {
            "SPACE": 0x20,
            "TAB": 0x09,
            "ENTER": 0x0D,
            "ESC": 0x1B,
            "BACKSPACE": 0x08,
            "INSERT": 0x2D,
            "DELETE": 0x2E,
            "HOME": 0x24,
            "END": 0x23,
            "PAGEUP": 0x21,
            "PAGEDOWN": 0x22,
            "UP": 0x26,
            "DOWN": 0x28,
            "LEFT": 0x25,
            "RIGHT": 0x27,
            "PAUSE": 0x13,
            "PRINTSCREEN": 0x2C,
            "SCROLLLOCK": 0x91,
            "CAPSLOCK": 0x14,
            "NUMLOCK": 0x90,
            "CONTEXTMENU": 0x5D,
            "NUMPAD0": 0x60,
            "NUMPAD1": 0x61,
            "NUMPAD2": 0x62,
            "NUMPAD3": 0x63,
            "NUMPAD4": 0x64,
            "NUMPAD5": 0x65,
            "NUMPAD6": 0x66,
            "NUMPAD7": 0x67,
            "NUMPAD8": 0x68,
            "NUMPAD9": 0x69,
            "MULTIPLY": 0x6A,
            "ADD": 0x6B,
            "SUBTRACT": 0x6D,
            "DECIMAL": 0x6E,
            "DIVIDE": 0x6F,
            "MOUSE1": VK_LBUTTON,
            "MOUSE2": VK_RBUTTON,
            "MOUSE3": VK_MBUTTON,
            "MOUSE4": VK_XBUTTON1,
            "MOUSE5": VK_XBUTTON2,
            "TILDE": OEM_VK["OEM_3"],
            "MINUS": OEM_VK["OEM_MINUS"],
            "EQUALS": OEM_VK["OEM_PLUS"],
            "LBRACKET": OEM_VK["OEM_4"],
            "RBRACKET": OEM_VK["OEM_6"],
            "BACKSLASH": OEM_VK["OEM_5"],
            "SEMICOLON": OEM_VK["OEM_1"],
            "QUOTE": OEM_VK["OEM_7"],
            "COMMA": OEM_VK["OEM_COMMA"],
            "PERIOD": OEM_VK["OEM_PERIOD"],
            "SLASH": OEM_VK["OEM_2"],
        }
    )
    return keys


KEYS = _build_keys()
VK_TO_NAME = {vk: name for name, vk in KEYS.items()}

_MODIFIER_ALIASES = {
    "ctrl": MOD_CONTROL,
    "control": MOD_CONTROL,
    "alt": MOD_ALT,
    "shift": MOD_SHIFT,
    "win": MOD_WIN,
    "super": MOD_WIN,
    "meta": MOD_WIN,
}

_MODIFIER_ORDER = (
    ("Ctrl", MOD_CONTROL),
    ("Alt", MOD_ALT),
    ("Shift", MOD_SHIFT),
    ("Win", MOD_WIN),
)

_KEY_ALIASES: dict[str, str] = {}
for _name in KEYS:
    _KEY_ALIASES[_name] = _name
_KEY_ALIASES.update(
    {
        "RETURN": "ENTER",
        "ESCAPE": "ESC",
        "DEL": "DELETE",
        "INS": "INSERT",
        "PRIOR": "PAGEUP",
        "PGUP": "PAGEUP",
        "PAGEUP": "PAGEUP",
        "NEXT": "PAGEDOWN",
        "PGDN": "PAGEDOWN",
        "PAGEDOWN": "PAGEDOWN",
        "PRINT": "PRINTSCREEN",
        "PRTSC": "PRINTSCREEN",
        "SCROLL": "SCROLLLOCK",
        "CAPS": "CAPSLOCK",
        "CAPSLOCK": "CAPSLOCK",
        "NUMLOCK": "NUMLOCK",
        "MENU": "CONTEXTMENU",
        "APPS": "CONTEXTMENU",
        "CONTEXTMENU": "CONTEXTMENU",
        "TILDE": "TILDE",
        "GRAVE": "TILDE",
        "BACKTICK": "TILDE",
        "Ё": "TILDE",
        "MINUS": "MINUS",
        "HYPHEN": "MINUS",
        "EQUALS": "EQUALS",
        "EQUAL": "EQUALS",
        "LBRACKET": "LBRACKET",
        "LEFTBRACKET": "LBRACKET",
        "BRACKETLEFT": "LBRACKET",
        "RBRACKET": "RBRACKET",
        "RIGHTBRACKET": "RBRACKET",
        "BRACKETRIGHT": "RBRACKET",
        "BACKSLASH": "BACKSLASH",
        "SEMICOLON": "SEMICOLON",
        "QUOTE": "QUOTE",
        "APOSTROPHE": "QUOTE",
        "COMMA": "COMMA",
        "PERIOD": "PERIOD",
        "DOT": "PERIOD",
        "SLASH": "SLASH",
        "NUMPAD0": "NUMPAD0",
        "LMB": "MOUSE1",
        "LEFTBUTTON": "MOUSE1",
        "RMB": "MOUSE2",
        "RIGHTBUTTON": "MOUSE2",
        "MMB": "MOUSE3",
        "MIDDLEBUTTON": "MOUSE3",
        "MBUTTON": "MOUSE3",
        "XBUTTON1": "MOUSE4",
        "XBUTTON2": "MOUSE5",
        "M1": "MOUSE1",
        "M2": "MOUSE2",
        "M3": "MOUSE3",
        "M4": "MOUSE4",
        "M5": "MOUSE5",
    }
)

_TK_MODIFIER_KEYSYMS = {
    "Control_L",
    "Control_R",
    "Shift_L",
    "Shift_R",
    "Alt_L",
    "Alt_R",
    "Win_L",
    "Win_R",
    "Super_L",
    "Super_R",
    "Meta_L",
    "Meta_R",
}

_TK_SPECIAL = {
    "space": "SPACE",
    "tab": "TAB",
    "return": "ENTER",
    "kp_enter": "ENTER",
    "escape": "ESC",
    "backspace": "BACKSPACE",
    "insert": "INSERT",
    "delete": "DELETE",
    "home": "HOME",
    "end": "END",
    "prior": "PAGEUP",
    "page_up": "PAGEUP",
    "next": "PAGEDOWN",
    "page_down": "PAGEDOWN",
    "up": "UP",
    "down": "DOWN",
    "left": "LEFT",
    "right": "RIGHT",
    "pause": "PAUSE",
    "print": "PRINTSCREEN",
    "print_screen": "PRINTSCREEN",
    "scroll_lock": "SCROLLLOCK",
    "caps_lock": "CAPSLOCK",
    "num_lock": "NUMLOCK",
    "menu": "CONTEXTMENU",
    "grave": "TILDE",
    "asciitilde": "TILDE",
    "asciigrave": "TILDE",
    "quoteleft": "TILDE",
    "tilde": "TILDE",
    "cyrillic_io": "TILDE",
    "minus": "MINUS",
    "underscore": "MINUS",
    "equal": "EQUALS",
    "plus": "EQUALS",
    "bracketleft": "LBRACKET",
    "braceleft": "LBRACKET",
    "bracketright": "RBRACKET",
    "braceright": "RBRACKET",
    "backslash": "BACKSLASH",
    "bar": "BACKSLASH",
    "semicolon": "SEMICOLON",
    "colon": "SEMICOLON",
    "apostrophe": "QUOTE",
    "quotedbl": "QUOTE",
    "comma": "COMMA",
    "less": "COMMA",
    "period": "PERIOD",
    "greater": "PERIOD",
    "slash": "SLASH",
    "question": "SLASH",
    "kp_0": "NUMPAD0",
    "kp_1": "NUMPAD1",
    "kp_2": "NUMPAD2",
    "kp_3": "NUMPAD3",
    "kp_4": "NUMPAD4",
    "kp_5": "NUMPAD5",
    "kp_6": "NUMPAD6",
    "kp_7": "NUMPAD7",
    "kp_8": "NUMPAD8",
    "kp_9": "NUMPAD9",
    "kp_multiply": "MULTIPLY",
    "kp_add": "ADD",
    "kp_subtract": "SUBTRACT",
    "kp_decimal": "DECIMAL",
    "kp_divide": "DIVIDE",
}


def _normalize_token(token: str) -> str:
    return "".join(ch for ch in str(token).strip().lower() if ch.isalnum())


_MODIFIER_LOOKUP = {_normalize_token(key): value for key, value in _MODIFIER_ALIASES.items()}
_KEY_LOOKUP = {
    _normalize_token(key): KEYS[canonical]
    for key, canonical in _KEY_ALIASES.items()
    if canonical in KEYS
}
for _canonical, _vk in KEYS.items():
    _KEY_LOOKUP.setdefault(_normalize_token(_canonical), _vk)


def parse_hotkey(spec: str) -> tuple[int, int] | None:
    if not isinstance(spec, str) or not spec.strip():
        return None
    modifiers = 0
    vk = None
    for part in spec.split("+"):
        raw = str(part).strip()
        norm = _normalize_token(part)
        if not norm and raw not in _SYMBOL_ALIASES:
            continue
        if norm in _MODIFIER_LOOKUP:
            modifiers |= _MODIFIER_LOOKUP[norm]
            continue
        if raw in _SYMBOL_ALIASES:
            if vk is not None:
                return None
            vk = KEYS[_SYMBOL_ALIASES[raw]]
            continue
        if norm in _KEY_LOOKUP:
            if vk is not None:
                return None
            vk = _KEY_LOOKUP[norm]
            continue
        return None
    if vk is None:
        return None
    return modifiers, vk


def format_hotkey(modifiers: int, vk: int) -> str | None:
    key_name = VK_TO_NAME.get(int(vk))
    if not key_name:
        return None
    parts = [label for label, mask in _MODIFIER_ORDER if int(modifiers) & mask]
    parts.append(key_name)
    return "+".join(parts)


def is_function_key(vk: int) -> bool:
    return 0x70 <= int(vk) <= 0x87


def is_mouse_vk(vk: int) -> bool:
    return int(vk) in MOUSE_VKS


def is_solo_key(vk: int) -> bool:
    return is_function_key(vk) or int(vk) in SOLO_VKS


def is_standalone_key(vk: int) -> bool:
    return is_mouse_vk(vk) or is_solo_key(vk)


def display_hotkey(spec: str) -> str:
    if not isinstance(spec, str):
        return ""
    parts = []
    for part in spec.split("+"):
        token = part.strip()
        key = token.upper()
        parts.append(MOUSE_LABELS.get(key) or KEY_LABELS.get(key) or token)
    return "+".join(parts)


def mouse_button_down() -> int | None:
    try:
        user32 = ctypes.windll.user32
    except Exception:
        return None
    try:
        for vk in MOUSE_VKS:
            if user32.GetAsyncKeyState(vk) & 0x8000:
                return vk
    except Exception:
        return None
    return None


def spec_from_mouse_button(vk: int, modifiers: int | None = None) -> str | None:
    if not is_mouse_vk(vk):
        return None
    if modifiers is None:
        modifiers = modifiers_pressed()
    return format_hotkey(modifiers, vk)


def normalize_hotkey(spec: str) -> str | None:
    parsed = parse_hotkey(spec)
    if parsed is None:
        return None
    modifiers, vk = parsed
    if modifiers == 0 and not is_standalone_key(vk):
        return None
    return format_hotkey(modifiers, vk)


def modifiers_pressed() -> int:
    try:
        user32 = ctypes.windll.user32
    except Exception:
        return 0
    modifiers = 0
    try:
        if user32.GetAsyncKeyState(0x11) & 0x8000:
            modifiers |= MOD_CONTROL
        if user32.GetAsyncKeyState(0x12) & 0x8000:
            modifiers |= MOD_ALT
        if user32.GetAsyncKeyState(0x10) & 0x8000:
            modifiers |= MOD_SHIFT
        if (user32.GetAsyncKeyState(0x5B) & 0x8000) or (user32.GetAsyncKeyState(0x5C) & 0x8000):
            modifiers |= MOD_WIN
    except Exception:
        return 0
    return modifiers


def is_modifier_keysym(keysym: str) -> bool:
    return keysym in _TK_MODIFIER_KEYSYMS


def keyname_from_keysym(keysym: str) -> str | None:
    if not keysym or is_modifier_keysym(keysym):
        return None
    if len(keysym) == 1:
        if keysym.isascii() and keysym.isalpha():
            return keysym.upper()
        if keysym.isdigit():
            return keysym
    if keysym in _TK_SPECIAL:
        return _TK_SPECIAL[keysym]
    low = keysym.lower()
    if low in _TK_SPECIAL:
        return _TK_SPECIAL[low]
    if low.startswith("f") and low[1:].isdigit():
        number = int(low[1:])
        if 1 <= number <= 24:
            return f"F{number}"
    return None


def spec_from_vk(vk: int, modifiers: int | None = None) -> str | None:
    try:
        vk = int(vk)
    except (TypeError, ValueError):
        return None
    if vk not in VK_TO_NAME:
        return None
    if modifiers is None:
        modifiers = modifiers_pressed()
    if modifiers == 0 and not is_standalone_key(vk):
        return None
    return format_hotkey(modifiers, vk)


def spec_from_key(keysym: str, modifiers: int | None = None, vk: int | None = None) -> str | None:
    if vk is not None:
        spec = spec_from_vk(vk, modifiers)
        if spec:
            return spec
    name = keyname_from_keysym(keysym)
    if name is None:
        return None
    key_vk = KEYS.get(name)
    if key_vk is None:
        return None
    if modifiers is None:
        modifiers = modifiers_pressed()
    if modifiers == 0 and not is_standalone_key(key_vk):
        return None
    return format_hotkey(modifiers, key_vk)


def hotkey_error_text(code: int) -> str:
    if code == ERROR_HOTKEY_ALREADY_REGISTERED:
        return "Клавиша уже занята другой программой"
    return f"Не удалось назначить клавишу (код ошибки {code})"


class HotkeyListener:
    def __init__(
        self,
        on_press=None,
        on_error=None,
        hotkey_id: int = HOTKEY_ID,
        is_active=None,
    ) -> None:
        self._on_press = on_press
        self._on_error = on_error
        self._hotkey_id = int(hotkey_id)
        self._is_active = is_active
        self._lock = threading.Lock()
        self._start_lock = threading.Lock()
        self._stop: threading.Event | None = None
        self._thread: threading.Thread | None = None
        self._spec: str | None = None

    def _is_active_now(self) -> bool:
        if self._is_active is None:
            return True
        try:
            return bool(self._is_active())
        except Exception:
            return False

    @property
    def spec(self) -> str | None:
        return self._spec

    def start(self, spec_or_modifiers, vk: int | None = None) -> bool:
        if vk is None:
            if not isinstance(spec_or_modifiers, str):
                return False
            spec = normalize_hotkey(spec_or_modifiers)
            if not spec:
                return False
            parsed = parse_hotkey(spec)
            if not parsed:
                return False
            modifiers, vk = parsed
        else:
            modifiers = int(spec_or_modifiers)
            vk = int(vk)
            if modifiers == 0 and not is_standalone_key(vk):
                return False
            spec = format_hotkey(modifiers, vk)
        if not spec:
            return False
        with self._start_lock:
            self.stop()
            ready = threading.Event()
            result = {"ok": False, "error": 0}
            stop = threading.Event()
            thread = threading.Thread(
                target=self._run,
                args=(modifiers, vk, stop, ready, result),
                daemon=True,
                name="pricelens-hotkey",
            )
            with self._lock:
                self._stop = stop
                self._thread = thread
                self._spec = spec
            thread.start()
            ready.wait(2.0)
        if not result["ok"]:
            if self._on_error is not None:
                try:
                    self._on_error(int(result["error"]))
                except Exception:
                    pass
            return False
        return True

    def stop(self) -> None:
        with self._lock:
            stop = self._stop
            thread = self._thread
            self._stop = None
            self._thread = None
            self._spec = None
        if stop is not None:
            stop.set()
        if thread is not None and thread.is_alive() and thread is not threading.current_thread():
            thread.join(timeout=1.0)

    def _run(self, modifiers: int, vk: int, stop: threading.Event, ready: threading.Event, result: dict) -> None:
        if is_mouse_vk(vk):
            self._run_mouse(modifiers, vk, stop, ready, result)
            return
        user32 = None
        registered = False
        try:
            from ctypes import wintypes

            user32 = ctypes.WinDLL("user32", use_last_error=True)
            user32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
            user32.RegisterHotKey.restype = wintypes.BOOL
            user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
            user32.UnregisterHotKey.restype = wintypes.BOOL
            user32.PeekMessageW.argtypes = [
                ctypes.POINTER(wintypes.MSG),
                wintypes.HWND,
                wintypes.UINT,
                wintypes.UINT,
                wintypes.UINT,
            ]
            user32.PeekMessageW.restype = wintypes.BOOL
            msg = wintypes.MSG()
            user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 0)
            if stop.is_set():
                ready.set()
                return
            active = self._is_active_now()
            if active:
                if not user32.RegisterHotKey(None, self._hotkey_id, modifiers | MOD_NOREPEAT, vk):
                    result["error"] = ctypes.get_last_error()
                    ready.set()
                    return
                registered = True
            result["ok"] = True
            ready.set()
            next_active_check = 0.0
            retry_at = 0.0
            error_reported = False
            while not stop.is_set():
                now = time.monotonic()
                if now >= next_active_check:
                    next_active_check = now + FOREGROUND_POLL_SECONDS
                    active = self._is_active_now()
                    if active and not registered and now >= retry_at:
                        if user32.RegisterHotKey(None, self._hotkey_id, modifiers | MOD_NOREPEAT, vk):
                            registered = True
                            error_reported = False
                        else:
                            retry_at = now + REGISTER_RETRY_SECONDS
                            if not error_reported:
                                error_reported = True
                                error_callback = self._on_error
                                if error_callback is not None:
                                    try:
                                        error_callback(int(ctypes.get_last_error()))
                                    except Exception:
                                        pass
                    elif not active and registered:
                        try:
                            user32.UnregisterHotKey(None, self._hotkey_id)
                        except Exception:
                            pass
                        registered = False
                while user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1):
                    if msg.message == WM_HOTKEY and int(msg.wParam) == self._hotkey_id:
                        if self._is_active_now():
                            callback = self._on_press
                            if callback is not None:
                                try:
                                    callback()
                                except Exception:
                                    pass
                    elif msg.message == WM_QUIT:
                        return
                stop.wait(0.005 if registered else FOREGROUND_POLL_SECONDS)
        except Exception:
            if not ready.is_set():
                result["error"] = -1
                ready.set()
        finally:
            if registered and user32 is not None:
                try:
                    user32.UnregisterHotKey(None, self._hotkey_id)
                except Exception:
                    pass

    def _run_mouse(self, modifiers: int, vk: int, stop: threading.Event, ready: threading.Event, result: dict) -> None:
        try:
            user32 = ctypes.WinDLL("user32", use_last_error=True)
            user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
            user32.GetAsyncKeyState.restype = ctypes.c_short
        except Exception:
            result["error"] = -1
            ready.set()
            return
        result["ok"] = True
        ready.set()
        was_down = bool(user32.GetAsyncKeyState(vk) & 0x8000)
        while not stop.is_set():
            down = bool(user32.GetAsyncKeyState(vk) & 0x8000)
            if down and not was_down:
                if self._is_active_now() and modifiers_pressed() & modifiers == modifiers:
                    callback = self._on_press
                    if callback is not None:
                        try:
                            callback()
                        except Exception:
                            pass
            was_down = down
            stop.wait(0.005)
