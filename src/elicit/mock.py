"""Offline stand-in for the model, used by the tests and by `--mock` runs.

It recognises the agent's four prompts by their system text and returns small,
valid outputs, so the whole agent loop can be exercised without an API key.
"""

from __future__ import annotations

import json
import re
from typing import Any

from .config import Model


def _user_text(messages: list[dict[str, Any]]) -> str:
    return next((m["content"] for m in reversed(messages) if m["role"] == "user"), "")


def mock_responder(model: Model, messages: list[dict[str, Any]], options: dict[str, Any]) -> str:
    system = messages[0]["content"] if messages and messages[0]["role"] == "system" else ""
    user = _user_text(messages)

    if "List the\nrequirement areas" in system or "requirement areas that an analyst" in system:
        return json.dumps(
            {
                "areas": [
                    {"name": "main workflow", "importance": 3},
                    {"name": "page content", "importance": 3},
                    {"name": "validation and errors", "importance": 2},
                    {"name": "visual style", "importance": 1},
                ]
            }
        )

    if "requirement ledger of an ongoing" in system:
        reply = re.search(r"<reply>\n(.*?)\n</reply>", user, re.S)
        text = (reply.group(1) if reply else "").strip()
        area = re.search(r'"name": "([^"]+)"', user)
        new = []
        if text and not text.lower().startswith(("either", "i haven't", "no preference")):
            sentence = text.split(".")[0].strip()
            new.append(
                {"area": area.group(1) if area else "main workflow", "statement": sentence, "evidence": sentence}
            )
        covered = [area.group(1)] if area and new else []
        return json.dumps(
            {
                "new_requirements": new,
                "revised_requirements": [],
                "resolved_issues": [],
                "new_issues": [],
                "covered_areas": covered,
                "declined_areas": [],
            }
        )

    if "decided what to ask about next" in system:
        target = re.search(r"Ask about these targets:\n1\. \[[a-z_]+\] (.+)", user)
        about = target.group(1).split(":")[-1].strip() if target else "the product"
        return json.dumps({"message": f"What should the {about} include?"})

    if "writing the final requirements" in system:
        statements = re.findall(r'"statement": "([^"]+)"', user)
        body = "\n".join(f"- {s}" for s in statements) or "- No requirements were recorded."
        return f"# Requirements\n\n## Agreed requirements\n\n{body}\n"

    return "Mock reply."
