import csv
import hashlib
import io
import json
import re
from datetime import date, datetime
from decimal import Decimal as D
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any, Protocol

from .schema import Fact, Suggestion

LINES = [
    "revenue",
    "cogs",
    "gross",
    "opex",
    "ebit",
    "investing_income",
    "pre_financing",
    "interest",
    "ebt",
    "tax",
    "discontinued",
    "net",
    "assets",
    "liabilities",
    "equity",
    "cash",
    "ar",
    "inventory",
    "ap",
    "ppe",
    "debt",
    "retained",
    "opening_cash",
    "cfo",
    "cfi",
    "cff",
    "fx",
    "ending_cash",
    "noncash",
    "wc_change",
    "capex",
    "da",
    "dividends",
    "borrowing",
    "repayment",
    "goodwill",
    "lease",
    "sbc",
    "intangibles",
    "shares",
    "options",
    "strike",
    "price",
    "preferred",
    "minority",
    "pensions",
    "associates",
    "other_assets",
    "current_assets",
    "current_liabilities",
    "mpm",
    "mpm_adjustment",
    "segment",
    "one_off",
    "ebitda",
    "short_debt",
]
GROUPS = {
    "Operating": "revenue cogs gross opex ebit",
    "Investing": "investing_income",
    "Financing": "interest",
    "Income Taxes": "tax",
    "Discontinued Operations": "discontinued",
}


def clean(x: str) -> str:
    return re.sub("[^a-z0-9]", "", x.lower())


ALIASES = {clean(k): k for k in LINES}
for key, names in {
    "revenue": "turnover|sales|net sales|total net sales|revenues|total operating revenue|revenuefromcontractwithcustomerexcludingassessedtax",
    "assets": "total assets",
    "liabilities": "total liabilities",
    "equity": "shareholders equity|stockholdersequity|total equity",
    "net": "profitloss|net income|netincomeloss",
    "gross": "gross profit|gross margin",
    "cogs": "cost of sales|cost of revenue",
    "opex": "operating expenses",
    "ebit": "operating profit|operating income|operatingincomeloss",
    "cash": "cash and cash equivalents|cashandcashequivalentsatcarryingvalue",
    "ar": "receivables|accounts receivable",
    "ap": "accounts payable",
    "inventory": "inventories|inventorynet",
    "da": "depreciation and amortization",
    "ppe": "propertyplantandequipmentnet",
    "tax": "income tax expense|incometaxexpensebenefit",
    "ebt": "profit before tax",
    "pre_financing": "profit before financing and income taxes",
    "cfo": "netcashprovidedbyusedinoperatingactivities",
    "cfi": "netcashprovidedbyusedininvestingactivities",
    "cff": "netcashprovidedbyusedinfinancingactivities",
    "debt": "longtermdebt",
    "retained": "retainedearningsaccumulateddeficit",
}.items():
    ALIASES.update({clean(n): key for n in names.split("|")})


class LLMExtractionFallback(Protocol):
    def __call__(self, label: str) -> str: ...


def match(label: str, fallback: LLMExtractionFallback | None = None) -> tuple[str, D]:
    k = clean(label.split(":")[-1])
    if k in ALIASES:
        return ALIASES[k], D(1)

    def score(a: str) -> D:
        return D(2 * sum(t.size for t in SequenceMatcher(None, k, a).get_matching_blocks())) / (
            len(k) + len(a)
        )

    best = max(ALIASES, key=score)
    if score(best) >= D(".8"):
        return ALIASES[best], min(D(".89"), score(best))
    if fallback:
        s = Suggestion.model_validate_json(fallback(label))
        if s.quote != label or s.line not in LINES:
            raise ValueError("Unverified suggestion")
        return s.line, min(s.confidence, D(".69"))
    return "unknown", D(0)


def num(v: Any) -> D:
    s = str(v).strip().replace(",", "").replace("$", "").replace("−", "-")
    if s in ("—", "–", "-"):
        return D(0)
    return D(s.replace("(", "-").replace(")", ""))


