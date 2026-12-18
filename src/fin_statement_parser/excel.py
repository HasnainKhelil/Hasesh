import json
import re
from pathlib import Path
from typing import Any

from openpyxl import Workbook, load_workbook
from openpyxl.chart import BarChart, Reference
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter as col
from reportlab.pdfgen.canvas import Canvas

from .models import GRAPH, opening
from .review import review
from .schema import WorkflowRun
from .workflow import digest

A = "Assumptions & Checks"
H = "Opening"
Q = "Model-QA"
TABS = [
    "Cover & TOC",
    A,
    "Review Exceptions",
    "Raw Mapping & Lineage",
    H,
    "3-Statement",
    "Schedules",
    "DCF",
    "LBO",
    "Comps",
    "Budget & Variance",
    "Valuation Summary",
    "Sensitivity",
    "Monthly",
    "Ratios",
    Q,
    "Audit Manifest",
]


def safe(v: Any) -> Any:
    return "'" + v if isinstance(v, str) and v.startswith(("=", "+", "-", "@")) else v


def workbook(run: WorkflowRun, data: dict[str, Any]) -> Any:
    if run.step != 5 or run.model_hash != digest(data):
        raise ValueError("Review the current model first")
    b = Workbook()
    b.remove(b.active)
    for name in TABS:
        b.create_sheet(name)
    avg = data["mode"] == "average_balance"
    b.calculation.iterate = avg
    b.calculation.iterateCount = 100
    b.calculation.iterateDelta = 1e-10
    b.calculation.fullCalcOnLoad = True
    b.calculation.calcMode = "auto"
    d = data["drivers"]
    x = data["history"]
    h = opening(x, d)
    cover = b[TABS[0]]
    cover.append(["HASESH   /   REVIEW BOOK", safe(run.entity), run.currency, run.scenario])
    cover.append(["Control status", f"='{A}'!B2"])
    cover.append(["Reviewer", safe(run.reviewer), run.signed_at])
    for n in TABS[1:]:
        cover.append([n])
        cover.cell(cover.max_row, 1).hyperlink = f"#'{n}'!A1"
    for w in data["warnings"]:
        cover.append(["Review", w])
    raw = b["Raw Mapping & Lineage"]
    raw.append(list(run.facts[0].model_dump()))
    for f in run.facts:
        raw.append([safe(str(v)) if v is not None else "" for v in f.model_dump().values()])
    exc = b["Review Exceptions"]
    exc.append(["Reason", "Period", "Difference", "Sources", "Decision"])
    for item, decision in zip(review(run.facts), run.decisions, strict=True):
        exc.append(
            [
                item["reason"],
                item["period"],
                item["delta"],
                json.dumps(item["sources"]),
                safe(decision["comment"]),
            ]
        )
    meta = b["Audit Manifest"]
    meta.append(["Key", "Evidence"])
    for key, value in run.model_dump(exclude={"facts"}).items():
        meta.append([key, safe(str(value))])
    for i, r in enumerate(data["rows"], 1):
        meta.append([f"Y{i} solver", f"{r['iterations']} iterations | residual {r['residual']}"])
    meta.protection.sheet = True
    comp = b["Comps"]
    comp.append(
        [
            "Peer",
            "Market cap",
            "EV",
            "EV / Sales",
            "EV / EBITDA",
            "EV / EBIT",
            "P/E",
            "FCF yield",
            "Margin",
            "Outlier",
        ]
    )
    for name, m in data["comps"].get("companies", {}).items():
        comp.append([safe(name), *m.values()])
    last = comp.max_row
    if last > 1:
        for label, fn in [("Low", "MIN"), ("Median", "MEDIAN"), ("Mean", "AVERAGE"), ("High", "MAX")]:
            comp.append([label, None, None, None, f"={fn}(E2:E{last})"])
    else:
        comp.append(["No peers · exit multiple proxy"])
    ass = b[A]
    ass.append(["01    /    Drivers", "Value"])
    ass.append(
        [
            "Master check",
            '=IF(COUNTIF(\'Model-QA\'!B2:H2,"FAIL")>0,"FAIL",IF(COUNTIF(\'Model-QA\'!B2:H2,"WARN")>0,"WARN","PASS"))',
        ]
    )
    inputs = {}
    for key, value in {
        **d,
        "average": int(avg),
        "peer_multiple": d.get("peer_multiple", d["multiple"]),
    }.items():
        ass.append([key, value])
        inputs[key] = f"'{A}'!$B${ass.max_row}"
    ass[inputs["peer_multiple"].split("!")[1].replace("$", "")] = (
        f"='Comps'!E{last + 2}" if last > 1 else "=" + inputs["multiple"]
    )
    hist = b[H]
    hist.append(["Locked historical inputs", "Units"])
    base = {}
    for key, value in h.items():
        hist.append([key, value])
        base[key] = f"'{H}'!$B${hist.max_row}"
    for key, expr in {"a": "tla", "b": "tlb", "notes": "bonds", "junior": "mezz"}.items():
        hist[base[key].split("!")[1].replace("$", "")] = "=" + base["ebitda"] + "*" + inputs[expr]
    for key, expr in {
        "ebitda": base["ebit"] + "+" + base["da"],
        "plan_sales": base["revenue"],
        "lbo_cash": inputs["reserve"],
    }.items():
        hist[base[key].split("!")[1].replace("$", "")] = "=" + expr
    addr = {key: (tab, i) for tab, block in GRAPH.items() for i, key in enumerate(block, 2)}

    def ref(key: str, j: int) -> str:
        if j == 1:
            return base[key]
        tab, i = addr[key]
        return f"'{tab}'!{col(j)}{i}"

    def render(expr: str, j: int) -> str:
        def token(m: re.Match[str]) -> str:
            key = m.group()
            if key in ("min", "max"):
                return key.upper()
            if key == "year":
                return f"'{Q}'!{col(j)}$1"
            if key.startswith("p_"):
                return ref(key[2:], j - 1)
            if key.startswith("h_"):
                return base[key[2:]]
            if key in inputs:
                return str(inputs[key])
            return ref(key, j)

        return "=" + re.sub(r"[a-z_]+", token, expr.replace("**", "^"))

    for tab, block in GRAPH.items():
        sheet = b[tab]
        sheet.append([tab, *[f"Year {y}" for y in range(1, 8)]])
        for key, expr in block.items():
            if key == "interest" and not avg:
                expr = "coupon*p_debt"
            sheet.append([key] + [render(expr, j) for j in range(2, 9)])
    qa = b[Q]
    qa.append(["Control / Year", *range(1, 8)])
    qa.append(
        ["Status"]
        + [
            f'=IF(OR(MAX({c}3:{c}6)>0.01,{c}7<=0,{c}8<0,{c}11>0.01),"FAIL",IF(OR(MIN({c}9:{c}10)<0,$A$12="WARN"),"WARN","PASS"))'
            for c in "BCDEFGH"
        ]
    )
    for key in ["bs_check", "cash_check", "funding_check", "variance_check"]:
        qa.append([key] + ["=ABS(" + ref(key, j) + ")" for j in range(2, 9)])
    qa.append(["WACC less terminal"] + [render("wacc-terminal", j) for j in range(2, 9)])
    for key in ["cash", "leverage_room", "coverage_room"]:
        qa.append([key] + ["=" + ref(key, j) for j in range(2, 9)])
    qa.append(
        ["Opening balance"]
        + ["=ABS(" + base["assets"] + "-" + base["liabilities"] + "-" + base["equity"] + ")"] * 7
    )
    qa.append([run.certificate])
    for title, key in [("Monthly", "monthly"), ("Sensitivity", "grid")]:
        items = data["tests"][key] if key == "grid" else data[key]
        b[title].append(list(items[0]))
        for item in items:
            b[title].append(list(item.values()))
    b["Ratios"].append(["Historical indicator", "Value"])
    for key, value in data["ratios"].items():
        b["Ratios"].append([key, value])
    for key, v in data.get("variance", {}).items():
        b["Budget & Variance"].append([key, v])
    vs = b["Valuation Summary"]
    vs.append([])
    vs.append(["Football field / EV", "Low", "High"])
    vs.append(
        [
            "DCF",
            "=MIN('DCF'!H" + str(addr["ev"][1]) + ",'DCF'!H" + str(addr["exit_ev"][1]) + ")",
            "=MAX(" + ref("ev", 8) + "," + ref("exit_ev", 8) + ")",
        ]
    )
    vs.append(
        [
            "Peers" if last > 1 else "Proxy",
            f"='Comps'!E{last + 1}*" + base["ebitda"] if last > 1 else "=H3",
            f"='Comps'!E{last + 4}*" + base["ebitda"] if last > 1 else "=H3",
        ]
    )
    vs.append(["Buyout", "=H4-" + base["ebitda"], "=H4+" + base["ebitda"]])
    chart = BarChart()
    chart.type = "bar"
    chart.title = "Enterprise value   /   Low and high"
    chart.add_data(Reference(vs, min_col=2, max_col=3, min_row=6, max_row=9), titles_from_data=True)
    chart.set_categories(Reference(vs, min_col=1, min_row=7, max_row=9))
    vs.add_chart(chart, "A12")
    for ws in b:
        ws.freeze_panes = "B2"
        ws.sheet_view.showGridLines = False
        ws.sheet_properties.pageSetUpPr.fitToPage = True
        ws.page_setup.orientation = "landscape"
        ws.page_setup.fitToWidth = 1
        ws.page_setup.fitToHeight = 0
        ws.print_title_rows = "1:1"
        ws.sheet_properties.tabColor = "10AB91" if ws.title in GRAPH else "264567"
        ws.row_dimensions[1].height = 31
        for i in range(1, ws.max_column + 1):
            ws.column_dimensions[col(i)].width = (
                32 if i == 1 else (75 if ws.title == "Audit Manifest" else 19)
            )
        for row in ws:
            for cell in row:
                head = cell.row == 1
                formula = cell.data_type == "f"
                color = (
                    "FFFFFF"
                    if head
                    else (
                        "007457"
                        if formula and "!" in cell.value
                        else "111827"
                        if formula
                        else "145ED1"
                        if cell.data_type == "n"
                        else "254260"
                    )
                )
                cell.font = Font(name="Calibri", size=11, bold=head or cell.column == 1, color=color)
                cell.fill = PatternFill(
                    "solid", fgColor="102943" if head else ("E6F4F2" if cell.row % 2 == 0 else "F7FAFD")
                )
                if not head and (formula or cell.data_type == "n"):
                    cell.number_format = "#,##0.0000;[Red](#,##0.0000);0"
    return b


