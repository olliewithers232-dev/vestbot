# Crypto family (BTC, ETH, SOL): results 2026-12-14

Data: Binance USD-M 1m via `RC.get` (2025-01-01 to 2026-06-30 only). IS = 2025, OOS = 2026H1. Costs: `CLASS_COSTS["crypto"]`, unchanged.
HYPE: no 1m history in `RC`, not tested. Code: `vestbot/strats/crypto.py`. All rows: `data/results_crypto.csv` (68 configs x {BTC, ETH, SOL, POOLED} = 272 rows, with `pass_single`, `nbr_pos_frac` and `pass_all`).
Every stop is at least 50 bp from entry. Median risk: 50–90 bp (shock/cascade/tod), 250–530 bp (pdr). Cost ≈ 0.06–0.10R per trade.

## Hypotheses and sources (grids fixed before any run)
1. **shock**: after a 15m/60m candle with |body| > k×ATR14, compare FADE (stop beyond the extreme + 0.25 ATR) with CONTINUATION (same stop distance on the other side). Grid: tf {15,60} × k {2,3,4} × mode {fade,cont} × target {1R,2R}; time exit 16 bars of tf (24 configs). Sources: short-horizon reversal after taker-driven 15m moves (arXiv 2608.21888, gross ~1.3 bp: too small to trade); liquidation cascades have no early warning, so don't fade them (arXiv 2607.27070); Caporale & Plastun (2019, J. Econ. Studies): crypto "overreaction" days show momentum in the overreaction's direction.
2. **cascade**: the liquidation proxy is the same candle test plus bar volume > vm × the 7-day median. Grid: tf {15,60} × k {1.5,2.5} × vm {3,5} × mode {fade,cont}, 1.5R (16 configs).
3. **tod**: intraday time-series momentum into the 00:00 UTC close (Shen, Urquhart & Wang 2022, Financial Review; Wen et al. 2022, NAJEF). Predictor: first-30-min return or day-so-far return. Entry at 22:00, 23:00 or 23:30. Filter |pred| ≥ {0, 100 bp}. Time exit 24:00; stop max(1×ATR1h, 50 bp) (12 configs).
4. **pdr**: first 1h/4h close beyond the prior UTC day's high or low, stop {0.5,1.0} × daily ATR, trend filter {none, prior close vs SMA20}, target {1.5R,3R}, 48h time exit (16 configs). Sources: Hudson & Urquhart (2021) on technical/breakout rules in crypto; Liu & Tsyvinski (2021, RFS) on crypto time-series momentum.
Skipped: within-crypto lead-lag (latency, banned). Weekend/session direction effects: no directional literature strong enough to justify a config.

## Key findings
- **Large candles CONTINUE on crypto; they don't reverse.** All 20 pooled FADE configs have negative gross R (−0.04 to −0.34R). All 20 CONTINUATION configs have positive gross R (+0.06 to +0.28R). This holds across tf, k, volume filter and market. Fading extreme 15m–1h moves with wide stops is a clear negative result, the same as the earlier tight-stop sweep fades.
- BUT much of the continuation happens in the first minute after the bar closes. shock 60m k3 cont, pooled, by entry delay of 0–5 min: +0.20, +0.00, +0.04, +0.08, +0.16, +0.16R. shock 15m k4: +0.14, +0.04, +0.05, −0.04, +0.02, +0.00R. The volume-filtered cascade (60m, k2.5, vm5) holds up best: +0.13, +0.04, +0.10, +0.12, +0.12, +0.10R. A human placing orders from a signal will be ≥1 min late, so expect roughly +0.05–0.10R, not the 0-delay figure.
- tod (intraday momentum into the daily close): no edge. Net −0.01 to −0.13R, gross ≈ 0. Nothing passes.
- pdr: ETH passes in 9/16 configs and BTC in 3/16, but pooled edge vs random is mostly < 0.1R. Profits come from SHORTS (+0.17R vs longs −0.06R) and from 2026Q1 (+0.39R/trade); other quarters are −0.16 to +0.17. That looks like the 2025Q4–2026Q1 bear regime, not a stable breakout edge. It is robust to entry delay.

