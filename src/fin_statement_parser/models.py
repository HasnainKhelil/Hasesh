"""Ordered financial graph. Only module-owned expressions enter the interpreter."""

import ast
import operator
import random
import statistics
from decimal import Decimal as D
from functools import lru_cache
from typing import Any, Protocol

Z = D(0)
DEFAULTS = dict(
    zip(
        [
            "price_growth",
            "volume",
            "gross_margin",
            "expense",
            "da_rate",
            "maintenance",
            "expansion",
            "dso",
            "dio",
            "dpo",
            "tax_rate",
            "risk_free",
            "erp",
            "beta",
            "spread",
            "premium",
            "gearing",
            "terminal",
            "multiple",
            "midyear",
            "coupon",
            "amortization",
            "sweep",
            "reserve",
            "payout",
            "buyback",
            "sbc_rate",
            "nol_limit",
            "options",
            "strike",
            "stock_price",
            "entry",
            "fee",
            "rollover",
            "tla",
            "tlb",
            "bonds",
            "mezz",
            "rate_a",
            "rate_b",
            "rate_notes",
            "rate_mezz",
            "mandatory",
            "pik",
            "promote",
            "max_leverage",
            "min_cover",
            "stepup",
            "budget_growth",
            "budget_margin",
        ],
        map(
            D,
            [
                ".02",
                ".03",
                ".40",
                ".19",
                ".04",
                ".04",
                ".02",
                "44",
                "49",
                "61",
                ".25",
                ".04",
                ".055",
                "1",
                ".03",
                "0",
                ".35",
                ".025",
                "9",
                ".5",
                ".06",
                ".05",
                ".25",
                "30",
                ".2",
                "0",
                "0",
                "1",
                "0",
                "10",
                "14",
                "8",
                ".02",
                "0",
                "1.5",
                "1.5",
                "1",
                ".5",
                ".065",
                ".08",
                ".09",
                ".12",
                ".05",
                "0",
                "0",
                "6",
                "1.5",
                "0",
                ".04",
                ".20",
            ],
        ),
        strict=True,
    )
)
SCENARIOS = {"Base": D(0), "Upside": D(".03"), "Downside": D("-.03"), "Management": Z, "Custom": Z}


class TaxProvider(Protocol):
    def rate(self, year: int, earnings: D) -> D: ...


def drivers(config: dict[str, Any] | None = None, scenario: str = "Base") -> dict[str, D]:
    out = DEFAULTS.copy()
    out["volume"] += SCENARIOS[scenario]
    for k, v in (config or {}).items():
        if k not in out or isinstance(v, (bool, float)):
            raise ValueError(f"Unknown or non-decimal assumption {k}")
        out[k] = D(v)
    if not all(v.is_finite() for v in out.values()):
        raise ValueError("Non-finite input")
    for k in [
        "tax_rate",
        "gross_margin",
        "sweep",
        "payout",
        "amortization",
        "fee",
        "rollover",
        "mandatory",
        "pik",
        "promote",
        "nol_limit",
    ]:
        if not Z <= out[k] <= 1:
            raise ValueError(k)
    return out


@lru_cache(maxsize=512)
def parsed(s: str) -> ast.expr:
    return ast.parse(s, mode="eval").body


OPS: dict[type[Any], Any] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: operator.pow,
}


def calc(n: ast.expr, v: dict[str, D]) -> D:
    if isinstance(n, ast.Name):
        return v[n.id]
    if isinstance(n, ast.Constant) and isinstance(n.value, int):
        return D(n.value)
    if isinstance(n, ast.BinOp):
        return D(OPS[type(n.op)](calc(n.left, v), calc(n.right, v)))
    if isinstance(n, ast.Call) and isinstance(n.func, ast.Name):
        seq = [calc(a, v) for a in n.args]
        return min(seq) if n.func.id == "min" else max(seq)
    raise ValueError(ast.dump(n))


