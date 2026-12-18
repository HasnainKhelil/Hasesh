import csv
from decimal import Decimal as D
from pathlib import Path
from typing import Any

from .models import Z


def rolling(
    rows: list[dict[str, D]],
    weights: list[D] | None = None,
    actuals: list[D] | None = None,
    months: int = 18,
) -> list[dict[str, Any]]:
    w = weights or [D(1)] * 12
    actuals = actuals or []
    if len(w) != 12 or min(w) < 0 or not sum(w) or not 12 <= months <= 18 or len(actuals) > months:
        raise ValueError("Invalid phasing")
    out = []
    for i in range(months):
        r = rows[i // 12]
        part = w[i % 12] / sum(w)
        plan = r["plan_profit"] * part
        value = actuals[i] if i < len(actuals) else r["ebitda"] * part
        out.append(
            {
                "month": i + 1,
                "quarter": 1 + i // 3,
                "source": "Actual" if i < len(actuals) else "Forecast",
                "budget": plan,
                "value": value,
                "variance": value - plan,
            }
        )
    return out


def bridge(path: Path) -> dict[str, D]:
    """Signed contribution by item. Costs use negative rates."""
    parts = dict.fromkeys(
        ["Budget", "Actual", "Price", "Volume", "Mix", "Efficiency", "FX", "New", "Discontinued"], Z
    )
    with path.open(encoding="utf-8-sig") as file:
        pairs = [
            tuple(
                D(r[k])
                for k in (
                    "budget_qty",
                    "actual_qty",
                    "budget_rate",
                    "actual_rate",
                    "budget_fx",
                    "actual_fx",
                    "efficiency",
                )
            )
            for r in csv.DictReader(file)
        ]
    total_b = sum(b for b, a, *_ in pairs if a and b)
    total_a = sum(a for b, a, *_ in pairs if a and b)
    for b, a, p, q, f, g, eff in pairs:
        parts["Budget"] += b * p * f
        parts["Actual"] += a * q * g
        if not b:
            parts["New"] += a * q * g
        elif not a:
            parts["Discontinued"] -= b * p * f
        else:
            fixed = b * total_a / total_b
            parts["Volume"] += (fixed - b) * p * f
            parts["Mix"] += (a - fixed) * p * f
            parts["Efficiency"] += eff
            parts["Price"] += a * (q - p) * f - eff
            parts["FX"] += a * q * (g - f)
    if abs(sum(parts.values()) - 2 * parts["Actual"]) > D(".01"):
        raise ValueError("Bridge drift")
    return parts
