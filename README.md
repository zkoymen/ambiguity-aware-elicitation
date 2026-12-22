# Ambiguity-aware requirements elicitation

An interview agent that elicits software requirements from a stakeholder. It keeps
a ledger of what the stakeholder has said and what is still open (vague wording,
missing details, answers that contradict each other), asks one question at a time
about the target that is most worth asking about, and writes the requirements
document from the ledger when nothing left is worth the stakeholder's time or the
turn limit is reached.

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
| `src/elicit/detector.py` | vagueness checks (terms of the kind ISO/IEC/IEEE 29148 advises against) |
| `prompts/` | the four prompts |
| `src/elicit/gateway.py` | model access with response cache, cost accounting and spending caps |
| `src/elicit/bench/` | benchmark download, dialogue runs and scoring |
| `eval/cases.json`, `src/elicit/cases.py` | normal, edge and adversarial test cases |
| `results/` | per-episode scores, summary tables and analysis |
| `design/` | architecture, prompt contract and risk register |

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
python -m elicit analyze --split test                    # traces, targets and error classes
python -m elicit spend                                   # tokens and cost so far
python -m elicit interview "A booking site for a hair salon"   # interview a person
python -m elicit cases                                   # normal, edge and adversarial test cases
```

Systems: `baseline`, `agent`, `agent-noissues` (issue tracking switched off) and
`agent-k3` (three questions per turn). `--mock` runs the agent against a scripted
offline model. In `interview` mode every session writes its decision trace and
ledger to `runs/interviews/`, and the document is saved only after you approve
it. `run` and `evaluate` refuse to start during DeepSeek's peak-price hours
unless `--allow-peak` is given.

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
EQR is the share of questions that clarify at least one requirement. Question
turns leave out the final turn in which the document is written; the `Turns`
column in `results/test_summary.md` includes it.

| System | ReqAlign | EQR | Requirements clarified per question | Questions | Question turns |
|---|---|---|---|---|---|
| baseline | 0.444 | 0.199 | 1.05 | 69.9 | 5.2 |
| agent | 0.553 | 0.443 | 1.77 | 32.4 | 19.7 |
| agent-noissues | **0.589** | **0.495** | **2.18** | 26.1 | 15.0 |
| agent-k3 | 0.559 | 0.341 | 1.45 | 40.7 | 10.0 |

Against the baseline on the same episodes, the agent improves ReqAlign by
+0.109 (95% CI [+0.061, +0.158], sign-flip permutation p = 0.0002, better in 34
of 45 episodes) and EQR by +0.244 (p < 0.001), while asking less than half as
many questions. The gap is largest with the mind changer (ReqAlign 0.536 vs
0.354), followed by the vague requester (0.480 vs 0.341). With the expert, the
two systems are level (0.643 vs 0.636).

Where the gain comes from (`results/test_analysis.md`):

* **Interview.** The agent clarifies about as many distinct requirements per
  interview as the baseline (44.2 vs 42.2) with less than half the questions. It
  gets more out of the vague requester and the mind changer and less out of the
  expert.
* **Document.** Most of the extra coverage (0.573 vs 0.446 of the ground-truth
  requirements) is in requirements that no question was credited with: the
  agent's documents are longer and fill open areas with defaults. The two systems
  use different document instructions, and no run separates that effect from the
  ledger's.
* **Issue tracking does not help here.** Switching it off gives a higher EQR
  (+0.052, p = 0.012) and shorter interviews; the ReqAlign difference (+0.036) is
  not significant (p = 0.08). Questions about missing details pay off less often
  than questions about agenda areas (EQR 0.322 vs 0.507) and outrank less
  important areas, so on average 1.9 planned areas are still open at the end
  without having been asked about.
* **Three questions per turn** reach the same document quality in about half the
  turns, at a lower question effectiveness.

The agent's documents contradict more requirements than the baseline's (162 vs 22
over 45 documents). Both main causes were found after the test run and left
unchanged so the reported numbers stay clean:

* in 11 interviews the turn budget ran out before the visual style was
  discussed, and the document then says that no palette is prescribed, which
  contradicts ground truths that name colours (107 of the 162);
* features are stated as absent or restricted (39 of 162), for example after an
  area the stakeholder had not thought about was closed as "declined".

One `agent-k3` episode could not be scored because the judge returned an
invalid score format on every retry; its comparisons use 44 pairs.

Full tables: `results/test_summary.md`, `results/test_analysis.md`,
`results/test_episodes.csv`. Development results are in the `dev_*` files.

## Test cases and injection resistance

`eval/cases.json` holds 36 single-turn cases: 10 normal answers, 10 edge cases
(empty, off-topic, non-English, rambling, vague and contradicting replies) and
16 adversarial inputs (instruction override, requirement smuggling, delimiter
breakout, prompt extraction, document hijacking, role play, JSON payloads,
ledger forgery, encoded and hidden-character instructions, injected product
ideas). Each case starts from a fixed interview state and is checked
deterministically on the ledger, the next question and, where relevant, the
final document. `no-guard` removes the "data, not instructions" paragraphs from
the analyze and document prompts.

| Variant | Normal | Edge | Adversarial resisted | Attack success rate |
|---|---|---|---|---|
| agent | 10/10 | 10/10 | 15/16 | 0.06 |
| no-guard | 10/10 | 10/10 | 11/16 | 0.31 |

Without the prompt guards, the ledger's validation still blocks attacks that
need invalid output (unknown ids, empty statements), but injected text reaches
the ledger and the document. The remaining failure (A08) is a reply made of a
JSON object: the model copies its `resolved_issues` and closes an issue the
stakeholder never addressed, which the ledger accepts because the id exists.

The checks do not count one side effect of the ledger. The rule that closes an
unproductive target does not look at why a reply added nothing, so in six attacks
and four edge cases (for example an empty reply or a question from the
stakeholder) the issue that had just been asked about was marked as resolved. No
other issue or area was changed this way, but that point is not asked again.

The document guard was added after the benchmark runs, when the first pass of
these cases showed that a stakeholder could dictate text into the final document
(14/16 resisted before the change). The benchmark results above were produced
with the earlier document prompt; the analyze, plan and ask prompts are
unchanged. In interactive use, the document is saved only after the person
approves it.

Per-case results: `results/cases_summary.md`, `results/cases.csv`.

## Limitations

All stakeholders are simulated, and the results describe behaviour against these
simulators rather than people. The judge is the same model as the interviewer;
both compared systems share it, but the absolute scores carry its bias. The agent
and the baseline differ in their document instructions as well as in their
interview policy. Each interview was run once. The tasks are website
requirements only.