def table(rows: list[Any]) -> list[dict[str, Any]]:
    names = {
        "account": "label",
        "description": "label",
        "item": "label",
        "concept": "label",
        "lineitem": "label",
        "amount": "value",
        "balance": "value",
        "period": "year",
        "fy": "year",
        "fiscalyear": "year",
        "entityid": "entity",
        "periodend": "end",
        "periodstart": "start",
        "filingdate": "filed",
        "versiontag": "version",
        "filingtype": "type",
    }
    keys: list[str] = []
    out = []
    for i, row in enumerate(rows, 1):
        if not keys:
            cols = [names.get(clean(str(v)), clean(str(v))) for v in row]
            if "label" in cols:
                keys = cols
                if len(set(keys)) != len(keys):
                    raise ValueError("Duplicate headers")
            continue
        d = {
            k: (v.date().isoformat() if isinstance(v, datetime) else str(v).strip())
            for k, v in zip(keys, row)
            if v is not None and str(v).strip()
        }
        if not d:
            continue
        if "label" not in d:
            raise ValueError(f"Missing account on row {i}")
        d["row"] = str(i)
        if "debit" in keys or "credit" in keys:
            key, _ = match(d["label"])
            d["value"] = str(
                (num(d.get("debit", 0)) - num(d.get("credit", 0)))
                * (-1 if key in ["liabilities", "equity", "revenue", "ap", "retained", "debt"] else 1)
            )
            d["tb"] = "yes"
        if "value" in d:
            out.append(d)
        else:
            years = [k for k in d if re.fullmatch(r"(fy)?20\d\d", k)]
            if not years:
                raise ValueError(f"Missing amount at row {i}")
            out.extend(dict(d, year=k[-4:], value=d[k]) for k in years)
    return out


class CSVIngestor:
    def rows(self, p: Path) -> list[dict[str, Any]]:
        raw = p.read_text(encoding="utf-8-sig")
        sep = max(",;\t|", key=lambda x: sum(x in line for line in raw.splitlines()))
        return table(list(csv.reader(io.StringIO(raw), delimiter=sep)))


class ExcelIngestor:
    def rows(self, p: Path) -> list[dict[str, Any]]:
        import openpyxl

        book = openpyxl.load_workbook(p, read_only=True, data_only=True)
        try:
            return [dict(r, row=f"{ws.title}!{r['row']}") for ws in book for r in table(list(ws.values))]
        finally:
            book.close()


class PDFIngestor:
    def rows(self, p: Path) -> list[dict[str, Any]]:
        import pdfplumber

        out = []
        with pdfplumber.open(p) as doc:
            for page in doc.pages:
                tables = page.find_tables()
                for t, block in enumerate(tables, 1):
                    data = block.extract()
                    for r in table(data):
                        out.append(
                            dict(r, page=page.page_number, idx=t, box=block.rows[int(r["row"]) - 1].bbox)
                        )
                if not tables:
                    lines = page.extract_text_lines()
                    years = []
                    for i, line in enumerate(lines, 1):
                        text = line["text"]
                        if re.fullmatch(r"(?:.*?\s)?(?:20\d\d\s*)+", text):
                            years = re.findall(r"20\d\d", text)
                            continue
                        if years:
                            vals = text.rsplit(None, len(years))
                            if len(vals) == len(years) + 1 and all(
                                re.fullmatch(r"[-($\d.,)]+", v) for v in vals[1:]
                            ):
                                for y, v in zip(years, vals[1:]):
                                    out.append(
                                        {
                                            "label": vals[0],
                                            "year": y,
                                            "value": v,
                                            "row": str(i),
                                            "page": page.page_number,
                                            "idx": 1,
                                            "box": [line[k] for k in ("x0", "top", "x1", "bottom")],
                                        }
                                    )
        return out


