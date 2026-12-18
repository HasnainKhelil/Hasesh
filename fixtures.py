import csv
from pathlib import Path

from reportlab.lib import colors
from reportlab.platypus import SimpleDocTemplate, Table


def make() -> None:
    rows = []

    def add(
        entity: str,
        year: int,
        values: dict[str, int],
        filed: str,
        standard: str,
        version: str = "as_reported",
    ) -> None:
        for key, n in values.items():
            public = entity == "Issuer-Q"
            end = f"{year}-12-31" if not public else ("2024-09-28" if year == 2024 else "2023-09-30")
            start = f"{year}-01-01" if not public else ("2023-10-01" if year == 2024 else "2022-09-25")
            rows.append(
                [
                    entity,
                    key,
                    n,
                    start,
                    end,
                    filed,
                    standard,
                    version,
                    "millions" if public else "units",
                    "10-K" if public else "annual",
                ]
            )

    def save(name: str) -> None:
        with Path(name).open("w", newline="", encoding="utf8") as f:
            w = csv.writer(f)
            w.writerow(
                [
                    "entity",
                    "account",
                    "amount",
                    "start",
                    "end",
                    "filed",
                    "standard",
                    "version",
                    "scale",
                    "type",
                ]
            )
            w.writerows(rows)

    for y, vals in [
        (
            2023,
            [
                383285,
                214137,
                169148,
                54847,
                114301,
                113736,
                16741,
                96995,
                352583,
                290437,
                62146,
                29965,
                43715,
                29508,
                6331,
                62611,
            ],
        ),
        (
            2024,
            [
                391035,
                210352,
                180683,
                57467,
                123216,
                123485,
                29749,
                93736,
                364980,
                308030,
                56950,
                29943,
                45680,
                33410,
                7286,
                68960,
            ],
        ),
    ]:
        add(
            "Issuer-Q",
            y,
            dict(
                zip(
                    [
                        "revenue",
                        "cogs",
                        "gross",
                        "opex",
                        "ebit",
                        "ebt",
                        "tax",
                        "net",
                        "assets",
                        "liabilities",
                        "equity",
                        "cash",
                        "ppe",
                        "ar",
                        "inventory",
                        "ap",
                    ],
                    vals,
                )
            ),
            "2024-11-01",
            "US_GAAP",
        )
    save("issuer.csv")
    rows.clear()
    x = {
        "Turnover": 1000,
        "cogs": 600,
        "gross": 400,
        "opex": 230,
        "ebit": 170,
        "investing_income": 10,
        "pre_financing": 180,
        "interest": 20,
        "ebt": 160,
        "tax": 40,
        "net": 120,
        "assets": 1000,
        "liabilities": 500,
        "equity": 500,
        "cash": 150,
        "ar": 120,
        "inventory": 80,
        "ap": 100,
        "ppe": 600,
        "debt": 300,
        "retained": 350,
        "opening_cash": 100,
        "cfo": 140,
        "cfi": -60,
        "cff": -30,
        "fx": 0,
        "ending_cash": 150,
        "noncash": 40,
        "wc_change": -20,
        "capex": 60,
        "da": 40,
        "dividends": 30,
        "borrowing": 0,
        "repayment": 0,
        "shares": 100,
        "price": 14,
        "current_assets": 350,
        "current_liabilities": 200,
        "goodwill": 50,
        "mpm": 210,
        "mpm_adjustment": 40,
    }
    add("Aster", 2026, x, "2027-03-01", "IFRS_IAS1")
    rest = dict(x, opex=220, ebit=180, investing_income=0, mpm_adjustment=30)
    add("Aster", 2026, rest, "2028-03-01", "IFRS_18", "ifrs18_represented")
    add(
        "Aster",
        2027,
        dict(
            rest,
            opening_cash=150,
            ending_cash=200,
            cash=200,
            ppe=620,
            assets=1090,
            ar=140,
            equity=590,
            retained=440,
            current_assets=420,
        ),
        "2028-03-01",
        "IFRS_18",
    )
    save("transition.csv")
    rows.clear()
    for e, p in [("Aster", 14), ("Birch", 12), ("Cedar", 17), ("Elm", 19)]:
        add(e, 2026, dict(x, price=p), "2027-03-01", "IFRS_IAS1")
    save("peers.csv")
    rows[:] = [r for r in rows if r[0] == "Aster"]
    save("demo.csv")
    next(r for r in rows if r[1] == "liabilities")[2] = 501
    save("mismatch.csv")
    t = Table(
        [
            ["Account", "FY2025", "FY2026"],
            ["Total assets", "1,000", "1,090"],
            ["Liabilities", "500", "500"],
            ["Total Equity", "500", "590"],
            ["Net Sales", "950", "1,000"],
            ["FX", "(12)", "—"],
        ],
        style=[("GRID", (0, 0), (-1, -1), 1, colors.grey)],
    )
    SimpleDocTemplate("messy.pdf").build([t])


if __name__ == "__main__":
    make()
