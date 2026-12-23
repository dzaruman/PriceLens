from pricelens.clipboard import fetch_item_text


class FakeClipboard:
    def __init__(self, initial=""):
        self.text = initial
        self.writes = []

    def read(self):
        return self.text

    def write(self, text):
        self.writes.append(text)
        self.text = text
        return True


def _run_fetch(clipboard, on_send, timeout=0.5, poll=0.05, write_ok=True, restore=False):
    now = {"t": 0.0}

    def sleep(seconds):
        now["t"] += seconds

    def clock():
        return now["t"]

    def send():
        if on_send is not None:
            on_send(clipboard)
        return True

    def write(text):
        if not write_ok:
            return False
        return clipboard.write(text)

    return fetch_item_text(
        timeout=timeout,
        poll=poll,
        read=clipboard.read,
        write=write,
        wait=lambda: True,
        send=send,
        sleep=sleep,
        clock=clock,
        restore=restore,
    )


def test_fetch_item_text_returns_copied_item_text():
    item_text = "Item Class: Rings\nRarity: Rare\nTest\nGold Ring\n"
    clipboard = FakeClipboard("old clipboard")
    result = _run_fetch(clipboard, lambda cb: setattr(cb, "text", item_text))
    assert result == item_text
    assert clipboard.writes[0] == ""
    assert clipboard.text == item_text


def test_fetch_item_text_restores_old_text_when_copy_does_not_happen():
    clipboard = FakeClipboard("old clipboard")
    result = _run_fetch(clipboard, None, timeout=0.2)
    assert result is None
    assert clipboard.text == "old clipboard"


def test_fetch_item_text_accepts_same_item_copied_twice():
    item_text = "Rarity: Rare\nSame Item\nBase\n"
    clipboard = FakeClipboard(item_text)
    result = _run_fetch(clipboard, lambda cb: setattr(cb, "text", item_text))
    assert result == item_text


def test_fetch_item_text_restore_returns_copied_text_and_restores_clipboard():
    item_text = "Item Class: Stackable Currency\nRarity: Currency\nSoul Core of Azcapa\n"
    clipboard = FakeClipboard("old clipboard")
    result = _run_fetch(
        clipboard, lambda cb: setattr(cb, "text", item_text), restore=True
    )
    assert result == item_text
    assert clipboard.text == "old clipboard"


def test_fetch_item_text_returns_none_when_clipboard_unwritable():
    clipboard = FakeClipboard("old")
    result = _run_fetch(clipboard, None, write_ok=False)
    assert result is None
    assert clipboard.text == "old"