class XBRLIngestor:
    def rows(self, p: Path) -> list[dict[str, Any]]:
        if p.suffix.lower() == ".json":
            out = []
            for k, f in json.loads(p.read_text(encoding="utf8"), parse_float=D)["facts"].items():
                dims = f["dimensions"]
                if "unit" not in dims:
                    continue
                start, *end = dims["period"].split("/")
                out.append(
                    {
                        "label": dims["concept"],
                        "end": (end or [start])[0][:10],
                        "currency": dims["unit"].split(":")[-1],
                        "value": f["value"],
                        "row": k,
                    }
                )
            return out
        from lxml import etree

        root = etree.parse(str(p), etree.XMLParser(resolve_entities=False, no_network=True))
        contexts = {}
        for ctx in root.xpath("//*[local-name()='context']"):
            contexts[ctx.get("id")] = {
                etree.QName(e).localname: e.text for e in ctx.iterdescendants() if isinstance(e.tag, str)
            }
        units = {
            u.get("id"): "".join(u.itertext()).strip().split(":")[-1]
            for u in root.xpath("//*[local-name()='unit']")
        }
        out = []
        for e in root.xpath("//*[@contextRef and @unitRef]"):
            ctx = contexts[e.get("contextRef")]
            if units[e.get("unitRef")] not in (
                "USD",
                "GBP",
                "EUR",
                "PKR",
                "JPY",
                "CAD",
                "AUD",
                "INR",
                "CNY",
                "CHF",
            ):
                continue
            v = "".join(e.itertext()).strip()
            if not v:
                continue
            out.append(
                {
                    "label": e.get("name") or etree.QName(e).localname,
                    "end": ctx.get("endDate") or ctx["instant"],
                    "start": ctx.get("startDate"),
                    "value": num(v)
                    * D(10) ** int(e.get("scale", "0"))
                    * (-1 if e.get("sign") == "-" else 1),
                    "currency": units[e.get("unitRef")],
                    "row": str(e.sourceline) + "/" + e.get("contextRef"),
                }
            )
        return out


class EDGARIngestor:
    def fetch(self, ticker: str, identity: str, path: Path, form: str = "10-K") -> Path:
        from edgar import Company, set_identity

        set_identity(identity)
        filing = Company(ticker).get_filings(form=form).latest()
        path.write_text(filing.html(), encoding="utf8")
        return path


def extract(
    path: Path,
    entity: str = "Target",
    standard: str = "US_GAAP",
    currency: str = "USD",
    fallback: LLMExtractionFallback | None = None,
    adapter: Any = None,
) -> list[Fact]:
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    parser: Any = adapter or {
        ".csv": CSVIngestor(),
        ".xlsx": ExcelIngestor(),
        ".pdf": PDFIngestor(),
    }.get(path.suffix.lower(), XBRLIngestor())
    facts = []
    for r in parser.rows(path):
        label = r["label"]
        key, confidence = match(label, fallback)
        end = date.fromisoformat(r.get("end") or str(r["year"]) + "-12-31")
        scale = r.get("scale", "units").lower()
        mag = 10 ** (3 * ["units", "thousands", "millions", "billions"].index(scale))
        data: dict[str, Any] = {
            "entity_id": r.get("entity", entity),
            "line_item_id": key,
            "label": label,
            "period_end": end,
            "period_start": date.fromisoformat(r["start"])
            if r.get("start")
            else end.replace(month=1, day=1),
            "fiscal_label": r.get("fiscallabel", f"FY{end.year}"),
            "filing_date": date.fromisoformat(r.get("filed", end.isoformat())),
            "filing_type": r.get("type", "TB" if "tb" in r else "annual"),
            "standard": r.get("standard", standard).upper(),
            "version_tag": r.get("version", "as_reported"),
            "currency": r.get("currency", currency).upper(),
            "value": num(r["value"]) * mag,
            "scale": scale,
            "category": next((g for g, ls in GROUPS.items() if key in ls.split()), ""),
            "source_doc_hash": digest,
            "row_ref": r["row"],
            "page_num": r.get("page"),
            "table_index": r.get("idx"),
            "bbox": tuple(D(str(v)) for v in r["box"]) if r.get("box") else None,
            "confidence": confidence,
        }
        facts.append(Fact(**data))
    if not facts:
        raise ValueError("No readable financial rows. Supply a labelled table, OCR adapter or CSV.")
    return facts
