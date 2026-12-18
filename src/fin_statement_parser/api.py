"""Local-only review API. Restrict untrusted traffic at your gateway."""

import json
from pathlib import Path
from typing import Annotated, Any
from uuid import uuid4

from fastapi import BackgroundTasks, Body, FastAPI, HTTPException
from fastapi.responses import FileResponse

from .excel import audit, export
from .review import review
from .schema import WorkflowRun
from .workflow import analyze, build, collect, load, lock, save

app = FastAPI(title="Hasesh")
ROOT = Path("runs")


def folder(run: str) -> Path:
    if not run.isalnum() or not (ROOT / run / "run.yaml").is_file():
        raise HTTPException(404, "Unknown run")
    return ROOT / run


@app.post("/v1/extract")
def extract(
    entity: str,
    csv_text: Annotated[str, Body()],
    peers: str = "",
    standard: str = "US_GAAP",
    currency: str = "USD",
) -> dict[str, Any]:
    key = uuid4().hex
    f = ROOT / key
    f.mkdir(parents=True)
    try:
        path = f / "source.csv"
        path.write_text(csv_text, encoding="utf8")
        r = WorkflowRun.model_validate_json(
            json.dumps(
                {
                    "entity": entity,
                    "peers": peers.split(",") if peers else [],
                    "standard": standard,
                    "currency": currency,
                }
            )
        )
        state = collect(r, path)
        save(state, f / "run.yaml")
        return {"run": key, "queue": review(state.facts)}
    except (ValueError, ArithmeticError, KeyError) as exc:
        raise HTTPException(422, str(exc)) from exc


@app.get("/v1/entities/{id}/financials")
def financials(id: str, run: str) -> list[dict[str, Any]]:
    return [r.model_dump(mode="json") for r in load(folder(run) / "run.yaml").facts if r.entity_id == id]


@app.get("/v1/review-queue")
def queue(run: str) -> list[dict[str, Any]]:
    state = load(folder(run) / "run.yaml")
    return review(state.facts) if state.step == 2 else []


def execute(f: Path, state: WorkflowRun, config: dict[str, Any]) -> None:
    try:
        r, data = build(state, config)
        save(r, f / "step4.yaml")
        final, model = analyze(r, data)
        export(f / "model.xlsx", final, model)
        save(final, f / "run.yaml")
        (f / "status").write_text("done")
    except Exception as exc:  # noqa: BLE001
        (f / "status").write_text("failed " + str(exc), encoding="utf8")


@app.post("/v1/models/run")
def start(
    run: str, config: dict[str, Any], reviewer: str, tasks: BackgroundTasks, comment: str = ""
) -> dict[str, str]:
    f = folder(run)
    if "variance" in config:
        raise HTTPException(422, "Filesystem inputs disabled")
    try:
        state = lock(load(f / "run.yaml"), config, reviewer, comment)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    try:
        with (f / "status").open("x") as stream:
            stream.write("running")
    except FileExistsError as exc:
        raise HTTPException(409, "Start a new run") from exc
    save(state, f / "step3.yaml")
    (f / "config.json").write_text(json.dumps(config))
    tasks.add_task(execute, f, state, config)
    return {"job": run}


@app.get("/v1/jobs/{run}")
def status(run: str) -> str:
    p = folder(run) / "status"
    return p.read_text(encoding="utf8") if p.exists() else "review"


def report(run: str) -> Path:
    if status(run) != "done":
        raise HTTPException(409, "Model not ready")
    return folder(run) / "model.xlsx"


@app.get("/v1/models/qa")
def qa(run: str) -> dict[str, Any]:
    return audit(report(run))


@app.get("/v1/export/excel")
def download(run: str) -> FileResponse:
    return FileResponse(report(run), filename="Hasesh.xlsx")
