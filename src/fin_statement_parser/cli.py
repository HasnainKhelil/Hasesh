import json
from pathlib import Path
from typing import Any

import typer
import yaml
from rich import print_json

from .excel import audit as check
from .excel import export
from .ingest import extract as parse
from .review import review
from .schema import WorkflowRun
from .storage import write_facts
from .workflow import analyze, build, collect, load, lock, save

REQUIRED = typer.Option(...)
app = typer.Typer(no_args_is_help=True)
model = typer.Typer()
app.add_typer(model, name="model")


@app.command()
def select(
    ticker: str = REQUIRED,
    peers: str = "",
    standard: str = "US_GAAP",
    currency: str = "USD",
    fiscal_end: str = "12-31",
    out: Path = Path("workspace.yaml"),
) -> None:
    run = WorkflowRun.model_validate_json(
        json.dumps(
            {
                "entity": ticker,
                "peers": peers.split(",") if peers else [],
                "standard": standard.upper(),
                "currency": currency,
                "fiscal_end": fiscal_end,
            }
        )
    )
    save(run, out)


@app.command()
def extract(
    source: Path,
    standard: str = "US_GAAP",
    out: Path = Path("normalized.json"),
    audit: Path = Path("qa_report.json"),
    workspace: Path | None = None,
) -> None:
    if workspace:
        run = collect(load(workspace), source)
        save(run, workspace)
        facts = list(run.facts)
    else:
        facts = parse(source, standard=standard.upper())
    write_facts(facts, out)
    audit.write_text(json.dumps(review(facts), indent=2), encoding="utf8")


@app.command()
def review_queue(run: Path = REQUIRED) -> None:
    state = load(run)
    print_json(data=review(state.facts) if state.step == 2 else [])


@app.command()
def compare_restatements(
    entity: str = REQUIRED,
    fy: int = REQUIRED,
    workspace: Path = Path("workspace.yaml"),
) -> None:
    print_json(
        data=[
            i
            for i in review(load(workspace).facts)
            if i["entity"] == entity
            and i["period"].startswith(str(fy))
            and i["reason"].startswith("Comparative")
        ]
    )


@model.command()
def run(
    workspace: Path = Path("workspace.yaml"),
    assumptions: Path = Path("base.yaml"),
    models: str = "all",
    out: Path = Path("model.xlsx"),
    reviewer: str = REQUIRED,
    comment: str = "",
) -> None:
    if models != "all":
        raise typer.BadParameter("Use all to keep the graph linked")
    config: dict[str, Any] = yaml.load(assumptions.read_text(encoding="utf8"), Loader=yaml.BaseLoader)
    state = lock(load(workspace), config, reviewer, comment)
    for step in (3, 4, 5):
        if step == 4:
            state, data = build(state, config)
        if step == 5:
            state, data = analyze(state, data)
        save(state, out.with_suffix(f".step{step}.yaml"))
    out.with_suffix(".config.yaml").write_text(yaml.safe_dump(config), encoding="utf8")
    print_json(data=export(out, state, data))


@model.command()
def qa(workbook: Path = REQUIRED) -> None:
    result = check(workbook)
    print_json(data=result)
    if result["errors"]:
        raise typer.Exit(1)


def main() -> None:
    app()


if __name__ == "__main__":
    main()
