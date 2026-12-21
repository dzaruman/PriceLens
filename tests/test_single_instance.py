import uuid

from pricelens.single_instance import ALREADY_RUNNING_MESSAGE, SingleInstance, show_already_running_warning


def test_second_instance_is_rejected_until_first_released():
    name = "Local\\PriceLensTest_" + uuid.uuid4().hex
    first = SingleInstance(name)
    second = SingleInstance(name)
    third = SingleInstance(name)
    try:
        assert first.acquire() is True
        assert second.acquire() is False
        first.release()
        assert third.acquire() is True
        third.release()
    finally:
        first.release()
        second.release()
        third.release()


def test_acquire_is_idempotent_for_same_instance():
    name = "Local\\PriceLensTest_" + uuid.uuid4().hex
    inst = SingleInstance(name)
    try:
        assert inst.acquire() is True
        assert inst.acquire() is True
    finally:
        inst.release()


def test_already_running_warning_shows_message_box():
    calls = []
    show_already_running_warning(message_box=lambda *args: calls.append(args))
    assert len(calls) == 1
    hwnd, text, title, flags = calls[0]
    assert hwnd == 0
    assert "уже запущен" in text
    assert text == ALREADY_RUNNING_MESSAGE
    assert title == "PriceLens"
    assert flags & 0x30 == 0x30
    assert flags & 0x40000 == 0x40000
