# Ambiguity-aware requirements elicitation

An interview agent that elicits software requirements from a stakeholder and
keeps track of what is still unclear. Instead of asking long lists of questions,
it keeps an explicit ledger of the stated requirements and their open issues
(vague wording, missing details, answers that contradict each other) and asks
about the target where an answer is worth the most. When nothing left is worth
the stakeholder's time, it writes the requirements document from the ledger.

The agent is evaluated on [ReqClarifyBench](https://zenodo.org/records/23031774),
whose LLM-simulated stakeholders come in three personas: an expert who answers in
detail, a vague requester who reveals details only when asked about them
specifically, and a mind changer who revises three requirements during the
interview.

## How it works

```
stakeholder reply
      │
      ▼
 analyze  ── model proposes ledger changes (new / revised requirements,
      │       resolved and new issues, covered areas) as validated JSON
      ▼
 ledger   ── applies only the changes it can validate; deterministic
      │       vagueness checks add issues the model missed
      ▼
 select   ── ranks open issues and uncovered areas by value minus asking
      │       burden; stops when no target clears the threshold
      ▼
 ask / document ── phrases one question about the chosen target, or writes
                   the final document from the ledger
```

* `src/elicit/agent.py` – the interview loop
* `src/elicit/ledger.py` – requirements, issues and agenda areas, with validation
* `src/elicit/selector.py` – value-versus-burden selection and the stop rule
* `src/elicit/detector.py` – vagueness checks based on the ISO/IEC/IEEE 29148 term list
* `prompts/` – the four prompts, versioned with the code
* `src/elicit/gateway.py` – model access with response caching, token and cost
  accounting and hard spending caps
* `src/elicit/bench/` – download, dialogue runs and scoring with ReqClarifyBench

Both systems in the comparison run through the benchmark's own dialogue runner:
the baseline is its default interviewer prompt, and the agent replaces only the
interviewer session. User simulation, the mind-change protocol, the 20-turn
limit and the three judge scripts are the benchmark's code, unmodified.

## Setup

Python 3.11 or newer.

```bash
python -m venv .venv
.venv/Scripts/activate        # or: source .venv/bin/activate
pip install -e ".[dev]"
python -m elicit fetch        # downloads and checks ReqClarifyBench (4 MB)
pytest
```

For real runs, copy `.env.example` to `.env` and add the API keys. Models,
sampling settings and spending caps are fixed in `config.toml`.

## Usage

```bash
python -m elicit split                                   # development and test tasks
python -m elicit run --system agent --split dev          # run interviews
python -m elicit evaluate --system agent --split dev     # score them
python -m elicit report --split dev                      # tables in results/
python -m elicit spend                                   # tokens and cost so far
python -m elicit interview "A booking site for a hair salon"   # interview a person
```

`--mock` runs the agent against a scripted offline model, which is what the tests
use. `run` and `evaluate` refuse to start during DeepSeek's peak-price hours
unless `--allow-peak` is given.

## Results

See `results/`.
