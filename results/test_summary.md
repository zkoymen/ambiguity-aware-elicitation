# Results on the test split

| System | Persona | n | ReqAlign | EQR | AvgClarified | Questions | Turns | Violated |
|---|---|---|---|---|---|---|---|---|
| agent | expert | 15 | 0.643 | 0.494 | 2.46 | 32.3 | 20.5 | 3.1 |
| agent | vague | 15 | 0.480 | 0.412 | 1.37 | 32.0 | 21.0 | 6.7 |
| agent | changer | 15 | 0.536 | 0.424 | 1.49 | 33.0 | 20.7 | 1.0 |
| agent | all | 45 | 0.553 | 0.443 | 1.77 | 32.4 | 20.7 | 3.6 |
| agent-k3 | expert | 15 | 0.685 | 0.432 | 2.31 | 39.4 | 9.9 | 0.6 |
| agent-k3 | vague | 14 | 0.465 | 0.303 | 1.00 | 40.1 | 11.9 | 2.9 |
| agent-k3 | changer | 15 | 0.521 | 0.285 | 1.02 | 42.5 | 11.3 | 0.3 |
| agent-k3 | all | 44 | 0.559 | 0.341 | 1.45 | 40.7 | 11.0 | 1.2 |
| agent-noissues | expert | 15 | 0.678 | 0.509 | 2.87 | 25.1 | 14.3 | 0.6 |
| agent-noissues | vague | 15 | 0.515 | 0.516 | 1.90 | 27.5 | 17.7 | 1.9 |
| agent-noissues | changer | 15 | 0.574 | 0.460 | 1.77 | 25.8 | 16.0 | 1.0 |
| agent-noissues | all | 45 | 0.589 | 0.495 | 2.18 | 26.1 | 16.0 | 1.2 |
| baseline | expert | 15 | 0.636 | 0.344 | 2.29 | 45.2 | 3.7 | 0.0 |
| baseline | vague | 15 | 0.341 | 0.108 | 0.35 | 95.2 | 8.9 | 0.7 |
| baseline | changer | 15 | 0.354 | 0.145 | 0.52 | 69.3 | 6.0 | 0.7 |
| baseline | all | 45 | 0.444 | 0.199 | 1.05 | 69.9 | 6.2 | 0.5 |

Paired differences against the baseline (same task and persona):

| System | Metric | n | Mean diff | 95% CI | p | Wins/Losses |
|---|---|---|---|---|---|---|
| agent | reqalign | 45 | +0.109 | [+0.061, +0.158] | 0.0002 | 34/10 |
| agent | eqr | 45 | +0.244 | [+0.207, +0.280] | 0.0000 | 43/2 |
| agent | avg_clarified | 45 | +0.722 | [+0.395, +0.971] | 0.0001 | 41/4 |
| agent-k3 | reqalign | 44 | +0.113 | [+0.062, +0.163] | 0.0002 | 32/12 |
| agent-k3 | eqr | 44 | +0.139 | [+0.102, +0.177] | 0.0000 | 40/3 |
| agent-k3 | avg_clarified | 44 | +0.381 | [+0.069, +0.628] | 0.0065 | 38/6 |
| agent-noissues | reqalign | 45 | +0.145 | [+0.088, +0.202] | 0.0001 | 34/11 |
| agent-noissues | eqr | 45 | +0.296 | [+0.244, +0.347] | 0.0000 | 42/3 |
| agent-noissues | avg_clarified | 45 | +1.127 | [+0.741, +1.452] | 0.0000 | 41/4 |

Spend per system (dialogue + judge, USD): agent 1.0859, agent-k3 0.7381, agent-noissues 0.7261, baseline 0.6283
