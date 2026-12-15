"""Interview a person in the terminal.

Every interview writes its decision trace and final ledger to its own folder
under runs/interviews/, whatever the outcome. The requirements document is saved
there only after the reviewer approves it: this is the human approval gate.
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from .agent import ElicitationAgent
from .config import REPO_ROOT
from .gateway import Gateway, tagged

OUTPUT_DIR = REPO_ROOT / "runs" / "interviews"


def interview(gateway: Gateway, idea: str, ask=input, say=print) -> Path | None:
    alias = gateway.config.roles["assistant"]
    folder = OUTPUT_DIR / f"{datetime.now():%Y%m%d-%H%M%S}"
    folder.mkdir(parents=True, exist_ok=True)
    trace_path = folder / "trace.jsonl"

    def trace(record: dict) -> None:
        with trace_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")

    def llm(messages, json_mode):
        options = {"temperature": 0.0, "max_tokens": 8192}
        if json_mode:
            options["response_format"] = {"type": "json_object"}
        return gateway.text(alias, messages, **options)

    agent = ElicitationAgent(llm=llm, trace=trace)
    say("Type your answers. An empty line ends the interview early.\n")
    with tagged(f"interview/{folder.name}"):
        message = agent.start(idea)
        while message is not None:
            say(f"\nAnalyst: {message}")
            answer = ask("You: ").strip()
            if not answer:
                break
            message = agent.reply(answer)
        document = agent.document()

    (folder / "ledger.json").write_text(
        json.dumps(agent.ledger.to_dict(), ensure_ascii=False, indent=1), encoding="utf-8"
    )
    say("\n" + document)
    approved = ask("\nApprove this document and save it? [y/N] ").strip().lower() == "y"
    trace({"event": "approval", "approved": approved})
    if not approved:
        say(f"Not saved. Trace and ledger: {folder}")
        return None
    path = folder / "requirements.md"
    path.write_text(document, encoding="utf-8")
    say(f"Saved to {path}")
    return path
