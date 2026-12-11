"""Pilot result of the report: spread of conformity c_i around the same mean beta.

    python survey/pilot_conformity.py      # about 10 minutes on 4 cores

k=3, N=1000, group coin, all other traits at baseline values, ten runs per point,
beta in {0.4, 0.7}, sd of conformity in {0, 0.1, 0.2}, p from 0 to 0.15.
A run tips if o = n_A + p > 1/2 (final value, or mean over the last 100 time
units without consensus). Writes pilot_conformity.csv and prints, for every
(beta, sd), the transition interval and the share of tipped runs in between.
"""
import numpy as np, pandas as pd
from multiprocessing import Pool
from speaking_out import NamingGameModel
N, R = 1000, 10
PS = np.round(np.arange(0.0, 0.151, 0.01), 2)
def run(job):
    beta, sd, p, seed = job
    m = NamingGameModel(n=N, k=3, beta=beta, c_sd=sd, p=p, seed=seed, interactions_per_step=N)
    m.run_until_absorbed(max_interactions=1000 * N)
    n_a = m.datacollector.get_model_vars_dataframe()["n_A"]
    o = n_a.iloc[-1] if m.absorbed else n_a.iloc[-100:].mean()
    return beta, sd, p, seed, o
if __name__ == "__main__":
    jobs = [(b, sd, float(p), s) for b in (0.4, 0.7) for sd in (0.0, 0.1, 0.2) for p in PS for s in range(R)]
    with Pool() as pool:
        df = pd.DataFrame(pool.map(run, jobs, chunksize=2), columns=["beta", "sd", "p", "seed", "o"])
    df.to_csv("pilot_conformity.csv", index=False)
    for (b, sd), g in df.groupby(["beta", "sd"]):
        t = g.groupby("p")["o"].apply(lambda x: (x > .5).mean())
        none = t[t == 0].index.max(); allt = t[t == 1].index.min()
        cons = g.groupby("p")["o"].apply(lambda x: (x == 1).mean())
        print(f"beta={b} sd={sd}: no run tips up to p={none}, all tip from p={allt}; tip share by p: "
              + " ".join(f"{p:.2f}:{v:.1f}" for p, v in t.items() if 0 < v < 1)
              + f"; runs with consensus on A at p>={allt}: {cons[cons.index >= allt].mean():.0%}")
