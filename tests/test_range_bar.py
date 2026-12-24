from __future__ import annotations

from types import SimpleNamespace

from pricelens import mod_menu


class Var:
    def __init__(self, value):
        self.value = str(value)

    def get(self):
        return self.value

    def set(self, value):
        self.value = str(value)


def test_stat_allows_negative_detects_minus_number_only():
    assert mod_menu._stat_allows_negative(mod_menu.ModStat(text="-10% к сопротивлению огню", value=-10.0))
    assert mod_menu._stat_allows_negative(mod_menu.ModStat(text="−25% к сопротивлению хаосу", value=25.0))
    assert mod_menu._stat_allows_negative(mod_menu.ModStat(text="Снижение: -20% к броне", value=20.0))
    assert not mod_menu._stat_allows_negative(mod_menu.ModStat(text="Снижение брони на 20%", value=20.0))
    assert not mod_menu._stat_allows_negative(mod_menu.ModStat(text="10% reduced attack speed", value=10.0))
    assert not mod_menu._stat_allows_negative(mod_menu.ModStat(text="+96 к максимуму здоровья", value=96.0))
    assert not mod_menu._stat_allows_negative(mod_menu.ModStat(text="+36 к урону от огня", value=36.0))


def test_stat_bar_domain_respects_negative_capability():
    positive = mod_menu.ModStat(text="+36 к урону от огня", value=36.0)
    low, high, step, digits = mod_menu._stat_bar_domain(positive)
    assert (low, step, digits) == (0.0, 1.0, 0)
    assert high >= 36.0

    negative_capable = mod_menu.ModStat(text="−36% к сопротивлению огню", value=36.0)
    low2, high2, _step2, _digits2 = mod_menu._stat_bar_domain(negative_capable)
    assert low2 < 0.0 and high2 >= 36.0

    negative_value = mod_menu.ModStat(text="-10% к сопротивлению огню", value=-10.0)
    low3, high3, _step3, _digits3 = mod_menu._stat_bar_domain(negative_value)
    assert low3 <= -10.0 and high3 >= -10.0

    decimal = mod_menu.ModStat(text="+1.15 к скорости атаки", value=1.15)
    _low4, _high4, step4, digits4 = mod_menu._stat_bar_domain(decimal)
    assert (step4, digits4) == (0.1, 1)


def test_bar_value_at_quantizes_and_clamps():
    assert mod_menu._bar_value_at(0.0, 0.0, 54.0, 1.0) == 0.0
    assert mod_menu._bar_value_at(1.0, 0.0, 54.0, 1.0) == 54.0
    assert mod_menu._bar_value_at(0.5, 0.0, 54.0, 1.0) == 27.0
    assert mod_menu._bar_value_at(0.5, -18.0, 54.0, 1.0) == 18.0
    assert mod_menu._bar_value_at(-5.0, 0.0, 54.0, 1.0) == 0.0
    assert mod_menu._bar_value_at(2.0, 0.0, 54.0, 1.0) == 54.0
    assert mod_menu._format_bar_value(-9.0, 0) == "-9"
    assert mod_menu._format_bar_value(1.5, 1) == "1.5"


def test_wheel_adjust_variable_allows_negative_only_when_enabled():
    var = Var("0")
    mod_menu.ModMenuWindow._wheel_adjust_variable(None, var, SimpleNamespace(delta=-120), allow_negative=True)
    assert var.get() == "-1"
    mod_menu.ModMenuWindow._wheel_adjust_variable(None, var, SimpleNamespace(delta=-120), allow_negative=True)
    assert var.get() == "-2"

    clamped = Var("0")
    mod_menu.ModMenuWindow._wheel_adjust_variable(None, clamped, SimpleNamespace(delta=-120))
    assert clamped.get() == "0"


def test_range_bar_height_used_only_for_numeric_matched_stats(monkeypatch):
    menu = object.__new__(mod_menu.ModMenuWindow)
    numeric = mod_menu.ModStat(text="+96 к максимуму здоровья", value=96.0, matched=True)
    text_only = mod_menu.ModStat(text="Дарует умение", value=None, matched=True)
    unmatched = mod_menu.ModStat(text="+96 к максимуму здоровья", value=96.0, matched=False)
    assert mod_menu._stat_has_range_bar(numeric)
    assert not mod_menu._stat_has_range_bar(text_only)
    assert not mod_menu._stat_has_range_bar(unmatched)
    # По умолчанию бары скрыты — строки обычной высоты.
    assert menu._stat_block_height(numeric) == menu._stat_block_height(text_only)
    monkeypatch.setattr(mod_menu, "PROP_RANGE_BARS_ENABLED", True)
    assert menu._stat_block_height(numeric) > menu._stat_block_height(text_only)
    assert menu._stat_block_height(unmatched) == menu._stat_block_height(text_only)
    menu._range_bars = [{"rect": (42.0, 100.0, 324.0, 116.0)}]
    assert menu._range_bar_at(100.0, 108.0) is not None
    monkeypatch.setattr(mod_menu, "PROP_RANGE_BARS_ENABLED", False)
    assert menu._range_bar_at(100.0, 108.0) is None


def test_range_apply_lx_updates_bounds_and_clears_at_extremes():
    class FakeMenu:
        _range_apply_lx = mod_menu.ModMenuWindow._range_apply_lx

        def _render(self):
            self.renders += 1

    menu = FakeMenu()
    menu.renders = 0
    min_var = Var("33")
    max_var = Var("")
    menu._range_drag = {
        "which": "min",
        "grab_dx": 0.0,
        "track_x0": 42.0,
        "track_x1": 324.0,
        "low": 0.0,
        "high": 54.0,
        "step": 1.0,
        "digits": 0,
        "min_var": min_var,
        "max_var": max_var,
    }
    menu._range_apply_lx(42.0 + 0.5 * 282.0)
    assert min_var.get() == "27"
    max_var.set("20")
    menu._range_apply_lx(42.0 + 282.0)
    assert min_var.get() == "20"
    max_var.set("")
    menu._range_apply_lx(42.0)
    assert min_var.get() == ""

    max_var.set("")
    menu._range_drag["which"] = "max"
    menu._range_apply_lx(42.0 + 0.25 * 282.0)
    assert max_var.get() == "14"
    menu._range_apply_lx(42.0 + 282.0)
    assert max_var.get() == ""
