from __future__ import annotations

import statistics


def price_to_div(listing: dict, chaos_per_div: float, exalted_per_div: float) -> float | None:
    price = ((listing.get("listing") or {}).get("price")) or {}
    try:
        amount = float(price.get("amount") or 0)
    except (TypeError, ValueError):
        return None
    if amount <= 0:
        return None
    currency = str(price.get("currency") or "").strip().lower()
    if "divine" in currency:
        return amount
    if "chaos" in currency:
        return amount / chaos_per_div if chaos_per_div > 0 else None
    if "exalt" in currency:
        return amount / exalted_per_div if exalted_per_div > 0 else None
    return None


def estimate_from_listings(
    listings,
    chaos_per_div: float,
    exalted_per_div: float,
    max_samples: int = 10,
) -> dict | None:
    prices: list[float] = []
    for listing in listings or []:
        value = price_to_div(listing, chaos_per_div, exalted_per_div)
        if value is not None and value > 0:
            prices.append(value)
    if not prices:
        return None
    prices.sort()
    sample = prices[: max(1, int(max_samples))]
    if len(sample) >= 5 and sample[0] * 5 < sample[1]:
        sample = sample[1:]
    return {
        "min_div": sample[0],
        "median_div": float(statistics.median(sample)),
        "sample_size": len(sample),
        "prices": sample,
    }
