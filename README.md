# Ambiguity-aware requirements elicitation

An interview agent that elicits software requirements from a stakeholder. It keeps
a ledger of what the stakeholder has said and what is still open (vague wording,
missing details, answers that contradict each other), asks one question at a time
about the target that is most worth asking about, and writes the requirements
document from the ledger when nothing left is worth the stakeholder's time.

The agent is evaluated on [ReqClarifyBench](https://zenodo.org/records/23031774).
Its stakeholders are simulated by an LLM in three personas: an expert who answers
in detail, a vague requester who gives details only when asked about them
specifically, and a mind changer who revises three requirements early in the
interview.

## How it works

```
stakeholder reply
      │
      ▼
 analyze  ── the model proposes ledger changes (new or revised requirements,
      │       resolved and new issues, covered areas) as JSON
      ▼
 ledger   ── applies only the changes it can validate; deterministic
      │       vagueness checks add issues the model missed
      ▼
 select   ── ranks open issues and uncovered areas by value minus asking
      │       burden, and stops when no target clears the threshold
      ▼
 ask / document ── one question about the chosen target, or the final
                   document written from the ledger
```

| Path | Contents |
|---|---|
| `src/elicit/agent.py` | interview loop |
| `src/elicit/ledger.py` | requirements, issues and agenda areas, with validation |
| `src/elicit/selector.py` | question selection and stop rule |
| `src/elicit/detector.py` | vagueness checks (ISO/IEC/IEEE 29148 term list) |
| `prompts/` | the four prompts |
| `src/elicit/gateway.py` | model access with response cache, cost accounting and spending caps |
| `src/elicit/bench/` | benchmark download, dialogue runs and scoring |
| `results/` | per-episode scores and summary tables |

Both systems in the comparison run through the benchmark's own dialogue runner.
The baseline is the benchmark's default interviewer prompt; the agent replaces
only the interviewer session. User simulation, the mind-change protocol, the
20-turn limit and the judge scripts are the benchmark's code, unmodified.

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
sampling settings and spending caps are set in `config.toml`.

## Usage

```bash
python -m elicit split                                   # development and test tasks
python -m elicit run --system agent --split test         # run interviews
python -m elicit evaluate --system agent --split test    # score them
python -m elicit report --split test                     # tables in results/
python -m elicit spend                                   # tokens and cost so far
python -m elicit interview "A booking site for a hair salon"   # interview a person
```

Systems: `baseline`, `agent`, `agent-noissues` (issue tracking switched off) and
`agent-k3` (three questions per turn). `--mock` runs the agent against a scripted
offline model. `run` and `evaluate` refuse to start during DeepSeek's peak-price
hours unless `--allow-peak` is given.

## Setting

| Role | Model |
|---|---|
| interviewer (baseline and agent) | `deepseek-flash`, temperature 0 |
| simulated stakeholder | `gpt-6.1-terra`, temperature 0.7 |
| judge | `deepseek-flash`, temperature 0 |

Thinking and reasoning modes are off for every model. Tasks come from the
WebGen-Bench part of ReqClarifyBench: 5 development tasks for tuning the prompts
and 15 held-out test tasks, each run with all three personas (45 test episodes
per system). The prompts were frozen before the test run.

## Results

Test split, means over 45 episodes. ReqAlign scores the final document against
the ground-truth atomic requirements (+1 covered, 0 missing, −1 contradicted).
EQR is the share of questions that clarify at least one requirement.

| System | ReqAlign | EQR | Requirements clarified per question | Questions | Turns |
|---|---|---|---|---|---|
| baseline | 0.444 | 0.199 | 1.05 | 69.9 | 6.2 |
| agent | 0.553 | 0.443 | 1.77 | 32.4 | 20.7 |
| agent-noissues | **0.589** | **0.495** | **2.18** | 26.1 | 16.0 |
| agent-k3 | 0.559 | 0.341 | 1.45 | 40.7 | 11.0 |

Against the baseline on the same episodes, the agent improves ReqAlign by
+0.109 (95% CI [+0.061, +0.158], sign-flip permutation p = 0.0002, better in 34
of 45 episodes) and EQR by +0.244 (p < 0.001), while asking less than half as
many questions. The gap is largest with the vague requester (ReqAlign 0.480 vs
0.341).

The ablations change the picture of where the gain comes from. Turning issue
tracking off gives the best scores and shorter interviews: on this benchmark the
ledger, the agenda and focused single questions carry the improvement, and the
extra clarification questions about vague wording do not pay off. The simulated
vague requester withholds details rather than using ambiguous language, which
limits what issue tracking can find. Asking three questions per turn reaches the
same document quality in about half the turns, at a lower question
effectiveness.

Most contradictions in the agent's documents come from two behaviours, found
after the test run and left unchanged so the reported numbers stay clean:

* an area the stakeholder had not thought about is closed as "declined", and the
  document then states that the feature is absent;
* when colours were never discussed, the document says that no palette is
  required, which contradicts tasks whose ground truth names colours.

One `agent-k3` episode could not be scored because the judge returned an
invalid score format on every retry; its comparisons use 44 pairs.

Full tables: `results/test_summary.md`, `results/test_episodes.csv`. Development
results are in the `dev_*` files.

## Limitations

All stakeholders are simulated, and the results describe behaviour against these
simulators rather than people. The judge is an LLM from the same family as the
interviewer; both compared systems share it, so the comparison is fair but the
absolute scores carry its bias. The tasks are website requirements only.