## Pooled results, all 68 configs (net avgR per trade; pass = RC.passes on pooled + ≥70% positive neighbours)
| id | idea | params | tR | n | IS | OOS | gross | 2x | rand | edge | BTC | ETH | SOL | pass(pooled) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 0 | shock | tf: 15, k: 2.0, mode: fade | 1 | 2537 | -0.163 | -0.154 | -0.069 | -0.217 | -0.110 | -0.050 | -0.175 | -0.150 | -0.151 |  |
| 1 | shock | tf: 15, k: 2.0, mode: fade | 2 | 2491 | -0.189 | -0.187 | -0.092 | -0.250 | -0.122 | -0.066 | -0.180 | -0.167 | -0.227 |  |
| 2 | shock | tf: 15, k: 2.0, mode: cont | 1 | 2536 | -0.019 | -0.027 | +0.066 | -0.080 | -0.072 | +0.050 | -0.012 | -0.028 | -0.027 |  |
| 3 | shock | tf: 15, k: 2.0, mode: cont | 2 | 2451 | -0.001 | -0.011 | +0.093 | -0.068 | -0.064 | +0.060 | -0.007 | -0.014 | +0.011 |  |
| 4 | shock | tf: 15, k: 3.0, mode: fade | 1 | 730 | -0.247 | -0.162 | -0.120 | -0.263 | -0.079 | -0.134 | -0.277 | -0.181 | -0.158 |  |
| 5 | shock | tf: 15, k: 3.0, mode: fade | 2 | 730 | -0.348 | -0.160 | -0.180 | -0.334 | -0.104 | -0.169 | -0.282 | -0.213 | -0.353 |  |
| 6 | shock | tf: 15, k: 3.0, mode: cont | 1 | 730 | +0.066 | -0.014 | +0.112 | -0.021 | -0.099 | +0.133 | +0.092 | +0.012 | -0.025 |  |
| 7 | shock | tf: 15, k: 3.0, mode: cont | 2 | 725 | +0.128 | -0.085 | +0.132 | -0.019 | -0.124 | +0.166 | +0.142 | +0.003 | -0.056 |  |
| 8 | shock | tf: 15, k: 4.0, mode: fade | 1 | 286 | -0.373 | -0.253 | -0.225 | -0.372 | -0.118 | -0.206 | -0.382 | -0.310 | -0.250 |  |
| 9 | shock | tf: 15, k: 4.0, mode: fade | 2 | 286 | -0.526 | -0.281 | -0.341 | -0.482 | -0.177 | -0.250 | -0.329 | -0.426 | -0.593 |  |
| 10 | shock | tf: 15, k: 4.0, mode: cont | 1 | 286 | +0.190 | +0.064 | +0.211 | +0.079 | -0.067 | +0.206 | +0.179 | +0.150 | +0.054 | YES |
| 11 | shock | tf: 15, k: 4.0, mode: cont | 2 | 286 | +0.307 | -0.014 | +0.261 | +0.113 | -0.072 | +0.249 | +0.125 | +0.187 | +0.247 |  |
| 12 | shock | tf: 60, k: 2.0, mode: fade | 1 | 798 | -0.165 | -0.100 | -0.065 | -0.191 | -0.107 | -0.035 | -0.109 | -0.149 | -0.174 |  |
| 13 | shock | tf: 60, k: 2.0, mode: fade | 2 | 795 | -0.247 | -0.046 | -0.091 | -0.235 | -0.113 | -0.063 | -0.128 | -0.154 | -0.264 |  |
| 14 | shock | tf: 60, k: 2.0, mode: cont | 1 | 798 | +0.016 | -0.073 | +0.065 | -0.066 | -0.051 | +0.035 | -0.079 | +0.005 | +0.038 |  |
| 15 | shock | tf: 60, k: 2.0, mode: cont | 2 | 793 | +0.060 | +0.015 | +0.129 | -0.011 | -0.018 | +0.062 | +0.023 | -0.008 | +0.136 |  |
| 16 | shock | tf: 60, k: 3.0, mode: fade | 1 | 217 | -0.189 | -0.227 | -0.129 | -0.246 | -0.081 | -0.120 | -0.180 | -0.254 | -0.143 |  |
| 17 | shock | tf: 60, k: 3.0, mode: fade | 2 | 217 | -0.316 | -0.080 | -0.159 | -0.294 | -0.033 | -0.208 | -0.230 | -0.288 | -0.179 |  |
| 18 | shock | tf: 60, k: 3.0, mode: cont | 1 | 217 | +0.035 | +0.049 | +0.129 | -0.005 | -0.080 | +0.120 | -0.038 | +0.130 | +0.010 |  |
| 19 | shock | tf: 60, k: 3.0, mode: cont | 2 | 217 | +0.186 | +0.224 | +0.280 | +0.144 | -0.009 | +0.208 | +0.193 | +0.223 | +0.167 | YES |
| 20 | shock | tf: 60, k: 4.0, mode: fade | 1 | 86 | -0.135 | -0.243 | -0.107 | -0.219 | +0.004 | -0.179 | -0.066 | -0.258 | -0.196 |  |
| 21 | shock | tf: 60, k: 4.0, mode: fade | 2 | 86 | -0.246 | +0.028 | -0.065 | -0.196 | +0.110 | -0.254 | -0.180 | -0.238 | +0.050 |  |
| 22 | shock | tf: 60, k: 4.0, mode: cont | 1 | 86 | -0.002 | +0.043 | +0.107 | -0.029 | -0.164 | +0.179 | -0.161 | +0.137 | +0.066 |  |
| 23 | shock | tf: 60, k: 4.0, mode: cont | 2 | 86 | +0.042 | +0.344 | +0.233 | +0.102 | -0.100 | +0.254 | +0.062 | +0.124 | +0.327 |  |
| 24 | cascade | tf: 15, k: 1.5, vol_mult: 3.0, mode: fade | 1.5 | 3541 | -0.141 | -0.130 | -0.044 | -0.199 | -0.094 | -0.043 | -0.147 | -0.133 | -0.130 |  |
| 25 | cascade | tf: 15, k: 1.5, vol_mult: 3.0, mode: cont | 1.5 | 3511 | -0.045 | -0.026 | +0.056 | -0.098 | -0.081 | +0.043 | -0.044 | -0.050 | -0.016 |  |
| 26 | cascade | tf: 15, k: 1.5, vol_mult: 5.0, mode: fade | 1.5 | 2209 | -0.177 | -0.161 | -0.081 | -0.231 | -0.107 | -0.064 | -0.163 | -0.172 | -0.182 |  |
| 27 | cascade | tf: 15, k: 1.5, vol_mult: 5.0, mode: cont | 1.5 | 2194 | -0.029 | -0.002 | +0.072 | -0.076 | -0.083 | +0.065 | -0.048 | +0.002 | -0.005 |  |
| 28 | cascade | tf: 15, k: 2.5, vol_mult: 3.0, mode: fade | 1.5 | 1110 | -0.257 | -0.176 | -0.136 | -0.280 | -0.115 | -0.110 | -0.215 | -0.212 | -0.259 |  |
| 29 | cascade | tf: 15, k: 2.5, vol_mult: 3.0, mode: cont | 1.5 | 1105 | +0.089 | -0.034 | +0.130 | -0.015 | -0.069 | +0.109 | +0.049 | +0.046 | +0.017 |  |
| 30 | cascade | tf: 15, k: 2.5, vol_mult: 5.0, mode: fade | 1.5 | 879 | -0.258 | -0.204 | -0.150 | -0.290 | -0.065 | -0.171 | -0.238 | -0.225 | -0.253 |  |
| 31 | cascade | tf: 15, k: 2.5, vol_mult: 5.0, mode: cont | 1.5 | 877 | +0.078 | +0.003 | +0.137 | -0.005 | -0.125 | +0.174 | +0.034 | +0.069 | +0.036 |  |
| 32 | cascade | tf: 60, k: 1.5, vol_mult: 3.0, mode: fade | 1.5 | 1044 | -0.178 | -0.153 | -0.092 | -0.220 | -0.104 | -0.064 | -0.136 | -0.189 | -0.187 |  |
| 33 | cascade | tf: 60, k: 1.5, vol_mult: 3.0, mode: cont | 1.5 | 1044 | +0.032 | +0.048 | +0.117 | -0.014 | -0.023 | +0.061 | -0.016 | +0.074 | +0.068 |  |
| 34 | cascade | tf: 60, k: 1.5, vol_mult: 5.0, mode: fade | 1.5 | 515 | -0.282 | -0.096 | -0.142 | -0.255 | -0.041 | -0.171 | -0.163 | -0.245 | -0.240 |  |
| 35 | cascade | tf: 60, k: 1.5, vol_mult: 5.0, mode: cont | 1.5 | 514 | +0.097 | +0.012 | +0.132 | +0.020 | -0.104 | +0.169 | +0.000 | +0.079 | +0.150 |  |
| 36 | cascade | tf: 60, k: 2.5, vol_mult: 3.0, mode: fade | 1.5 | 366 | -0.278 | -0.098 | -0.140 | -0.267 | -0.090 | -0.128 | -0.195 | -0.275 | -0.166 |  |
| 37 | cascade | tf: 60, k: 2.5, vol_mult: 3.0, mode: cont | 1.5 | 367 | +0.025 | -0.006 | +0.090 | -0.036 | -0.116 | +0.130 | -0.006 | +0.099 | -0.081 |  |
| 38 | cascade | tf: 60, k: 2.5, vol_mult: 5.0, mode: fade | 1.5 | 253 | -0.378 | -0.144 | -0.228 | -0.345 | -0.133 | -0.167 | -0.254 | -0.415 | -0.187 |  |
| 39 | cascade | tf: 60, k: 2.5, vol_mult: 5.0, mode: cont | 1.5 | 254 | +0.135 | +0.114 | +0.198 | +0.081 | -0.045 | +0.173 | +0.027 | +0.265 | +0.068 | YES |
| 40 | tod | pred: first30, t_dec: 22:00, min_abs_bp: 0.0 | 50 | 1636 | -0.032 | -0.027 | +0.022 | -0.059 | -0.052 | +0.021 | -0.060 | -0.020 | -0.012 |  |
| 41 | tod | pred: first30, t_dec: 22:00, min_abs_bp: 100.0 | 50 | 85 | -0.096 | -0.047 | -0.050 | -0.100 | -0.069 | -0.014 | -0.171 | -0.091 | -0.058 |  |
| 42 | tod | pred: first30, t_dec: 23:00, min_abs_bp: 0.0 | 50 | 1636 | -0.042 | -0.053 | +0.002 | -0.070 | -0.066 | +0.020 | -0.070 | -0.042 | -0.026 |  |
| 43 | tod | pred: first30, t_dec: 23:00, min_abs_bp: 100.0 | 50 | 85 | +0.010 | -0.004 | +0.038 | -0.009 | -0.050 | +0.057 | +0.040 | -0.034 | +0.022 |  |
| 44 | tod | pred: first30, t_dec: 23:30, min_abs_bp: 0.0 | 50 | 1636 | -0.044 | -0.084 | -0.011 | -0.079 | -0.052 | -0.005 | -0.087 | -0.048 | -0.037 |  |
| 45 | tod | pred: first30, t_dec: 23:30, min_abs_bp: 100.0 | 50 | 85 | +0.004 | -0.068 | +0.016 | -0.030 | -0.031 | +0.016 | -0.089 | -0.076 | +0.037 |  |
| 46 | tod | pred: sofar, t_dec: 22:00, min_abs_bp: 0.0 | 50 | 1638 | -0.062 | -0.068 | -0.012 | -0.092 | -0.052 | -0.012 | -0.056 | -0.087 | -0.049 |  |
| 47 | tod | pred: sofar, t_dec: 22:00, min_abs_bp: 100.0 | 50 | 1061 | -0.056 | -0.057 | -0.011 | -0.079 | -0.057 | +0.001 | -0.053 | -0.072 | -0.044 |  |
| 48 | tod | pred: sofar, t_dec: 23:00, min_abs_bp: 0.0 | 50 | 1638 | -0.052 | -0.108 | -0.023 | -0.094 | -0.058 | -0.013 | -0.054 | -0.100 | -0.058 |  |
| 49 | tod | pred: sofar, t_dec: 23:00, min_abs_bp: 100.0 | 50 | 1068 | -0.059 | -0.125 | -0.040 | -0.101 | -0.048 | -0.033 | -0.057 | -0.114 | -0.069 |  |
| 50 | tod | pred: sofar, t_dec: 23:30, min_abs_bp: 0.0 | 50 | 1637 | -0.063 | -0.016 | -0.001 | -0.069 | -0.051 | +0.004 | -0.045 | -0.069 | -0.028 |  |
| 51 | tod | pred: sofar, t_dec: 23:30, min_abs_bp: 100.0 | 50 | 1082 | -0.059 | -0.061 | -0.020 | -0.079 | -0.045 | -0.015 | -0.054 | -0.081 | -0.047 |  |
| 52 | pdr | tf: 60, stop_atr: 0.5, trend: none | 1.5 | 909 | -0.024 | +0.079 | +0.034 | -0.005 | -0.022 | +0.033 | +0.044 | +0.067 | -0.072 |  |
| 53 | pdr | tf: 60, stop_atr: 0.5, trend: none | 3 | 794 | +0.022 | +0.159 | +0.092 | +0.049 | +0.014 | +0.053 | +0.086 | +0.159 | -0.033 |  |
| 54 | pdr | tf: 60, stop_atr: 0.5, trend: sma20 | 1.5 | 550 | -0.032 | +0.033 | +0.014 | -0.025 | -0.049 | +0.040 | +0.038 | -0.042 | -0.023 |  |
| 55 | pdr | tf: 60, stop_atr: 0.5, trend: sma20 | 3 | 497 | +0.056 | +0.033 | +0.073 | +0.028 | +0.008 | +0.039 | +0.116 | +0.015 | +0.010 |  |
| 56 | pdr | tf: 60, trend: none | 1.5 | 633 | +0.028 | +0.008 | +0.032 | +0.016 | +0.007 | +0.014 | +0.015 | +0.078 | -0.025 |  |
| 57 | pdr | tf: 60, trend: none | 3 | 600 | +0.053 | +0.030 | +0.056 | +0.039 | +0.009 | +0.036 | -0.002 | +0.112 | +0.029 |  |
| 58 | pdr | tf: 60, trend: sma20 | 1.5 | 451 | +0.027 | +0.031 | +0.042 | +0.024 | -0.011 | +0.039 | +0.065 | +0.041 | -0.024 |  |
| 59 | pdr | tf: 60, trend: sma20 | 3 | 419 | +0.052 | +0.089 | +0.077 | +0.059 | +0.006 | +0.060 | +0.079 | +0.085 | +0.033 |  |
| 60 | pdr | tf: 240, stop_atr: 0.5, trend: none | 1.5 | 815 | -0.005 | +0.073 | +0.043 | +0.005 | -0.015 | +0.037 | -0.016 | +0.112 | -0.025 |  |
| 61 | pdr | tf: 240, stop_atr: 0.5, trend: none | 3 | 712 | +0.026 | +0.201 | +0.109 | +0.065 | +0.014 | +0.070 | +0.041 | +0.151 | +0.063 |  |
| 62 | pdr | tf: 240, stop_atr: 0.5, trend: sma20 | 1.5 | 486 | -0.029 | +0.022 | +0.013 | -0.028 | -0.082 | +0.072 | -0.066 | +0.037 | +0.002 |  |
| 63 | pdr | tf: 240, stop_atr: 0.5, trend: sma20 | 3 | 432 | +0.038 | +0.113 | +0.091 | +0.045 | -0.055 | +0.120 | -0.006 | +0.140 | +0.067 | YES |
| 64 | pdr | tf: 240, trend: none | 1.5 | 596 | -0.004 | +0.100 | +0.041 | +0.024 | -0.018 | +0.048 | -0.016 | +0.100 | +0.011 |  |
| 65 | pdr | tf: 240, trend: none | 3 | 560 | +0.051 | +0.064 | +0.067 | +0.049 | -0.012 | +0.068 | -0.036 | +0.149 | +0.060 |  |
| 66 | pdr | tf: 240, trend: sma20 | 1.5 | 405 | -0.003 | +0.107 | +0.051 | +0.031 | -0.039 | +0.077 | +0.042 | +0.087 | -0.014 |  |
| 67 | pdr | tf: 240, trend: sma20 | 3 | 376 | +0.031 | +0.071 | +0.057 | +0.039 | -0.031 | +0.077 | +0.017 | +0.097 | +0.026 |  |
Per-market rows that pass the gate including neighbours (n ≥ 100 each): shock#10 ETH, shock#15 SOL, cascade#31/#37 ETH, pdr#53/#55/#58 BTC, pdr#60/#61/#63–#67 ETH, pdr#63/#65 SOL. Per-market picking across 204 tests is not reliable on its own, so finalists are pooled.

