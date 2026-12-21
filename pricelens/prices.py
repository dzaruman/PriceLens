DIVINE_UNIT = "Divine Orb"
CHAOS_UNIT = "Chaos Orb"
EXALTED_UNIT = "Exalted Orb"
DIVINE_NAME = "Божественная сфера"
CHAOS_NAME = "Сфера хаоса"
EXALTED_NAME = "Сфера возвышения"


def _trim(v: float) -> str:
    return f"{v:.2f}".rstrip("0").rstrip(".") or "0"


def _amount(value: float) -> str:
    if value >= 1000:
        return f"{value:,.0f}".replace(",", " ")
    if value >= 100:
        text = _trim(value)
        if float(text) >= 1000:
            return f"{float(text):,.0f}".replace(",", " ")
        return text
    if value >= 1:
        return _trim(value)
    if value >= 0.001:
        return f"{value:.4f}".rstrip("0").rstrip(".") or "0"
    if value >= 0.00001:
        return f"{value:.5f}".rstrip("0").rstrip(".") or "0"
    if value > 0:
        return "<0.00001"
    return "0"


def _ru_currency(value: float, singular: str, genitive: str, plural: str) -> str:
    amount = _amount(value)
    if "." in amount or amount.startswith("<"):
        return f"{amount} {plural}"
    try:
        integer = int(amount.replace(" ", ""))
    except ValueError:
        integer = 0
    last_two = integer % 100
    last_digit = integer % 10
    if 11 <= last_two <= 19:
        return f"{amount} {genitive}"
    if last_digit == 1:
        return f"{amount} {singular}"
    if 2 <= last_digit <= 4:
        return f"{amount} {plural}"
    return f"{amount} {genitive}"


def format_price(
    value_div: float | None,
    chaos_per_div: float,
    exalted_per_div: float,
) -> str | None:
    if value_div is None or value_div <= 0:
        return None
    if chaos_per_div <= 0 or exalted_per_div <= 0:
        return None

    if round(value_div, 4) >= 1.0:
        return f"{_trim(value_div)} {DIVINE_UNIT}"

    chaos = value_div * chaos_per_div
    if round(chaos, 4) >= 1.0:
        return f"{_trim(chaos)} {CHAOS_UNIT}"

    exalted = value_div * exalted_per_div
    return f"{_trim(exalted)} {EXALTED_UNIT}"


def price_links(chaos_per_div: float | None, exalted_per_div: float | None) -> list[str]:
    links: list[str] = []
    try:
        chaos = float(chaos_per_div or 0)
        exalted = float(exalted_per_div or 0)
    except (TypeError, ValueError):
        return links
    if chaos > 0:
        links.append(f"1 {DIVINE_NAME} = {_ru_currency(chaos, CHAOS_NAME, 'Сфер хаоса', 'Сферы хаоса')}")
    if chaos > 0 and exalted > 0:
        links.append(
            f"1 {CHAOS_NAME} = {_ru_currency(exalted / chaos, EXALTED_NAME, 'Сфер возвышения', 'Сферы возвышения')}"
        )
    return links
