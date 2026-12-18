import hashlib
import json
from datetime import UTC, date, datetime
from decimal import Decimal as D
from pathlib import Path
from typing import Any

import yaml

from .ingest import extract
from .models import drivers, peers, project, stress
from .planning import bridge, rolling
from .review import latest, ratios, review
from .schema import WorkflowRun


def digest(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, default=str, sort_keys=True).encode()).hexdigest()


def save(run: WorkflowRun, path: Path) -> None:
    path.write_text(yaml.safe_dump(run.model_dump(mode="json")), encoding="utf8")


def load(path: Path) -> WorkflowRun:
    return WorkflowRun.model_validate_json(json.dumps(yaml.safe_load(path.read_text(encoding="utf8"))))


def collect(run: WorkflowRun, path: Path) -> WorkflowRun:
    if run.step not in (1, 2):
        raise ValueError("Select entity first")
    f = extract(path, run.entity, run.standard, run.currency)
    if any(r.currency != run.currency for r in f):
        raise ValueError("Use one reporting currency")
    if {r.entity_id for r in f} - {run.entity, *run.peers}:
        raise ValueError("Declare each entity or peer first")
    return run.model_copy(
        update={
            "step": 2,
            "facts": run.facts + tuple(f),
            "inputs": {**run.inputs, path.name: f[0].source_doc_hash},
        }
    )


def lock(run: WorkflowRun, config: dict[str, Any], reviewer: str, note: str = "") -> WorkflowRun:
    if run.step != 2 or not run.facts or not reviewer.strip():
        raise ValueError("Collect filings and supply reviewer")
    issues = review(run.facts)
    if any(not q["reason"].startswith("Comparative") for q in issues):
        raise ValueError("Correct source or mapping before locking historicals")
    if issues and not note.strip():
        raise ValueError("Document the comparative differences")
    when = datetime.now(UTC).isoformat()
    decisions = tuple(
        {
            "issue": digest(q),
            "reason": q["reason"],
            "comment": note,
            "reviewer": reviewer,
            "timestamp": when,
        }
        for q in issues
    )
    return run.model_copy(
        update={
            "step": 3,
            "config_hash": digest(config),
            "reviewer": reviewer,
            "signed_at": when,
            "scenario": config.get("scenario", "Base"),
            "decisions": decisions,
        }
    )


def build(run: WorkflowRun, config: dict[str, Any]) -> tuple[WorkflowRun, dict[str, Any]]:
    if run.step != 3 or digest(config) != run.config_hash:
        raise ValueError("Lock inputs and assumptions first")
    snapshots = latest(run.facts, date.fromisoformat(config.get("as_of", "9999-12-31")))
    values = {e: v for (e, _), v in snapshots.items()}
    x = values.pop(run.entity)
    comp = peers(values, config.get("adjust") == "yes")
    d = drivers(config.get("drivers"), run.scenario)
    if comp:
        d["peer_multiple"] = comp["median"]
    mode = config.get("mode", "beginning_balance")
    rows = project(x, d, mode=mode)
    data = {
        "history": x,
        "drivers": d,
        "mode": mode,
        "rows": rows,
        "comps": comp,
        "ratios": ratios(x),
        "monthly": rolling(
            rows, [D(i) for i in config.get("weights", [])], [D(i) for i in config.get("actuals", [])]
        ),
        "scenarios": {
            s: project(x, drivers(config.get("drivers"), s), mode=mode)[-1]["ev"]
            for s in ["Base", "Upside", "Downside"]
        },
    }
    if config.get("variance"):
        data["variance"] = bridge(Path(config["variance"]))
    return run.model_copy(update={"step": 4, "model_hash": digest(data)}), data


def analyze(run: WorkflowRun, data: dict[str, Any]) -> tuple[WorkflowRun, dict[str, Any]]:
    if run.step != 4 or digest(data) != run.model_hash:
        raise ValueError("Rebuild changed projections")
    tests = stress(data["history"], data["drivers"], data["rows"])
    warnings = [
        f"Y{r['year']} {k}"
        for r in data["rows"]
        for k in ["cash", "leverage_room", "coverage_room"]
        if r[k] < 0
    ]
    if not tests["monotonic"]:
        warnings.append("Non-monotone sensitivity")
    if not data["comps"]:
        warnings.append("No peers supplied. Trading multiple is an assumption.")
    final = dict(data, tests=tests, warnings=warnings)
    return run.model_copy(
        update={"step": 5, "certificate": "WARN" if warnings else "PASS", "model_hash": digest(final)}
    ), final
