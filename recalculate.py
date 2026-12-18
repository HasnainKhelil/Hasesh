"""Recalculate with a second engine and compare every forecast cell to Decimal."""

import subprocess
from decimal import Decimal as D
from pathlib import Path
from tempfile import TemporaryDirectory

from openpyxl import load_workbook

from fin_statement_parser.excel import export
from fin_statement_parser.models import GRAPH
from fin_statement_parser.workflow import WorkflowRun, analyze, build, collect, lock


def check() -> None:
    r = collect(WorkflowRun(entity="Aster", peers=("Birch", "Cedar", "Elm")), Path("peers.csv"))
    run, data = analyze(*build(lock(r, {}, "CI benchmark"), {}))
    path = Path("Hasesh.xlsx")
    assert export(path, run, data)["status"] == "PASS"
    with TemporaryDirectory() as temp:
        subprocess.run(
            ["libreoffice", "--headless", "--convert-to", "xlsx", "--outdir", temp, str(path)],
            check=True,
            timeout=100,
        )
        b = load_workbook(Path(temp) / path, data_only=True)
        for ws in b:
            for row in ws:
                for cell in row:
                    assert cell.data_type != "e", (ws.title, cell.coordinate, cell.value)
        for j, year in enumerate(data["rows"], 2):
            for tab, block in GRAPH.items():
                for i, key in enumerate(block, 2):
                    value = b[tab].cell(i, j).value
                    assert value is not None and abs(D(str(value)) - year[key]) < D(".00001"), (
                        tab,
                        key,
                        j,
                        value,
                        year[key],
                    )
            assert b["Model-QA"].cell(2, j).value == "PASS"
        assert b["Assumptions & Checks"]["B2"].value == "PASS"
        print("All years agree. Zero formula errors. All balance and funding checks passed.")


if __name__ == "__main__":
    check()
