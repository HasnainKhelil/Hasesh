from decimal import Decimal as D
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from openpyxl import load_workbook

from fin_statement_parser.excel import audit, export
from fin_statement_parser.models import drivers, project, sensitivity
from fin_statement_parser.planning import bridge
from fin_statement_parser.review import latest
from fin_statement_parser.workflow import WorkflowRun, analyze, build, collect, lock

RUN = collect(WorkflowRun(entity="Aster", peers=("Birch", "Cedar", "Elm")), Path("peers.csv"))
X = next(iter(latest(RUN.facts).values()))


@settings(max_examples=40, deadline=None)
@given(
    st.integers(-400, 1200),
    st.integers(0, 100),
    st.sampled_from(["average_balance", "beginning_balance"]),
)
def test_invariants(g: int, s: int, mode: str) -> None:
    d = drivers({"volume": D(g) / 10000, "sweep": D(s) / 100})
    rows = project(X, d, mode=mode)
    for r in rows:
        for key in ["bs_check", "cash_check", "funding_check", "variance_check", "residual"]:
            assert abs(r[key]) < D(".00001")
        assert abs(r["equity_value"] - r["ev"] - r["bridge"]) < D(".00001")
        assert all(isinstance(v, D) for v in r.values())
    assert (
        sensitivity(rows, rows[-1]["wacc"], d["terminal"], d["multiple"], d["midyear"])["growth"]
        == rows[-1]["ev"]
    )


def test_guards() -> None:
    with pytest.raises(ValueError):
        drivers({"tax_rate": 0.3})
    with pytest.raises(ValueError):
        project(X, drivers({"terminal": "1"}))
    bad = collect(WorkflowRun(entity="Aster"), Path("mismatch.csv"))
    with pytest.raises(ValueError):
        lock(bad, {}, "reviewer", "ignore")
    assert bridge(Path("variance.csv"))["Efficiency"] == -10


def test_workbook(tmp_path: Path) -> None:
    r, data = analyze(*build(lock(RUN, {}, "test"), {}))
    p = tmp_path / "report.xlsx"
    assert export(p, r, data)["status"] == "PASS"
    b = load_workbook(p)
    b["DCF"]["C4"] = 123
    b["3-Statement"]["B3"] = "=#REF!"
    b.save(p)
    assert audit(p)["status"] == "FAIL"