def fingerprint(book: Any) -> str:
    return digest(
        [
            (ws.title, c.coordinate, c.value)
            for ws in book
            for row in ws
            for c in row
            if c.data_type == "f"
        ]
    )


def audit(path: Path) -> dict[str, Any]:
    b = load_workbook(path)
    cache = load_workbook(path, data_only=True)
    errors = [f"Missing {n}" for n in TABS if n not in b.sheetnames]
    warnings = []
    if "Audit Manifest" in b and fingerprint(b) != b["Audit Manifest"]["D2"].value:
        errors.append("Formula inventory changed")
    for ws in b:
        for row in ws:
            for cell in row:
                if (
                    cell.data_type == "e"
                    or any(
                        e in str(cell.value) for e in ["#REF!", "#DIV/0!", "#VALUE!", "#NAME?", "#NUM!"]
                    )
                    or cache[ws.title][cell.coordinate].data_type == "e"
                ):
                    errors.append(ws.title + " " + cell.coordinate)
    if not errors:
        for ws in (b[A], b[H]):
            for key, value in list(ws.values)[2 if ws.title == A else 1 :]:
                if isinstance(value, str) and value.startswith("="):
                    continue
                if str(value) != str(b["Audit Manifest"]["D3"].value) and value is None:
                    errors.append(f"Missing {key}")
        if digest_inputs(b) != b["Audit Manifest"]["D3"].value:
            errors.append("Model inputs changed. Rebuild and review.")
        if b[Q]["A12"].value == "WARN":
            warnings.append("Model warnings")
        for c in "BCDEFGH":
            status = cache[Q][c + "2"].value
            if status == "FAIL":
                errors.append(c + " control failure")
            elif status == "WARN":
                warnings.append(c + " warning")
    return {
        "status": "FAIL" if errors else "WARN" if warnings else "PASS",
        "score": max(0, 100 - 20 * len(errors) - 5 * len(warnings)),
        "errors": errors,
        "warnings": warnings,
        "recalculated": Q in cache and cache[Q]["B2"].value is not None,
    }


