from pricelens.prices import format_price, price_links

CHAOS = 24.42
EXALTED = 301.2


def test_divine_when_at_least_one_divine():
    assert format_price(1.0, CHAOS, EXALTED) == "1 Divine Orb"
    assert format_price(2.5, CHAOS, EXALTED) == "2.5 Divine Orb"


def test_chaos_when_below_divine_but_at_least_one_chaos():
    assert format_price(0.5, CHAOS, EXALTED) == "12.21 Chaos Orb"
    assert format_price(0.041, CHAOS, EXALTED) == "1 Chaos Orb"


def test_exalted_when_below_one_chaos():
    assert format_price(0.001, CHAOS, EXALTED) == "0.3 Exalted Orb"


def test_missing_or_zero_price_returns_none():
    assert format_price(0, CHAOS, EXALTED) is None
    assert format_price(None, CHAOS, EXALTED) is None
    assert format_price(0.02, 0, EXALTED) is None


def test_reference_currency_rounding_boundary_stays_in_its_unit():
    assert format_price(0.04095, CHAOS, EXALTED) == "1 Chaos Orb"
    assert format_price(0.999, CHAOS, EXALTED) == "24.4 Chaos Orb"


def test_price_links_formats_both_exchange_rates_with_declension():
    assert price_links(CHAOS, EXALTED) == [
        "1 Божественная сфера = 24.42 Сферы хаоса",
        "1 Сфера хаоса = 12.33 Сферы возвышения",
    ]
    assert price_links(24.97, 296.9) == [
        "1 Божественная сфера = 24.97 Сферы хаоса",
        "1 Сфера хаоса = 11.89 Сферы возвышения",
    ]
    assert price_links(24.8, 298.3) == [
        "1 Божественная сфера = 24.8 Сферы хаоса",
        "1 Сфера хаоса = 12.03 Сферы возвышения",
    ]


def test_price_links_handles_integer_and_missing_rates():
    assert price_links(20.0, 240.0) == [
        "1 Божественная сфера = 20 Сфер хаоса",
        "1 Сфера хаоса = 12 Сфер возвышения",
    ]
    assert price_links(0, 300) == []
    assert price_links(None, None) == []
    assert price_links(21.0, 0) == ["1 Божественная сфера = 21 Сфера хаоса"]
