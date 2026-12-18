from datetime import date
from decimal import Decimal as D
from pathlib import Path

from fin_statement_parser.ingest import extract, match
from fin_statement_parser.review import latest, ratios, review
from fin_statement_parser.schema import Money


def test_fixtures() -> None:
    a = extract(Path("issuer.csv"))
    assert not review(a) and a[-1].value == 68960000000
    assert review(extract(Path("mismatch.csv")))[0]["delta"] == "-1"
    t = extract(Path("transition.csv"))
    assert len(review(t)) == 4
    assert next(iter(latest(t, date(2027, 6, 1)).values()))["ebit"] == 170
    assert next(iter(latest(t).values()))["ebit"] == 180
    assert extract(Path("messy.pdf"))[0].bbox
    assert len(latest(extract(Path("peers.csv")))) == 4
    assert ratios(next(iter(latest(extract(Path("demo.csv"))).values())))["ROE"] == D(".24")
    assert Money(amount=D("1.005"), currency="USD").rounded() == D("1.01")
    assert match("Turnover", lambda s: 1 / 0) == ("revenue", D(1))


def test_xml(tmp_path: Path) -> None:
    p = tmp_path / "filing.xhtml"
    p.write_text(
        '<html><context id="a"><instant>2025-12-31</instant></context><unit id="USD">USD</unit><nonFraction contextRef="a" unitRef="USD" name="us-gaap:Assets" scale="3">12</nonFraction></html>'
    )
    assert extract(p)[0].value == 12000