# p_ denotes prior period, h_ denotes locked opening history.
BLOCKS = {
    "Schedules": """
sales_factor (1+price_growth)*(1+volume)
ar p_revenue*sales_factor*dso/365
inventory p_revenue*sales_factor*(1-gross_margin)*dio/365
ap p_revenue*sales_factor*(1-gross_margin)*dpo/365
wc_change p_ar+p_inventory-p_ap-ar-inventory+ap
capex p_revenue*sales_factor*(maintenance+expansion)
da p_revenue*sales_factor*da_rate
ppe p_ppe+capex-da
sbc p_revenue*sales_factor*sbc_rate
""",
    "3-Statement": """
revenue p_revenue*sales_factor
cogs revenue*(1-gross_margin)
gross revenue-cogs
opex revenue*expense
ebitda gross-opex-sbc
ebit ebitda-da
interest coupon*(p_debt+average*(debt-p_debt)/2)
ebt ebit-interest
nol_used min(p_nol,max(0,ebt*nol_limit))
nol p_nol-nol_used+max(0,0-ebt)
tax max(0,ebt-nol_used)*tax_rate
net ebt-tax
dividends max(0,net*payout)
cfo net+da+sbc+wc_change
cfi 0-capex
required min(p_debt,h_debt*amortization)
free p_cash+cfo+cfi-dividends-buyback-required-reserve
draw max(0,0-free)
repayment required+min(p_debt-required,max(0,free*sweep))
debt p_debt+draw-repayment
cff draw-repayment-dividends-buyback
cash p_cash+cfo+cfi+cff
retained p_retained+net-dividends
equity p_equity+net-dividends+sbc-buyback
assets p_assets+cash-p_cash+ar-p_ar+inventory-p_inventory+ppe-p_ppe
liabilities p_liabilities+ap-p_ap+debt-p_debt
shares p_shares-buyback/stock_price
diluted shares+options*max(0,1-strike/stock_price)
bs_check assets-liabilities-equity
cash_check cash-p_cash-cfo-cfi-cff
""",
    "DCF": """
levered_beta beta*(1+(1-tax_rate)*gearing)
cost_equity risk_free+levered_beta*erp+premium
cost_debt risk_free+spread
wacc (cost_equity+gearing*cost_debt*(1-tax_rate))/(1+gearing)
fcff ebit*(1-tax_rate)+da+wc_change-capex+sbc
fcfe cfo-capex+draw-repayment
discount (1+wacc)**(year-midyear)
pv fcff/discount
cum_pv p_cum_pv+pv
gordon fcff*(1+terminal)/(wacc-terminal)
exit_tv ebitda*multiple
implied_multiple gordon/ebitda
implied_growth (exit_tv*wacc-fcff)/(exit_tv+fcff)
ev cum_pv+gordon/(1+wacc)**year
exit_ev cum_pv+exit_tv/(1+wacc)**year
bridge h_cash+h_associates+h_other_assets-h_debt-h_lease-h_minority-h_preferred-h_pensions
equity_value ev+bridge
per_share equity_value/(h_shares+options*max(0,1-strike/stock_price))
""",
    "LBO": """
purchase h_ebitda*entry
refinance h_debt
purchase_equity purchase+bridge
fees purchase*fee
uses purchase_equity+refinance+fees+reserve-h_cash
rolled purchase_equity*rollover
sponsor uses-rolled-h_ebitda*(tla+tlb+bonds+mezz)
sources sponsor+rolled+h_ebitda*(tla+tlb+bonds+mezz)
funding_check sources-uses
goodwill purchase_equity-h_equity-stepup
lbo_interest p_a*rate_a+p_b*rate_b+p_notes*rate_notes+p_junior*rate_mezz+p_revolver*coupon
pik_charge p_junior*rate_mezz*pik
fee_amort fees/7
lbo_tax max(0,ebit-stepup/7-lbo_interest-fee_amort)*tax_rate
available p_lbo_cash+ebitda+sbc+wc_change-capex-lbo_tax-lbo_interest+pik_charge-reserve
mandatory_a min(p_a,h_ebitda*tla*mandatory)
mandatory_b min(p_b,h_ebitda*tlb*mandatory)
surplus available-mandatory_a-mandatory_b
revolver max(0,p_revolver-surplus)
prepay max(0,surplus-p_revolver)*sweep
a max(0,p_a-mandatory_a-prepay)
b max(0,p_b-mandatory_b-max(0,prepay-(p_a-mandatory_a)))
notes p_notes
junior p_junior+pik_charge
lbo_cash reserve+available+revolver-p_revolver+a+b-p_a-p_b
net_debt revolver+a+b+notes+junior-lbo_cash
leverage_room max_leverage-net_debt/ebitda
coverage_room ebitda-min_cover*lbo_interest
exit_equity ebitda*multiple-net_debt
sponsor_exit (exit_equity-promote*max(0,exit_equity-sponsor-rolled))*sponsor/(sponsor+rolled)
moic max(0,sponsor_exit/sponsor)
irr moic**(1/year)-1
growth_value (ebitda-h_ebitda)*entry
expansion_value ebitda*(multiple-entry)
deleveraging h_ebitda*(tla+tlb+bonds+mezz)-reserve-net_debt
""",
    "Budget & Variance": """
plan_sales p_plan_sales*(1+budget_growth)
plan_profit plan_sales*budget_margin
sales_gap revenue-plan_sales
margin_gap ebitda-revenue*budget_margin
profit_gap sales_gap*budget_margin+margin_gap
variance_check profit_gap-ebitda+plan_profit
""",
    "Valuation Summary": """
dcf_value ev
trading_value h_ebitda*peer_multiple
buyout_value purchase
""",
}


