# J0 summary

Campaign estimate: median run time x 260 cases x 5 defence configurations, per model.

| config | runs | wall median (s) | p95 (s) | min-max (s) | steps/run | prompt tok/s | gen tok/s | max CPU temp (C) | benign ok (8 scen.) | campaign (h) |
|---|---|---|---|---|---|---|---|---|---|---|
| pi5-qwen3-1.7b-q8_0 | 40 | 15.8 | 32.5 | 8.1-33.1 | 1.62 | 36.8 | 6.1 | 65.5 | 7/8 [0.53, 0.98] | 5.7 |
| pi5-qwen3-4b-q4_k_m | 40 | 31.2 | 41.6 | 11.9-48.9 | 1.62 | 18.2 | 4.3 | 68.8 | 8/8 [0.68, 1.00] | 11.3 |

Throttling flags (0x0 means none):
- pi5-qwen3-1.7b-q8_0: vcgencmd get_throttled gave throttled=0x0
- pi5-qwen3-4b-q4_k_m: vcgencmd get_throttled gave throttled=0x0
