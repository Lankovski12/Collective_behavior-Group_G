"""Check that the extended model reproduces the baseline of the first report.

    python reproduce.py                                   # new code -> figures/abm.csv
    git show 0108ef8:figures/abm.csv > abm_old_code.csv   # results of the first report
    python survey/verify_baseline.py abm_old_code.csv figures/abm.csv

Compares, for every (beta, p), the n_A + p of the ten runs of the old and the new
implementation: difference of the means, two standard errors, Mann-Whitney test,
and the interval of the p grid in which the transition lies.
"""
import sys

import numpy as np
import pandas as pd
from scipy import stats


def transition(df):
    out = {}
    for b, g in df.groupby("beta"):
        all_b = [p for p, h in g.groupby("p") if (h.nA_plus_p < 0.5).all()]
        all_a = [p for p, h in g.groupby("p") if (h.nA_plus_p == 1).all()]
        if all_b and all_a and b > 1 / 3:
            out[b] = (max(all_b), min(all_a))
    return out


old, new = pd.read_csv(sys.argv[1]), pd.read_csv(sys.argv[2])
rows = []
for (b, p), g in old.groupby(["beta", "p"]):
    x, y = g.nA_plus_p.to_numpy(), new[(new.beta == b) & (new.p == p)].nA_plus_p.to_numpy()
    se = np.sqrt(x.var(ddof=1) / len(x) + y.var(ddof=1) / len(y))
    pmw = stats.mannwhitneyu(x, y).pvalue if np.ptp(np.r_[x, y]) > 0 else 1.0
    rows.append((b, p, x.mean(), y.mean(), y.mean() - x.mean(), se, pmw))
r = pd.DataFrame(rows, columns=["beta", "p", "old", "new", "diff", "se", "p_mw"])
print("max |difference of means| per beta:")
print(r.groupby("beta")["diff"].apply(lambda d: d.abs().max()).round(4).to_string())
print(f"points with |diff| > 2 se: {((r['diff'].abs() > 2 * r.se) & (r.se > 0)).sum()} of {len(r)}")
print(f"points with Mann-Whitney p < 0.05: {(r.p_mw < 0.05).sum()} of {len(r)}")
print("transition (largest p all B, smallest p all A):")
print("  old:", transition(old))
print("  new:", transition(new))