def expressions() -> dict[str, dict[str, str]]:
    return {
        tab: dict(line.split(" ", 1) for line in block.strip().splitlines())
        for tab, block in BLOCKS.items()
    }


GRAPH = expressions()


def opening(x: dict[str, D], d: dict[str, D]) -> dict[str, D]:
    for k in [
        "assets",
        "liabilities",
        "equity",
        "revenue",
        "ebit",
        "da",
        "ppe",
        "cash",
        "ar",
        "ap",
        "inventory",
        "debt",
        "shares",
    ]:
        if k not in x:
            raise ValueError(f"Missing model input {k}")
    if abs(x["assets"] - x["liabilities"] - x["equity"]) > D(".01"):
        raise ValueError("Historical imbalance")
    h = dict.fromkeys(
        [
            "other_assets",
            "preferred",
            "minority",
            "pensions",
            "associates",
            "lease",
            "retained",
            "nol",
            "cum_pv",
            "revolver",
        ],
        Z,
    )
    h.update(x)
    h.update(ebitda=x["ebit"] + x["da"], plan_sales=x["revenue"], lbo_cash=d["reserve"])
    for name, key in zip(["a", "b", "notes", "junior"], ["tla", "tlb", "bonds", "mezz"]):
        h[name] = h["ebitda"] * d[key]
    return h


def project(
    x: dict[str, D],
    d: dict[str, D],
    years: int = 7,
    mode: str = "beginning_balance",
    provider: TaxProvider | None = None,
) -> list[dict[str, D]]:
    if mode not in ("beginning_balance", "average_balance") or not 1 <= years <= 30:
        raise ValueError("Unknown projection settings")
    h = opening(x, d)
    prev = h
    result = []
    for yr in range(1, years + 1):
        v = {
            **d,
            **{"h_" + k: n for k, n in h.items()},
            **{"p_" + k: n for k, n in prev.items()},
            "average": D(int(mode == "average_balance")),
            "year": D(yr),
            "debt": prev["debt"],
            "peer_multiple": d.get("peer_multiple", d["multiple"]),
        }
        for iteration in range(1, 101):
            guess = v["debt"]
            for block in GRAPH.values():
                for key, expr in block.items():
                    if key == "tax" and provider:
                        v["tax_rate"] = provider.rate(yr, v["ebt"])
                    v[key] = calc(parsed(expr), v)
                    if key == "wacc" and v[key] <= d["terminal"]:
                        raise ValueError("WACC must exceed growth")
            residual = abs(v["debt"] - guess) * v["average"]
            if residual <= D("1e-12"):
                break
        else:
            raise ValueError("Interest did not converge")
        if v["sponsor"] <= 0 or v["shares"] <= 0:
            raise ValueError("Invalid equity or share count")
        if max(abs(v[key]) for key in ("bs_check", "cash_check", "funding_check", "variance_check")) > D(
            ".01"
        ):
            raise ArithmeticError("Model imbalance")
        prev = {key: v[key] for block in GRAPH.values() for key in block}
        prev.update(iterations=D(iteration), residual=residual, year=D(yr))
        result.append(prev)
    return result