def digest_inputs(b: Any) -> str:
    return digest(
        [
            (ws.title, c.coordinate, str(c.value))
            for ws in b
            for row in ws
            for c in row
            if c.data_type != "f"
            and c.value is not None
            and not (ws.title == "Audit Manifest" and c.coordinate in ("D2", "D3"))
        ]
    )


def export(path: Path, run: WorkflowRun, data: dict[str, Any]) -> dict[str, Any]:
    b = workbook(run, data)
    b["Audit Manifest"]["D2"] = fingerprint(b)
    b.save(path)
    b = load_workbook(path)
    b["Audit Manifest"]["D3"] = digest_inputs(b)
    b.save(path)
    result = audit(path)
    if result["errors"]:
        raise ValueError(result)
    path.with_suffix(".json").write_text(
        json.dumps(
            {"run": run.model_dump(mode="json"), "model": data, "qa": result}, default=str, indent=2
        ),
        encoding="utf8",
    )
    pdf = Canvas(str(path.with_suffix(".pdf")))
    pdf.setFillColor("#102943")
    pdf.rect(0, 700, 600, 150, fill=1, stroke=0)
    pdf.setFillColor("#6CFFE0")
    pdf.setFont("Helvetica-Bold", 21)
    pdf.drawString(36, 780, "HASESH   /   " + run.entity[:25])
    pdf.setFont("Helvetica", 13)
    pdf.drawString(36, 737, f"{run.scenario}    /    {run.currency}    /    QA {result['status']}")
    pdf.setFillColor("#102943")
    r = data["rows"][-1]
    for i, key in enumerate(
        ["ev", "exit_ev", "equity_value", "per_share", "wacc", "irr", "moic", "bs_check"]
    ):
        pdf.drawString(40, 655 - i * 40, key.replace("_", " ").title())
        pdf.drawRightString(540, 655 - i * 40, f"{r[key]:,.4f}")
    pdf.setFont("Helvetica", 9)
    pdf.drawString(40, 300, "Reviewed by " + run.reviewer + "   /   " + run.signed_at)
    pdf.drawString(40, 270, run.model_hash)
    for i, w in enumerate(data["warnings"][:10]):
        pdf.drawString(40, 235 - i * 16, w)
    pdf.drawString(
        40, 40, "Illustrative model. Review assumptions and exception evidence before reliance."
    )
    pdf.save()
    return result
