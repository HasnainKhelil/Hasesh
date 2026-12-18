import json
from pathlib import Path

from .schema import Fact, WorkflowRun


def write_facts(facts: list[Fact], p: Path) -> None:
    records = [f.model_dump(mode="json") for f in facts]
    if p.suffix == ".parquet":
        import pyarrow as pa
        import pyarrow.parquet as pq

        pq.write_table(pa.Table.from_pylist(records), p)
    elif p.suffix == ".jsonl":
        p.write_text("".join(json.dumps(r) + "\n" for r in records), encoding="utf8")
    else:
        p.write_text(json.dumps(records, indent=2), encoding="utf8")


def persist(url: str, run: WorkflowRun) -> str:
    import hashlib

    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session

    from .tables import Base, Observation, Receipt

    engine = create_engine(url)
    Base.metadata.create_all(engine)
    key = hashlib.sha256(run.model_dump_json().encode()).hexdigest()
    with Session(engine) as db, db.begin():
        if db.get(Receipt, key) is None:
            db.add(Receipt(id=key, payload=run.model_dump(mode="json")))
            db.flush()
            for n, f in enumerate(run.facts):
                db.add(
                    Observation(
                        run_id=key,
                        ordinal=n,
                        entity=f.entity_id,
                        period=f.period_end,
                        filed=f.filing_date,
                        line=f.line_item_id,
                        amount=f.value,
                        source=f.source_doc_hash,
                    )
                )
    return key
