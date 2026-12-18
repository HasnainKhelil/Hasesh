from pathlib import Path

from fastapi.testclient import TestClient

from fin_statement_parser.api import app
from fin_statement_parser.storage import persist
from fin_statement_parser.workflow import load


def test_api(tmp_path, monkeypatch):
    text = Path("peers.csv").read_text()
    monkeypatch.chdir(tmp_path)
    client = TestClient(app)
    key = client.post(
        "/v1/extract", params={"entity": "Aster", "peers": "Birch,Cedar,Elm"}, json=text
    ).json()["run"]
    query = {"run": key}
    assert client.get("/v1/export/excel", params=query).status_code == 409
    assert client.post("/v1/models/run", params=dict(query, reviewer="test"), json={}).status_code == 200
    assert client.get("/v1/models/qa", params=query).json()["status"] == "PASS"
    assert persist("sqlite://", load(Path("runs") / key / "run.yaml"))
