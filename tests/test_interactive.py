import json

from elicit import interactive
from elicit.config import load_config
from elicit.gateway import Gateway
from elicit.mock import mock_responder


def run(tmp_path, monkeypatch, approve):
    monkeypatch.setattr(interactive, "OUTPUT_DIR", tmp_path)
    gateway = Gateway(load_config(), db_path=tmp_path / "mock.sqlite", mock=mock_responder)
    answers = iter(["Customers pick a service and a time slot.", "", "y" if approve else "n"])
    path = interactive.interview(gateway, "A booking site for a hair salon", ask=lambda _: next(answers), say=lambda *_: None)
    (folder,) = [p for p in tmp_path.iterdir() if p.is_dir()]
    return path, folder


def test_document_is_saved_only_after_approval(tmp_path, monkeypatch):
    path, folder = run(tmp_path, monkeypatch, approve=False)
    assert path is None
    assert not (folder / "requirements.md").exists()
    assert (folder / "ledger.json").exists()


def test_every_interview_leaves_an_audit_trail(tmp_path, monkeypatch):
    path, folder = run(tmp_path, monkeypatch, approve=True)
    assert path == folder / "requirements.md" and path.exists()
    events = [json.loads(line)["event"] for line in (folder / "trace.jsonl").read_text().splitlines()]
    assert events[0] == "plan" and "analysis" in events and events[-1] == "approval"
