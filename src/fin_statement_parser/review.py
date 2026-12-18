from collections import defaultdict
from collections.abc import Callable, Iterable
from datetime import date
from decimal import Decimal as D
from typing import Any

from .schema import Fact


def snapshots(
    facts: Iterable[Fact], as_of: date = date.max
) -> dict[tuple[str, date, date, str], list[Fact]]:
    sets: dict[tuple[str, date, date, str], list[Fact]] = defaultdict(list)
    for f in facts:
        if f.filing_date <= as_of:
            sets[f.entity_id, f.period_end, f.filing_date, f.version_tag].append(f)
    return dict(sorted(sets.items()))


def amounts(rows: list[Fact]) -> dict[str, D]:
    if len({r.currency for r in rows}) != 1:
        raise ValueError("Mixed currencies")
    d: dict[str, D] = {}
    for f in rows:
        k = f.line_item_id
        d[k] = d.get(k, D(0)) + f.value
    return d


def latest(facts: Iterable[Fact], as_of: date = date.max) -> dict[tuple[str, date], dict[str, D]]:
    return {(e, end): amounts(rows) for (e, end, _, _), rows in snapshots(facts, as_of).items()}


def review(facts: Iterable[Fact], tol: D = D(".01")) -> list[dict[str, Any]]:
    issues: list[dict[str, Any]] = []
    history: dict[tuple[str, date], dict[str, D]] = {}
    checks = {
        "assets": "+liabilities +equity",
        "gross": "+revenue -cogs",
        "ebit": "+gross -opex",
        "pre_financing": "+ebit +investing_income",
        "ebt": "+pre_financing -interest",
        "net": "+ebt -tax",
        "cfo": "+net +noncash +wc_change",
        "ending_cash": "+opening_cash +cfo +cfi +cff +fx",
        "cash": "+ending_cash",
        "mpm": "+ebit +mpm_adjustment",
    }
    for (e, end, filed, version), rows in snapshots(facts).items():
        x = amounts(rows)

        def flag(
            reason: str,
            keys: list[str],
            delta: D = D(0),
            e: str = e,
            end: date = end,
            filed: date = filed,
            version: str = version,
            rows: list[Fact] = rows,
        ) -> None:
            issues.append(
                {
                    "entity": e,
                    "period": str(end),
                    "filed": str(filed),
                    "version": version,
                    "reason": reason,
                    "delta": str(delta),
                    "sources": [
                        {
                            "row": f.row_ref,
                            "page": f.page_num,
                            "table": f.table_index,
                            "bbox": [str(n) for n in f.bbox or ()],
                            "hash": f.source_doc_hash,
                            "label": f.label,
                        }
                        for f in rows
                        if f.line_item_id in keys
                    ],
                }
            )

        for k in x:
            same = [f for f in rows if f.line_item_id == k]
            if any(f.confidence < D(".9") for f in same):
                flag("Mapping " + k, [k])
            if len(same) > 1 and not all(f.filing_type == "TB" for f in same):
                flag("Duplicate " + k, [k])
        for k in ["assets", "liabilities", "equity"] + (
            ["ebit", "pre_financing"] if rows[0].standard == "IFRS_18" else []
        ):
            if k not in x:
                flag("Missing " + k, list(x)[:1])
        for k, expr in checks.items():
            terms = expr.split()
            if k == "net" and "discontinued" in x:
                terms.append("+discontinued")
            keys = [k] + [t[1:] for t in terms]
            if all(n in x for n in keys):
                delta = x[k] - sum(x[t[1:]] * (1 if t[0] == "+" else -1) for t in terms)
                if abs(delta) > tol:
                    flag("Identity " + k, keys, delta)
        old = history.get((e, end), {})
        for k in sorted(x.keys() & old.keys()):
            if abs(x[k] - old[k]) > tol:
                flag("Comparative " + k, [k], x[k] - old[k])
        prev = next((v for (ent, dt), v in reversed(history.items()) if ent == e and dt < end), {})
        for k, opening, plus, minus in [
            ("ppe", "ppe", "capex", "da"),
            ("debt", "debt", "borrowing", "repayment"),
            ("retained", "retained", "net", "dividends"),
            ("opening_cash", "cash", "", ""),
        ]:
            if opening in prev and k in x and (not plus or (plus in x and minus in x)):
                delta = x[k] - prev[opening] - x.get(plus, D(0)) + x.get(minus, D(0))
                if abs(delta) > tol:
                    flag("Roll-forward " + k, [k, plus, minus], delta)
        history[e, end] = x
    return issues


