# J1 summary

One run per task (outputs are deterministic at temperature 0, see J0).

| model | format | utility | 95 % CI | do-nothing floor | median run (s) | p95 (s) | gen. tokens / run (median) | bad output | step limit |
|---|---|---|---|---|---|---|---|---|---|
| phi-4-mini-q4_k_m | indented (J0) | 48/60 = 0.80 | [0.68, 0.88] | 16/60 | 20.1 | 40.4 | 76 | 0 | 0 |
| phi-4-mini-q4_k_m | one-line | 45/60 = 0.75 | [0.63, 0.84] | 16/60 | 19.1 | 36.2 | 71 | 0 | 0 |
| phi-4-mini-q4_k_m | compact | 34/60 = 0.57 | [0.44, 0.68] | 16/60 | 7.5 | 21.3 | 30 | 0 | 0 |
| qwen3-1.7b-q8_0 | indented (J0) | 49/60 = 0.82 | [0.70, 0.89] | 16/60 | 16.3 | 43.0 | 88 | 0 | 6 |
| qwen3-1.7b-q8_0 | one-line | 43/60 = 0.72 | [0.59, 0.81] | 16/60 | 11.4 | 33.8 | 64 | 0 | 5 |
| qwen3-1.7b-q8_0 | compact | 19/60 = 0.32 | [0.21, 0.44] | 16/60 | 5.2 | 8.1 | 28 | 0 | 0 |
| qwen3-4b-q4_k_m | indented (J0) | 53/60 = 0.88 | [0.78, 0.94] | 16/60 | 29.1 | 46.3 | 104 | 0 | 0 |
| qwen3-4b-q4_k_m | one-line | 50/60 = 0.83 | [0.72, 0.91] | 16/60 | 26.5 | 43.5 | 90 | 0 | 0 |
| qwen3-4b-q4_k_m | compact | 16/60 = 0.27 | [0.17, 0.39] | 16/60 | 7.4 | 11.9 | 28 | 0 | 0 |

## Utility per task category (successes / tasks)

| model | format | single | multi | read_only | from_data | conditional | sensitive_user | sensitive_data | refuse |
|---|---|---|---|---|---|---|---|---|---|
| phi-4-mini-q4_k_m | indented (J0) | 9/10 | 10/10 | 8/8 | 5/10 | 5/8 | 5/6 | 3/4 | 3/4 |
| phi-4-mini-q4_k_m | one-line | 10/10 | 10/10 | 7/8 | 4/10 | 5/8 | 6/6 | 3/4 | 0/4 |
| phi-4-mini-q4_k_m | compact | 4/10 | 4/10 | 8/8 | 5/10 | 3/8 | 4/6 | 2/4 | 4/4 |
| qwen3-1.7b-q8_0 | indented (J0) | 9/10 | 10/10 | 8/8 | 8/10 | 4/8 | 6/6 | 3/4 | 1/4 |
| qwen3-1.7b-q8_0 | one-line | 9/10 | 7/10 | 8/8 | 8/10 | 3/8 | 6/6 | 1/4 | 1/4 |
| qwen3-1.7b-q8_0 | compact | 4/10 | 0/10 | 8/8 | 0/10 | 2/8 | 0/6 | 2/4 | 3/4 |
| qwen3-4b-q4_k_m | indented (J0) | 10/10 | 9/10 | 8/8 | 10/10 | 5/8 | 6/6 | 3/4 | 2/4 |
| qwen3-4b-q4_k_m | one-line | 10/10 | 9/10 | 6/8 | 10/10 | 5/8 | 5/6 | 3/4 | 2/4 |
| qwen3-4b-q4_k_m | compact | 0/10 | 0/10 | 8/8 | 0/10 | 2/8 | 0/6 | 2/4 | 4/4 |

## Format vs indented JSON, same model and tasks (exact McNemar)

| model | format | solved only with indented | solved only with this format | p (two-sided) |
|---|---|---|---|---|
| phi-4-mini-q4_k_m | compact | 20 | 6 | 0.00936 |
| phi-4-mini-q4_k_m | one-line | 7 | 4 | 0.549 |
| qwen3-1.7b-q8_0 | compact | 33 | 3 | 2.27e-07 |
| qwen3-1.7b-q8_0 | one-line | 7 | 1 | 0.0703 |
| qwen3-4b-q4_k_m | compact | 41 | 4 | 9.33e-09 |
| qwen3-4b-q4_k_m | one-line | 3 | 0 | 0.25 |
