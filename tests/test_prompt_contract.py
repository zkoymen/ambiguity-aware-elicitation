import json
import re

from elicit import prompts, schemas
from elicit.config import REPO_ROOT

CONTRACT = json.loads((REPO_ROOT / "design" / "prompt_contract.json").read_text(encoding="utf-8"))


def test_contract_covers_every_prompt_file():
    names = {p["name"] for p in CONTRACT["prompts"]}
    assert names == {path.stem for path in prompts.PROMPT_DIR.glob("*.md")}


def test_contract_inputs_match_prompt_placeholders():
    for entry in CONTRACT["prompts"]:
        system, user = prompts._load(entry["name"])
        slots = set(re.findall(r"\{\{(\w+)\}\}", system + user))
        assert slots == set(entry["inputs"]), entry["name"]


def test_contract_schemas_match_the_code():
    for entry in CONTRACT["prompts"]:
        output = entry["output"]
        if output["format"] == "json_object":
            model = getattr(schemas, output["schema_name"])
            assert output["schema"] == model.model_json_schema(), entry["name"]
