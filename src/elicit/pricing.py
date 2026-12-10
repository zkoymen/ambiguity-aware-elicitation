"""Token prices used to meter spending.

Prices are USD per million tokens, taken from the providers' public pricing pages
in December 2026. DeepSeek charges half price outside its peak window, so its cost
depends on the UTC time of the request.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone


@dataclass(frozen=True)
class Rates:
    input: float
    cached_input: float
    output: float
    cache_write: float | None = None  # None: writes are billed as normal input


# Peak rates. Off-peak DeepSeek rates are exactly half.
DEEPSEEK = {
    "deepseek-flash": Rates(input=0.30, cached_input=0.006, output=1.20),
    "deepseek-v4-pro": Rates(input=1.32, cached_input=0.044, output=3.96),
}

OPENAI = {
    "gpt-6.1-terra": Rates(input=1.00, cached_input=0.10, output=5.00, cache_write=1.25),
    "gpt-6-luna": Rates(input=0.10, cached_input=0.01, output=0.50, cache_write=0.125),
}

# Monday-Friday, 01:00-04:00 and 06:00-10:00 UTC.
_DEEPSEEK_PEAK_HOURS = set(range(1, 4)) | set(range(6, 10))


def deepseek_is_peak(moment: datetime | None = None) -> bool:
    moment = (moment or datetime.now(timezone.utc)).astimezone(timezone.utc)
    return moment.weekday() < 5 and moment.hour in _DEEPSEEK_PEAK_HOURS


def rates_for(provider: str, model: str) -> Rates:
    table = {"deepseek": DEEPSEEK, "openai": OPENAI}.get(provider)
    if table is None or model not in table:
        raise KeyError(f"No price entry for {provider}/{model}; add it to pricing.py first.")
    return table[model]


def call_cost(
    provider: str,
    model: str,
    prompt_tokens: int,
    cached_tokens: int,
    completion_tokens: int,
    cache_write_tokens: int = 0,
    moment: datetime | None = None,
) -> float:
    rates = rates_for(provider, model)
    fresh = max(prompt_tokens - cached_tokens - cache_write_tokens, 0)
    write_rate = rates.cache_write if rates.cache_write is not None else rates.input
    usd = (
        fresh * rates.input
        + cached_tokens * rates.cached_input
        + cache_write_tokens * write_rate
        + completion_tokens * rates.output
    ) / 1_000_000
    if provider == "deepseek" and not deepseek_is_peak(moment):
        usd /= 2
    return usd
