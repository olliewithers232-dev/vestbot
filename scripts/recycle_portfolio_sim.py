import numpy as np, pandas as pd
D = pd.read_csv("/home/user/vestbot/data/portfolio_daily.csv", index_col=0, parse_dates=True)
core = ["cascade", "wick", "noiseE", "noiseN", "tom"]
dev = D[D.index < "2026-07-01"]
w = 1 / dev[core].std(); w /= w.sum()
P = (D[core] * w).sum(axis=1).to_numpy()
Ph = (D[D.index >= "2026-07-01"][core] * w).sum(axis=1).to_numpy()
rng = np.random.default_rng(1)
ACCT, FEE, SPLIT, FLOOR = 5000.0, 200.0, 0.95, 150.0
def month(series, k, claim_at, days=30, sims=4000, block=5):
    out = []
    n = len(series)
    for _ in range(sims):
        # block bootstrap of days
        path = np.concatenate([series[s:s + block] for s in rng.integers(0, n - block, days // block + 1)])[:days]
        bal, net, buys, claims = 0.0, -FEE, 1, 0   # P&L above start; first account bought
        for r in path:
            bal += k * r * ACCT
            if bal <= -FLOOR:               # static 4% floor breached -> buy a new account
                net -= FEE; buys += 1; bal = 0.0
            elif bal >= claim_at:           # claim the profit, buffer resets
                net += SPLIT * bal; claims += 1; bal = 0.0
        net += max(bal, 0) * 0  # open profit not counted until claimed
        out.append((net, buys, claims))
    a = np.array(out)
    return a[:, 0].mean(), np.median(a[:, 0]), (a[:, 0] < 0).mean(), a[:, 1].mean(), a[:, 2].mean()
print("30-day net per account slot (claims*95% - account purchases incl. the first $200), block-bootstrapped days")
print("NOTE: daily granularity; intraday drawdowns make real breaches somewhat MORE frequent.\n")
for label, ser in (("dev-period days", P), ("holdout days", Ph)):
    print(f"== resampling {label} (core portfolio Sharpe dev 2.0 / hold 1.2)")
    for k in (1, 2, 4, 6, 8, 12):
        for claim in (100, 200):
            m, med, ploss, b, c = month(ser, k, claim)
            print(f"  scale x{k:<3d} (~{k*0.82/0.82:.0f}x the safe size) claim at +${claim}: mean ${m:+7.0f}/mo  median ${med:+6.0f}  P(month<0) {ploss:.0%}  accounts bought {b:.1f}  claims {c:.1f}")
