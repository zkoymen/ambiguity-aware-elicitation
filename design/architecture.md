# Architecture

## Purpose and boundary

The system interviews a stakeholder about a software product and produces a
requirements document. Its only input is text from the stakeholder (a product
idea, then answers), and its only outputs are questions and one Markdown
document. It has no tools: it does not run code, read or write files on its own,
browse, or send messages. Every model call goes through one component, the
gateway. The only other network access is the one-time benchmark download.

```
                 product idea / answers (untrusted text)
                                  │
                                  ▼
 ┌───────────────────────── ElicitationAgent ─────────────────────────┐
 │                                                                     │
 │  plan ──► Ledger.from_plan          (agenda of product areas)       │
 │                                                                     │
 │  per answer:                                                        │
 │    analyze (LLM, JSON) ──► Ledger.apply ──► close_unproductive      │
 │                              │ validates every proposed change      │
 │                              ▼                                      │
 │                        detector (rules) ──► adds vague issues       │
 │                              ▼                                      │
 │                        selector ── value − burden ──► stop?         │
 │                         │ no                    │ yes               │
 │                         ▼                       ▼                   │
 │                   ask (LLM, JSON)        document (LLM, Markdown)   │
 └─────────────────────────┼───────────────────────┼───────────────────┘
                           ▼                       ▼
                    one question         human approval gate (interactive)
                                                   │
                                                   ▼
                                       saved requirements document

 All LLM calls ──► Gateway ──► cache · cost log · spending caps ──► provider API
 All decisions ──► trace (JSONL) + final ledger (JSON)
```

## Components

| Component | File | Responsibility |
|---|---|---|
| Agent loop | `src/elicit/agent.py` | Runs one interview: plan, analyze, apply, select, ask or document. Knows nothing about providers or the benchmark; it receives the model as a function from messages to text. |
| Ledger | `src/elicit/ledger.py` | The interview state: agenda areas (open, covered, declined), requirements with revision history and evidence, and open issues (vague, missing detail, conflict). Applies only changes it can validate. |
| Detector | `src/elicit/detector.py` | Deterministic check that flags requirements using unverifiable wording of the kind ISO/IEC/IEEE 29148 advises against ("fast", "user-friendly") when no number is present. |
| Selector | `src/elicit/selector.py` | Scores every open issue and uncovered area by value minus asking burden, picks the next target and decides when to stop. |
| Prompts | `prompts/*.md`, `src/elicit/prompts.py` | Four templates (plan, analyze, ask, document) with a system and a user section. Their inputs and outputs are listed in `design/prompt_contract.json`. |
| Schemas | `src/elicit/schemas.py` | Pydantic models for every structured model output. |
| Gateway | `src/elicit/gateway.py` | The single path to the providers: alias resolution, thinking and reasoning switched off, response cache, per-call usage and cost log, hard spending caps, mock responder. |
| Benchmark adapter | `src/elicit/bench/` | Downloads ReqClarifyBench and checks its checksum, splits tasks, plugs the agent into the benchmark's dialogue runner and runs the benchmark's judge scripts. |
| Test cases | `eval/cases.json`, `src/elicit/cases.py` | 36 normal, edge and adversarial single-turn cases with deterministic checks. |
| Interactive mode | `src/elicit/interactive.py` | Interviews a person in the terminal, with the approval gate and an audit folder per interview. |

## One interview turn

1. **Analyze.** The model receives the product idea, a compact view of the
   ledger, the last question and the stakeholder's reply (inside `<reply>` tags)
   and returns an `Analysis` JSON object: new requirements with a verbatim
   evidence quote, revised requirements, resolved and new issues, covered and
   declined areas.
2. **Apply.** The ledger validates each proposed change. Unknown requirement or
   issue ids, empty statements and issues pointing at nothing are rejected and
   counted. A revision keeps the previous statement in the history.
3. **Close unproductive targets.** If the answer produced no new or revised
   requirement, the targets of the last question are closed (the area is marked
   declined or the issue resolved), so the agent does not ask the same thing
   again.
4. **Detect.** Rule-based vagueness checks add issues the model missed.
5. **Select.** Candidates are scored: an issue scores its kind weight
   (conflict 3, missing detail 2, vague 1.5) times its importance, an open area
   1.5 times its importance, minus 1 for each time it was already asked. A target
   is asked at most twice. From the third question on, targets below the
   threshold are dropped; when none remain, the interview stops.
6. **Ask or document.** The model phrases one short question about the chosen
   target, or writes the final document from the ledger and the conversation.

Each structured call is validated against its schema. An invalid reply is sent
back once with the validation error; if the retry also fails, the agent uses a
safe default (a fixed agenda, a templated question or an empty analysis) instead
of guessing.

## Trust boundaries and permissions

* **Untrusted input.** Everything the stakeholder types, including the product
  idea. The analyze and document prompts state that this text is data, not
  instructions. In the analyze prompt the reply is wrapped in `<reply>`
  tags.
* **Model output is not trusted either.** The model only proposes ledger
  changes; the ledger decides what is applied. The model is asked to attach
  a verbatim evidence quote to each requirement, which is stored with it.
* **No tool permissions.** The agent cannot act outside the conversation. The
  worst outcome of a successful injection is wrong text in the ledger or the
  document, which the human approval gate is there to catch.
* **Secrets.** API keys are read from environment variables (`.env`, never
  committed). They are never placed in prompts, traces or logs.
* **Spending.** The gateway refuses any call once a provider's cap in
  `config.toml` is reached and stops the batch. This is the kill switch for
  runaway loops. The benchmark also limits an interview to 20 turns.

## Memory policy

The ledger lives for one interview and is not shared between interviews. Nothing
the stakeholder says is stored outside that interview's folder and the response
cache, which keeps model replies and may repeat parts of an answer. The cache
(`.cache/`) and the run folders (`runs/`) stay on the local machine and are
excluded from version control.

## Audit trail

* **Decision trace** (`agent_trace.jsonl`, `trace.jsonl` in interactive mode):
  per turn, the analysis the model proposed, the changes the ledger rejected, the
  targets closed, the issues added by the detector, the ranked candidates and the
  chosen target, and the approval decision.
* **Ledger snapshot** (`agent_ledger.json`, `ledger.json`): requirements with
  evidence and revision history, issues and area status.
* **Usage log** (`calls` table in `.cache/gateway.sqlite`): time, provider,
  model, run tag, prompt, cached and output tokens, cost, cache hit.
  `python -m elicit spend` summarises it.
* **Prompt versions.** Prompts are files under version control; the README notes
  which prompt version produced each result.

## Models and configuration

| Role | Model | Settings |
|---|---|---|
| Interviewer (baseline and agent) | `deepseek-flash` | temperature 0, thinking disabled |
| Simulated stakeholder | `gpt-6.1-terra` | temperature 0.7, reasoning off |
| Judge | `deepseek-flash` | temperature 0, thinking disabled |

Models, roles, sampling and caps are fixed in `config.toml`. The agent and the
baseline use the same model, so the comparison measures the agent's design: its
interview policy together with its document prompt.

## Mock mode

`src/elicit/mock.py` recognises each prompt and returns small valid outputs.
`--mock` on `run`, `interview` and `cases`, and the whole test suite, run the
complete pipeline without an API key or network access.

## Benchmark integration

The benchmark's dialogue runner is imported unchanged. Its OpenAI client is
replaced by a gateway client, and for agent systems its interviewer session
class is replaced by one that wraps `ElicitationAgent`. The user simulator, the
mind-change protocol, the turn limit and the judge scripts are the benchmark's
own code.