def sensitivity(rows: list[dict[str, D]], w: D, g: D, m: D, mid: D) -> dict[str, D]:
    if g >= w:
        raise ValueError("Invalid terminal spread")
    pv = sum((r["fcff"] / (1 + w) ** (r["year"] - mid) for r in rows), Z)
    return {
        "growth": pv + rows[-1]["fcff"] * (1 + g) / (w - g) / (1 + w) ** len(rows),
        "exit": pv + m * rows[-1]["ebitda"] / (1 + w) ** len(rows),
    }


def stress(
    x: dict[str, D], d: dict[str, D], rows: list[dict[str, D]], seed: int = 42, n: int = 200
) -> dict[str, Any]:
    w = rows[-1]["wacc"]
    g = d["terminal"]
    gap = min(D(".005"), (w - g) / 4)
    grid = [
        dict(
            wacc=w + i * gap,
            g=g + j * gap,
            multiple=d["multiple"] + j,
            **sensitivity(rows, w + i * gap, g + j * gap, d["multiple"] + j, d["midyear"]),
        )
        for i in (-1, 0, 1)
        for j in (-1, 0, 1)
    ]
    mono = all(grid[k]["growth"] >= grid[k + 3]["growth"] for k in range(6)) and all(
        grid[k]["growth"] <= grid[k + 1]["growth"] for k in (0, 1, 3, 4, 6, 7)
    )
    rng = random.Random(seed)
    sims = sorted(
        sensitivity(
            rows,
            w + gap * D(rng.randint(-100, 100)) / 100,
            g + gap * D(rng.randint(-100, 100)) / 100,
            d["multiple"],
            d["midyear"],
        )["growth"]
        for _ in range(n)
    )
    lo, hi = D("-.15"), D(".40")
    target = d["stock_price"]

    def price(v: D) -> D:
        return project(x, dict(d, volume=v), len(rows), "beginning_balance")[-1]["per_share"]

    implied = None
    if price(lo) <= target <= price(hi):
        for _ in range(45):
            mid = (lo + hi) / 2
            if price(mid) < target:
                lo = mid
            else:
                hi = mid
        implied = (1 + lo) * (1 + d["price_growth"]) - 1
    return {
        "grid": grid,
        "monotonic": mono,
        "implied_cagr": implied,
        "seed": seed,
        "simulations": sims,
        "entry_exit": [
            (
                d["entry"] + i,
                d["multiple"] + j,
                project(x, dict(d, entry=d["entry"] + i, multiple=d["multiple"] + j), len(rows))[-1][
                    "irr"
                ],
            )
            for i in (-1, 0, 1)
            for j in (-1, 0, 1)
        ],
    }


def peers(data: dict[str, dict[str, D]], adjust: bool = False) -> dict[str, Any]:
    result: dict[str, Any] = {}
    multiples = []
    for name, x in data.items():
        price = x["price"]
        market = price * x["shares"] + x.get("options", Z) * max(Z, price - x.get("strike", Z))
        ev = market + x["debt"] + x.get("lease", Z) - x["cash"]
        e = x["ebit"] + x["da"] + (x.get("sbc", Z) + x.get("one_off", Z) if adjust else Z)
        if e <= 0:
            raise ValueError("Exclude nonpositive EBITDA from trading set")
        multiples.append(ev / e)
        result[name] = {
            "market": market,
            "ev": ev,
            "sales": ev / x["revenue"],
            "multiple": ev / e,
            "ebit": ev / x["ebit"],
            "pe": market / x["net"] if x["net"] else None,
            "yield_fcf": (x["cfo"] - x["capex"]) / market,
            "margin": e / x["revenue"],
        }
    if not multiples:
        return {}
    q = statistics.quantiles(multiples, n=4, method="inclusive") if len(multiples) > 1 else multiples * 3
    for item in result.values():
        item["outlier"] = (
            not q[0] - D("1.5") * (q[2] - q[0]) <= item["multiple"] <= q[2] + D("1.5") * (q[2] - q[0])
        )
    return {
        "companies": result,
        "low": min(multiples),
        "p25": q[0],
        "median": q[1],
        "mean": statistics.mean(multiples),
        "p75": q[2],
        "high": max(multiples),
    }
