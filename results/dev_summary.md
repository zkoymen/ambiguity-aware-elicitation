# Results on the dev split

| System | Persona | n | ReqAlign | EQR | AvgClarified | Questions | Turns | Violated |
|---|---|---|---|---|---|---|---|---|
| agent | expert | 5 | 0.719 | 0.467 | 2.63 | 29.0 | 18.2 | 1.2 |
| agent | vague | 5 | 0.558 | 0.397 | 1.72 | 32.0 | 21.0 | 0.4 |
| agent | changer | 5 | 0.586 | 0.375 | 1.59 | 31.0 | 20.8 | 0.2 |
| agent | all | 15 | 0.621 | 0.413 | 1.98 | 30.7 | 20.0 | 0.6 |
| baseline | expert | 5 | 0.598 | 0.305 | 1.63 | 40.0 | 3.8 | 0.0 |
| baseline | vague | 5 | 0.314 | 0.076 | 0.31 | 82.6 | 7.8 | 0.4 |
| baseline | changer | 5 | 0.378 | 0.126 | 0.49 | 75.2 | 6.8 | 0.2 |
| baseline | all | 15 | 0.430 | 0.169 | 0.81 | 65.9 | 6.1 | 0.2 |

Paired differences against the baseline (same task and persona):

| System | Metric | n | Mean diff | 95% CI | p | Wins/Losses |
|---|---|---|---|---|---|---|
| agent | reqalign | 15 | +0.191 | [+0.116, +0.268] | 0.0007 | 14/1 |
| agent | eqr | 15 | +0.244 | [+0.172, +0.312] | 0.0004 | 14/1 |
| agent | avg_clarified | 15 | +1.171 | [+0.849, +1.486] | 0.0003 | 14/1 |

Spend per system (dialogue + judge, USD): agent 0.7003, baseline 0.1991