## Finalists (`FINALISTS` in crypto.py), all pooled across BTC, ETH, SOL
1. **cascade** `tf=60, k=2.5, vol_mult=5, mode=cont`, 1.5R, max_bars 960. Rule: a 1h candle with |body| > 2.5×ATR14 and volume > 5× its 7-day median → at the next bar's open, enter in the candle's direction. Stop = entry ∓ (distance from entry to the candle extreme + 0.25 ATR, min 50 bp). Pooled n=254 (~14/mo), IS +0.135, OOS +0.114, 2× costs +0.081, edge vs random +0.173. Neighbours 3/3 positive. Survives entry delay. Weaknesses: long side +0.31R vs short side −0.01R; 2025Q3 and 2026Q1 ≈ 0; BTC alone ≈ 0 (+0.03); ETH carries it (+0.27).
2. **shock** `tf=60, k=3, mode=cont`, 2R, max_bars 960. Pooled n=217: IS +0.186, OOS +0.224, 2× +0.144, edge +0.208. Every quarter is +0.13 to +0.25, both sides are positive, and all 3 markets are positive in both IS and OOS. Fragile to a 1-min entry delay (see above). 60–80% of its events overlap with #1, so treat #1 and #2 as the same bet.
3. **pdr** `tf=240, stop_atr=0.5, trend=sma20`, 3R, 48h. Pooled n=432, IS +0.038, OOS +0.113, 2× +0.045, edge +0.120. Low confidence: regime/short-driven, pooled maxDD 42R.

## Caveats
- 272 scored rows, so some passes are expected by chance. Only the direction of the candle effect (fade < 0 < continuation, 40/40 configs) is strong evidence. The size of the tradable edge after a realistic entry delay is about 0.05–0.1R.
- SOL's real Vest spread (~5 bp) is wider than the modelled 1 bp. `avgR_solspread` re-prices SOL at a 5 bp spread: it costs 0.04–0.05R per trade for the 50–90 bp-stop configs and about 0.01R for pdr.
- Stops placed during cascades may slip more than the modelled 3 bp (2× stress = 6 bp). Vest caps prints at ±50 bp from index on BTC/ETH, which may also distort fills in a cascade.
- Data is Binance, not Vest. Funding is ignored (holds are ≤16h for #1/#2 and ≤48h for #3).