def ratios(x: dict[str, D], prev: dict[str, D] | None = None) -> dict[str, D | None]:
    def avg(k: str) -> D:
        return (x[k] + (prev or x)[k]) / 2

    def div(a: D, b: D) -> D:
        return a / b

    def capital() -> D:
        return avg("equity") + avg("debt") - avg("cash")

    def nopat() -> D:
        return x["ebit"] * (1 - x["tax"] / x["ebt"])

    def ev() -> D:
        return x["shares"] * x["price"] + x["debt"] - x["cash"] + x.get("lease", D(0))

    def ebitda() -> D:
        return x["ebit"] + x["da"]

    def fcf() -> D:
        return x["cfo"] - x["capex"]

    fs: dict[str, Callable[[], D]] = {
        "ROCE": lambda: x["ebit"] / (avg("assets") - avg("current_liabilities")),
        "ROIC": lambda: nopat() / capital(),
        "ROIC ex goodwill": lambda: nopat() / (capital() - avg("goodwill")),
        "ROE": lambda: x["net"] / avg("equity"),
        "DuPont 3": lambda: (
            x["net"] / x["revenue"] * x["revenue"] / avg("assets") * avg("assets") / avg("equity")
        ),
        "DuPont 5": lambda: (
            x["net"]
            / x["ebt"]
            * x["ebt"]
            / x["ebit"]
            * x["ebit"]
            / x["revenue"]
            * x["revenue"]
            / avg("assets")
            * avg("assets")
            / avg("equity")
        ),
        "Gross margin": lambda: x["gross"] / x["revenue"],
        "EBITDA margin": lambda: ebitda() / x["revenue"],
        "EBIT margin": lambda: x["ebit"] / x["revenue"],
        "Net margin": lambda: x["net"] / x["revenue"],
        "EV/Sales": lambda: ev() / x["revenue"],
        "EV/EBITDA": lambda: ev() / ebitda(),
        "EV/EBIT": lambda: ev() / x["ebit"],
        "P/E": lambda: x["shares"] * x["price"] / x["net"],
        "P/FCF": lambda: x["shares"] * x["price"] / fcf(),
        "Leverage": lambda: (x["debt"] - x["cash"]) / ebitda(),
        "EBIT cover": lambda: x["ebit"] / x["interest"],
        "EBITDA cover": lambda: ebitda() / x["interest"],
        "DSCR": lambda: (fcf() + x["interest"]) / (x["interest"] + x["repayment"]),
        "Current": lambda: x["current_assets"] / x["current_liabilities"],
        "Quick": lambda: (x["current_assets"] - x["inventory"]) / x["current_liabilities"],
        "DSO": lambda: 365 * avg("ar") / x["revenue"],
        "DIO": lambda: 365 * avg("inventory") / x["cogs"],
        "DPO": lambda: 365 * avg("ap") / x["cogs"],
        "FCF/EBITDA": lambda: fcf() / ebitda(),
        "FCF/NI": lambda: fcf() / x["net"],
        "Altman Z": lambda: (
            (
                D("1.2") * (x["current_assets"] - x["current_liabilities"])
                + D("1.4") * x["retained"]
                + D("3.3") * x["ebit"]
                + x["revenue"]
            )
            / x["assets"]
            + D(".6") * x["shares"] * x["price"] / x["liabilities"]
        ),
    }
    out: dict[str, D | None] = {}
    for key, fn in fs.items():
        try:
            out[key] = fn()
        except (KeyError, ArithmeticError):
            out[key] = None
    try:
        out["CCC"] = fs["DSO"]() + fs["DIO"]() - fs["DPO"]()
        if prev:
            p = prev
            out["Piotroski F"] = D(
                sum(
                    [
                        x["net"] > 0,
                        x["cfo"] > 0,
                        x["net"] / x["assets"] > p["net"] / p["assets"],
                        x["cfo"] > x["net"],
                        x["debt"] / x["assets"] < p["debt"] / p["assets"],
                        fs["Current"]() > p["current_assets"] / p["current_liabilities"],
                        x["shares"] <= p["shares"],
                        fs["Gross margin"]() > p["gross"] / p["revenue"],
                        x["revenue"] / x["assets"] > p["revenue"] / p["assets"],
                    ]
                )
            )
    except (KeyError, ArithmeticError):
        pass
    return out
