"""Interview a person in the terminal.

The final document is written to disk only after the reviewer approves it, which
is the human approval gate described in the architecture notes.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from .agent import ElicitationAgent
from .config import REPO_ROOT
from .gateway import Gateway, tagged

OUTPUT_DIR = REPO_ROOT / "runs" / "interviews"


def interview(gateway: Gateway, idea: str) -> Path | None:
    alias = gateway.config.roles["assistant"]

    def llm(messages, json_mode):
        options = {"temperature": 0.0, "max_tokens": 8192}
        if json_mode:
            options["response_format"] = {"type": "json_object"}
        return gateway.text(alias, messages, **options)

    agent = ElicitationAgent(llm=llm)
    print("Type your answers. An empty line ends the interview early.\n")
    with tagged("interview"):
        message = agent.start(idea)
        while message is not None:
            print(f"\nAnalyst: {message}")
            answer = input("You: ").strip()
            if not answer:
                break
            message = agent.reply(answer)
        document = agent.document()

    print("\n" + document)
    choice = input("\nApprove this document and save it? [y/N] ").strip().lower()
    if choice != "y":
        print("Not saved.")
        return None
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    path = OUTPUT_DIR / f"requirements-{datetime.now():%Y%m%d-%H%M%S}.md"
    path.write_text(document, encoding="utf-8")
    print(f"Saved to {path}")
    return path
