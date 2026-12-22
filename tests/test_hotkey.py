from pricelens.hotkey import (
    ERROR_HOTKEY_ALREADY_REGISTERED,
    HotkeyListener,
    MOD_ALT,
    MOD_CONTROL,
    MOD_SHIFT,
    MOD_WIN,
    VK_LBUTTON,
    VK_MBUTTON,
    VK_RBUTTON,
    VK_XBUTTON1,
    VK_XBUTTON2,
    display_hotkey,
    format_hotkey,
    hotkey_error_text,
    is_function_key,
    is_modifier_keysym,
    is_mouse_vk,
    keyname_from_keysym,
    normalize_hotkey,
    parse_hotkey,
    spec_from_key,
    spec_from_mouse_button,
)


def test_parse_f_key_without_modifiers():
    assert parse_hotkey("F8") == (0, 0x77)


def test_parse_and_format_modifiers_case_insensitive():
    assert parse_hotkey("ctrl + shift + x") == (MOD_CONTROL | MOD_SHIFT, ord("X"))
    assert format_hotkey(MOD_SHIFT | MOD_CONTROL, ord("X")) == "Ctrl+Shift+X"
    assert format_hotkey(MOD_WIN | MOD_ALT, ord("D")) == "Alt+Win+D"


def test_normalize_hotkey_requires_modifier_for_plain_keys():
    assert normalize_hotkey("ctrl+shift+x") == "Ctrl+Shift+X"
    assert normalize_hotkey("F8") == "F8"
    assert normalize_hotkey("a") is None
    assert normalize_hotkey("Ctrl+") is None
    assert normalize_hotkey("") is None
    assert normalize_hotkey("Ctrl+A+B") is None
    assert normalize_hotkey("Ctrl+Неизвестно") is None


def test_normalize_hotkey_aliases():
    assert normalize_hotkey("control+alt+delete") == "Ctrl+Alt+DELETE"
    assert normalize_hotkey("shift+return") == "Shift+ENTER"
    assert normalize_hotkey("ctrl+space") == "Ctrl+SPACE"
    assert normalize_hotkey("Alt+Page_Down") == "Alt+PAGEDOWN"
    assert normalize_hotkey("Win+Print") == "Win+PRINTSCREEN"


def test_is_function_key():
    assert is_function_key(0x70)
    assert is_function_key(0x87)
    assert not is_function_key(ord("A"))


def test_keyname_from_keysym():
    assert keyname_from_keysym("F8") == "F8"
    assert keyname_from_keysym("f24") == "F24"
    assert keyname_from_keysym("a") == "A"
    assert keyname_from_keysym("5") == "5"
    assert keyname_from_keysym("Return") == "ENTER"
    assert keyname_from_keysym("prior") == "PAGEUP"
    assert keyname_from_keysym("KP_0") == "NUMPAD0"
    assert keyname_from_keysym("Control_L") is None
    assert keyname_from_keysym("Shift_R") is None
    assert keyname_from_keysym("F25") is None
    assert keyname_from_keysym("??") is None


def test_spec_from_key_uses_modifier_state():
    assert spec_from_key("F8", 0) == "F8"
    assert spec_from_key("x", MOD_CONTROL | MOD_SHIFT) == "Ctrl+Shift+X"
    assert spec_from_key("a", 0) is None
    assert spec_from_key("Control_L", MOD_CONTROL) is None
    assert spec_from_key("space", MOD_ALT) == "Alt+SPACE"
    assert spec_from_key("Return", MOD_CONTROL) == "Ctrl+ENTER"


def test_modifier_keysyms_detected():
    assert is_modifier_keysym("Control_L")
    assert is_modifier_keysym("Alt_R")
    assert not is_modifier_keysym("F8")


def test_hotkey_error_text():
    assert "занята" in hotkey_error_text(ERROR_HOTKEY_ALREADY_REGISTERED)
    assert "42" in hotkey_error_text(42)


def test_listener_rejects_invalid_spec_without_starting_thread():
    listener = HotkeyListener()
    assert listener.start("a") is False
    assert listener.start("") is False
    listener.stop()
    assert listener.spec is None


def test_parse_mouse_buttons_without_modifiers():
    assert normalize_hotkey("mouse4") == "MOUSE4"
    assert normalize_hotkey("Mouse5") == "MOUSE5"
    assert normalize_hotkey("ctrl+m4") == "Ctrl+MOUSE4"
    assert normalize_hotkey("alt+xbutton2") == "Alt+MOUSE5"
    assert normalize_hotkey("lmb") == "MOUSE1"
    assert parse_hotkey("MOUSE3") == (0, VK_MBUTTON)
    assert parse_hotkey("Shift+MOUSE4") == (MOD_SHIFT, VK_XBUTTON1)
    assert parse_hotkey("MOUSE1") == (0, VK_LBUTTON)
    assert parse_hotkey("MOUSE2") == (0, VK_RBUTTON)
    assert parse_hotkey("MOUSE5") == (0, VK_XBUTTON2)


def test_is_mouse_vk():
    assert is_mouse_vk(VK_LBUTTON)
    assert is_mouse_vk(VK_XBUTTON2)
    assert not is_mouse_vk(ord("A"))
    assert not is_mouse_vk(0x77)


def test_spec_from_mouse_button():
    assert spec_from_mouse_button(VK_XBUTTON1, 0) == "MOUSE4"
    assert spec_from_mouse_button(VK_MBUTTON, MOD_CONTROL | MOD_ALT) == "Ctrl+Alt+MOUSE3"
    assert spec_from_mouse_button(ord("A"), 0) is None


def test_display_hotkey_labels_mouse_buttons():
    assert display_hotkey("MOUSE4") == "Мышь 4"
    assert display_hotkey("Ctrl+MOUSE5") == "Ctrl+Мышь 5"
    assert display_hotkey("F8") == "F8"


def test_listener_starts_mouse_button_polling():
    listener = HotkeyListener()
    assert listener.start("MOUSE4") is True
    assert listener.spec == "MOUSE4"
    listener.stop()
    assert listener.spec is None
