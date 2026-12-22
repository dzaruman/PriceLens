DIVINE_UNIT = "Divine Orb"
CHAOS_UNIT = "Chaos Orb"
EXALTED_UNIT = "Exalted Orb"
DIVINE_NAME = "Божественная сфера"
CHAOS_NAME = "Сфера хаоса"
EXALTED_NAME = "Сфера возвышения"
DIVINE_UNIT_ZH = "神聖石"
CHAOS_UNIT_ZH = "混沌石"
EXALTED_UNIT_ZH = "崇高石"

LANGUAGE_EN = "en"
LANGUAGE_RU = "ru"
LANGUAGE_ZH = "zh"


def _language(language: str | None) -> str:
    code = str(language or LANGUAGE_RU).strip().lower()
    if code.startswith("en"):
        return LANGUAGE_EN
    if code in ("zh", "zh-hans", "zh-cn", "zh-sg") or code.startswith("zh-hans") or code.startswith("zh-cn"):
        return LANGUAGE_ZH
    return LANGUAGE_RU


def _unit_name(unit: str, language: str | None) -> str:
    lang = _language(language)
    if lang == LANGUAGE_ZH:
        if unit == "divine":
            return DIVINE_UNIT_ZH
        if unit == "chaos":
            return CHAOS_UNIT_ZH
        return EXALTED_UNIT_ZH
    en = lang == LANGUAGE_EN
    if unit == "divine":
        return DIVINE_UNIT if en else DIVINE_NAME
    if unit == "chaos":
        return CHAOS_UNIT if en else CHAOS_NAME
    return EXALTED_UNIT if en else EXALTED_NAME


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


def _en_currency(value: float, singular: str, plural: str) -> str:
    amount = _amount(value)
    return f"{amount} {singular if amount == '1' else plural}"


def format_price(
    value_div: float | None,
    chaos_per_div: float,
    exalted_per_div: float,
    language: str | None = LANGUAGE_RU,
) -> str | None:
    if value_div is None or value_div <= 0:
        return None
    if chaos_per_div <= 0 or exalted_per_div <= 0:
        return None

    if round(value_div, 4) >= 1.0:
        return f"{_trim(value_div)} {_unit_name('divine', language)}"

    chaos = value_div * chaos_per_div
    if round(chaos, 4) >= 1.0:
        return f"{_trim(chaos)} {_unit_name('chaos', language)}"

    exalted = value_div * exalted_per_div
    return f"{_trim(exalted)} {_unit_name('exalted', language)}"


def price_links(
    chaos_per_div: float | None,
    exalted_per_div: float | None,
    language: str | None = LANGUAGE_RU,
) -> list[str]:
    links: list[str] = []
    try:
        chaos = float(chaos_per_div or 0)
        exalted = float(exalted_per_div or 0)
    except (TypeError, ValueError):
        return links
    lang = _language(language)
    if lang == LANGUAGE_ZH:
        if chaos > 0:
            links.append(f"1 {DIVINE_UNIT_ZH} = {_amount(chaos)} {CHAOS_UNIT_ZH}")
        if chaos > 0 and exalted > 0:
            links.append(f"1 {CHAOS_UNIT_ZH} = {_amount(exalted / chaos)} {EXALTED_UNIT_ZH}")
        return links
    if lang == LANGUAGE_EN:
        if chaos > 0:
            links.append(f"1 {DIVINE_UNIT} = {_en_currency(chaos, CHAOS_UNIT, 'Chaos Orbs')}")
        if chaos > 0 and exalted > 0:
            links.append(
                f"1 {CHAOS_UNIT} = {_en_currency(exalted / chaos, EXALTED_UNIT, 'Exalted Orbs')}"
            )
        return links
    if chaos > 0:
        links.append(f"1 {DIVINE_NAME} = {_ru_currency(chaos, CHAOS_NAME, 'Сфер хаоса', 'Сферы хаоса')}")
    if chaos > 0 and exalted > 0:
        links.append(
            f"1 {CHAOS_NAME} = {_ru_currency(exalted / chaos, EXALTED_NAME, 'Сфер возвышения', 'Сферы возвышения')}"
        )
    return links
