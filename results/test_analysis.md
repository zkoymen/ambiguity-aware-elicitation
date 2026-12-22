# Analysis of the test split

Computed from the stored runs; no model calls.

## Agent variants against the full agent

| Comparison | n | Mean diff | 95% CI | p | Wins/Losses |
|---|---|---|---|---|---|
| agent-noissues/reqalign | 45 | +0.036 | [-0.003, +0.076] | 0.0801 | 27/17 |
| agent-noissues/eqr | 45 | +0.052 | [+0.012, +0.089] | 0.0116 | 29/16 |
| agent-k3/reqalign | 44 | +0.003 | [-0.037, +0.043] | 0.8932 | 20/22 |
| agent-k3/eqr | 44 | -0.104 | [-0.133, -0.074] | 0.0000 | 6/38 |

## ReqAlign against the baseline, by persona

| Comparison | n | Mean diff | 95% CI | p | Wins/Losses |
|---|---|---|---|---|---|
| agent/expert | 15 | +0.007 | [-0.085, +0.101] | 0.8876 | 8/7 |
| agent/vague | 15 | +0.139 | [+0.069, +0.207] | 0.0030 | 12/2 |
| agent/changer | 15 | +0.182 | [+0.119, +0.243] | 0.0006 | 14/1 |
| agent-noissues/expert | 15 | +0.042 | [-0.057, +0.143] | 0.4374 | 8/7 |
| agent-noissues/vague | 15 | +0.174 | [+0.083, +0.262] | 0.0040 | 13/2 |
| agent-noissues/changer | 15 | +0.220 | [+0.135, +0.308] | 0.0004 | 13/2 |
| agent-k3/expert | 15 | +0.049 | [-0.025, +0.125] | 0.2391 | 9/6 |
| agent-k3/vague | 14 | +0.124 | [+0.041, +0.202] | 0.0136 | 11/3 |
| agent-k3/changer | 15 | +0.167 | [+0.070, +0.255] | 0.0072 | 12/3 |

## ReqAlign against the baseline, by task

Personas averaged within each task; exact sign-flip test over tasks.

| System | Tasks | Mean diff | p | Better in |
|---|---|---|---|---|
| agent | 15 | +0.109 | 0.0017 | 13 |
| agent-noissues | 15 | +0.145 | 0.0026 | 11 |
| agent-k3 | 15 | +0.117 | 0.0053 | 13 |

## Where the documents' coverage comes from

Shares of the ground-truth atomic requirements. `Clarified` means the judge credited at least
one question with it; `covered, not clarified` is what the interviewer wrote without that.

| System | Clarified | Covered | Covered, clarified | Covered, not clarified | Words |
|---|---|---|---|---|---|
| baseline/all | 0.233 | 0.446 | 0.216 | 0.231 | 915 |
| baseline/expert | 0.407 | 0.636 | 0.379 | 0.257 | 1081 |
| baseline/vague | 0.129 | 0.345 | 0.117 | 0.227 | 809 |
| baseline/changer | 0.163 | 0.358 | 0.151 | 0.207 | 855 |
| agent/all | 0.248 | 0.573 | 0.235 | 0.338 | 1372 |
| agent/expert | 0.331 | 0.662 | 0.316 | 0.346 | 1431 |
| agent/vague | 0.201 | 0.516 | 0.182 | 0.335 | 1401 |
| agent/changer | 0.212 | 0.541 | 0.207 | 0.335 | 1285 |
| agent-noissues/all | 0.261 | 0.595 | 0.249 | 0.347 | 1341 |
| agent-noissues/expert | 0.327 | 0.682 | 0.314 | 0.368 | 1453 |
| agent-noissues/vague | 0.238 | 0.526 | 0.219 | 0.307 | 1302 |
| agent-noissues/changer | 0.218 | 0.579 | 0.213 | 0.366 | 1267 |
| agent-k3/all | 0.260 | 0.566 | 0.247 | 0.319 | 1131 |
| agent-k3/expert | 0.375 | 0.689 | 0.359 | 0.330 | 1273 |
| agent-k3/vague | 0.192 | 0.481 | 0.183 | 0.297 | 1102 |
| agent-k3/changer | 0.209 | 0.523 | 0.195 | 0.328 | 1016 |

Distinct atomic requirements clarified per interview: baseline 42.2, agent 44.2, agent-noissues 46.3, agent-k3 46.5.

## Interviews

| System | Question turns | Ended by the stop rule | Agenda areas never asked | Issues from the model | Issues from the rules | Rejected changes | Invalid outputs |
|---|---|---|---|---|---|---|---|
| agent | 19.7 | 5/45 | 1.91 | 785 | 28 | 7 | 0 |
| agent-noissues | 15.0 | 43/45 | 0.00 | 746 | 21 | 8 | 0 |
| agent-k3 | 10.0 | 44/44 | 0.00 | 731 | 18 | 11 | 0 |

## Questions by target

`Selected` counts targets chosen by the selector. The scores cover the atomic questions the
judge found in messages about a single kind of target.

| System | Target | Selected | Atomic questions | EQR | AvgClarified |
|---|---|---|---|---|---|
| agent | area | 450 | 814 | 0.507 | 2.14 |
| agent | missing_detail | 331 | 515 | 0.322 | 1.24 |
| agent | vague | 102 | 127 | 0.457 | 1.46 |
| agent | conflict | 4 | 4 | 0.750 | 1.50 |
| agent-noissues | area | 674 | 1176 | 0.492 | 2.15 |
| agent-k3 | area | 686 | 511 | 0.405 | 1.74 |
| agent-k3 | missing_detail | 472 | 176 | 0.222 | 0.98 |
| agent-k3 | vague | 88 | 15 | 0.333 | 1.40 |
| agent-k3 | conflict | 2 | 0 | | |

## Contradicted requirements

Classified by the document passage the judge quoted.

| System | Total | Palette statement | Feature stated as absent or restricted | Other |
|---|---|---|---|---|
| baseline | 22 | 0 | 10 | 12 |
| agent | 162 | 107 | 39 | 16 |
| agent-noissues | 53 | 0 | 23 | 30 |
| agent-k3 | 54 | 3 | 20 | 31 |

Interviews by whether the visual style area was asked about and whether a palette statement
contradicted the ground truth:

* agent: asked, clean 21; not asked, clean 13; not asked, contradicted 11
* agent-noissues: asked, clean 38; not asked, clean 7
* agent-k3: asked, clean 38; not asked, clean 5; not asked, contradicted 1

## Evidence quotes

Quotes stored in the ledger that occur in the stakeholder's replies
(ignoring case and punctuation):

* agent: 1181 of 1181
* agent-noissues: 1065 of 1068
* agent-k3: 932 of 932
