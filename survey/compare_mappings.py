"""Compare the linear and the ridit mapping of the ESS answers in simulations.

    python survey/compare_mappings.py results/survey/traits_SI.csv           # full run
    python survey/compare_mappings.py results/survey/traits_SI.csv --quick   # short test

For every committed fraction p, runs the naming game (groups of three) with
  baseline  identical agents, beta = 0.5, unanimity, no silence, no belief
  linear    ESS respondents as agents, linear mapping
  ridit     ESS respondents as agents, ridit mapping (position among all respondents)
and records, at absorption or at time T (in units of N interactions), the share of
agents that hold only A (committed included) and the share that hold both names.

Outputs (in --out, default results/survey/compare/):
  runs.csv          one row per run
  compare.png/pdf   (a) n_A + p and (b) n_AB at the end, against p, mean +- sd over runs
"""
from __future__ import annotations

import argparse
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from empirical_model import EmpiricalNamingGameModel  # noqa: E402
from speaking_out import NamingGameModel  # noqa: E402

SCENARIOS = ["baseline", "linear", "ridit"]
COLORS = {"baseline": "#7f7f7f", "linear": "#2a78d6", "ridit": "#eb6834"}


def run(job):
    scenario, p, seed, csv, n, t_max = job
    kw = dict(n=n, k=3, p=p, seed=seed, interactions_per_step=n)
    if scenario == "baseline":
        m = NamingGameModel(beta=0.5, **kw)
    else:
        m = EmpiricalNamingGameModel(csv, mapping=scenario, **kw)
    m.run_until_absorbed(max_interactions=t_max * n)
    return {"scenario": scenario, "p": p, "seed": seed,
            "n_A": m.fraction(1), "n_B": m.fraction(2), "n_AB": m.fraction(3),
            "t_end": m.interactions / n, "absorbed": m.absorbed}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("traits_csv", type=Path)
    ap.add_argument("--quick", action="store_true", help="few runs, short time")
    ap.add_argument("--n", type=int, default=1000)
    ap.add_argument("--t-max", type=int, default=500, help="time limit in units of N interactions")
    ap.add_argument("--runs", type=int, default=5)
    ap.add_argument("--out", type=Path, default=Path("results/survey/compare"))
    args = ap.parse_args()
    if args.quick:
        args.n, args.t_max, args.runs = 500, 100, 2
        ps = np.round(np.arange(0, 0.301, 0.05), 3)
    else:
        ps = np.round(np.arange(0, 0.301, 0.025), 3)
    args.out.mkdir(parents=True, exist_ok=True)

    jobs = [(s, float(p), r, str(args.traits_csv), args.n, args.t_max)
            for s in SCENARIOS for p in ps for r in range(args.runs)]
    with Pool() as pool:
        rows = pool.map(run, jobs, chunksize=1)
    df = pd.DataFrame(rows)
    df.to_csv(args.out / "runs.csv", index=False)

    g = df.groupby(["scenario", "p"]).agg(nA=("n_A", "mean"), nA_sd=("n_A", "std"),
                                          nAB=("n_AB", "mean"), nAB_sd=("n_AB", "std"),
                                          A_wins=("n_A", lambda x: (x == 1).mean()))
    print(g.round(3).to_string())
    plot(g.reset_index(), args)
    print(f"written to {args.out}/")


def plot(g, args):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.8), constrained_layout=True, sharex=True)
    for s in SCENARIOS:
        d = g[g["scenario"] == s]
        for ax, col in zip(axes, ("nA", "nAB")):
            ax.errorbar(d["p"], d[col], yerr=d[col + "_sd"].fillna(0), marker="o", ms=4,
                        capsize=2, color=COLORS[s], label=s)
    axes[0].set_ylabel("$n_A + p$ at the end")
    axes[1].set_ylabel("$n_{AB}$ at the end")
    for ax, lab in zip(axes, "ab"):
        ax.set_xlabel("committed fraction $p$")
        ax.set_ylim(-0.03, 1.03)
        ax.set_title(f"({lab})", loc="left")
    axes[0].legend(frameon=False)
    fig.suptitle(f"{args.traits_csv.name}: N={args.n}, T={args.t_max}, {args.runs} runs per point",
                 fontsize=9)
    fig.savefig(args.out / "compare.png", dpi=200)
    fig.savefig(args.out / "compare.pdf")


if __name__ == "__main__":
    main()
