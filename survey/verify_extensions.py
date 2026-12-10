"""Checks of the extensions against known results (Sec. Verification).

    python survey/verify_extensions.py      # about 5 minutes on 4 cores

  k2_beta1          pairwise game, beta = 1: transition near p = 0.10 (Xie et al. 2011)
  k3_beta0.7        baseline, groups of three: transition between p = 0.08 and 0.09
  k3_beta0.7_b0.5   everybody has boldness 0.5: only time is rescaled, same transition
  k3_beta0.7_s0.5   everybody has belief 0.5: same transition in the mean field
Writes extra_checks.csv and prints, per case and p, the mean n_A + p and whether
all runs reached A or all stayed below 1/2.
"""
import sys, numpy as np, pandas as pd
from multiprocessing import Pool
from speaking_out import NamingGameModel
N, R = 1000, 10
def run(job):
    name, kw, p, seed, tmax = job
    m = NamingGameModel(n=N, p=p, seed=seed, interactions_per_step=N, **kw)
    m.run_until_absorbed(max_interactions=int(tmax * N))
    return name, p, seed, m.fraction(1), m.absorbed
jobs = []
for p in [0.08, 0.09, 0.10, 0.11, 0.12]:
    jobs += [("k2_beta1", dict(k=2, beta=1.0), p, s, 2000) for s in range(R)]
for p in [0.07, 0.08, 0.09, 0.10]:
    jobs += [("k3_beta0.7", dict(k=3, beta=0.7), p, s, 1000) for s in range(R)]
    jobs += [("k3_beta0.7_b0.5", dict(k=3, beta=0.7, b_mean=0.5), p, s, 2000) for s in range(R)]
    jobs += [("k3_beta0.7_s0.5", dict(k=3, beta=0.7, s_mean=0.5), p, s, 2000) for s in range(R)]
if __name__ == "__main__":
  with Pool() as pool:
    df = pd.DataFrame(pool.map(run, jobs, chunksize=1), columns=["case", "p", "seed", "nA", "absorbed"])
  df.to_csv("extra_checks.csv", index=False)
  g = df.groupby(["case", "p"]).agg(mean_nA=("nA", "mean"), sd=("nA", "std"),
                                    all_A=("nA", lambda x: (x == 1).all()), all_lt_half=("nA", lambda x: (x < .5).all()))
  print(g.round(3).to_string())
