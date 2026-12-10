"""Naming game whose agents are real ESS respondents (traits keep their correlations).

    from survey.empirical_model import EmpiricalNamingGameModel
    csv = "results/survey/traits_SI.csv"
    m = EmpiricalNamingGameModel(csv, n=1000, p=0.05, seed=1)                    # linear
    m = EmpiricalNamingGameModel(csv, mapping="ridit", n=1000, p=0.05, seed=1)   # ridit
    m = EmpiricalNamingGameModel(csv, mapping="ridit",                           # ridit +
            targets={"conformity": ("beta", 0.5, 0.15),                         # chosen
                     "tolerance": ("threshold", 0.2, 0.0, 0.5)}, n=1000)        # marginals

Instead of drawing every trait independently from a Beta distribution, every agent
gets the traits of one respondent, drawn with replacement with probability
proportional to the survey weight. Everything else (committed agents, the
interaction rule, all parameters) is unchanged; committed agents still get belief 1.

mapping
  "linear"  trait values from the linear formulas of prepare_traits.py
  "ridit"   the respondent's position among all respondents (a value in [0, 1])

targets (ridit only): turn the position u of a respondent into a model value with a
distribution we choose, keeping the order of the respondents (a copula):
  ("beta", mean, sd)            quantile of a Beta distribution with this mean and sd
  ("threshold", q, low, high)   the top share q of the population gets `high`,
                                everybody else `low` (e.g. tolerance 0.5 vs 0)
  ("range", low, high)          low + (high - low) * u
For targets, ties (respondents with the same answer) are broken at random inside
their band, so that u is uniform and the chosen distribution is matched exactly.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats

from speaking_out import NamingGameModel

ORDER = ["boldness", "conformity", "tolerance", "belief strength"]   # order of _draw calls


def beta_ppf(u, mean, sd):
    """Quantiles of the Beta distribution with this mean and sd (sd shrunk if too large)."""
    if sd <= 0:
        return np.full_like(u, mean)
    var = min(sd ** 2, 0.99 * mean * (1 - mean))
    kappa = mean * (1 - mean) / var - 1
    return stats.beta.ppf(u, mean * kappa, (1 - mean) * kappa)


def apply_target(u, spec):
    kind, *a = spec
    if kind == "beta":
        return beta_ppf(u, *a)
    if kind == "threshold":
        q, low, high = a
        return np.where(u >= 1 - q, high, low)
    if kind == "range":
        low, high = a
        return low + (high - low) * u
    raise ValueError(f"unknown target {kind!r}")


class EmpiricalNamingGameModel(NamingGameModel):
    def __init__(self, traits_csv, mapping="linear", targets=None, scale=None, **kwargs):
        """traits_csv : output of prepare_traits.py
        mapping : "linear" or "ridit"
        targets : {trait: spec} for mapping="ridit", see the module docstring
        scale : optional {trait: factor} to rescale a trait, e.g. {"tolerance": 0.5}
                for a sensitivity analysis (values are clipped to [0, 1]).
        Other keyword arguments go to NamingGameModel (the trait means/sds are ignored).
        """
        assert mapping in ("linear", "ridit")
        targets = targets or {}
        if targets and mapping != "ridit":
            raise ValueError("targets need mapping='ridit'")
        t = pd.read_csv(traits_csv)
        self._w = t["weight"].to_numpy(float) / t["weight"].sum()
        if mapping == "linear":
            self._table = t[ORDER].to_numpy(float)
        else:
            self._table = t[[f"{c}_ridit" for c in ORDER]].to_numpy(float)
            self._lo = t[[f"{c}_lo" for c in ORDER]].to_numpy(float)
            self._hi = t[[f"{c}_hi" for c in ORDER]].to_numpy(float)
        self._targets = targets
        self._scale = np.array([(scale or {}).get(c, 1.0) for c in ORDER])
        self._calls = 0
        super().__init__(**kwargs)

    def _draw(self, mean, sd):
        if self._calls == 0:   # first call: pick one respondent per agent
            rows = self.rng.choice(len(self._table), self.n, replace=True, p=self._w)
            sample = self._table[rows].copy()
            for j, c in enumerate(ORDER):
                if c in self._targets:
                    lo, hi = self._lo[rows, j], self._hi[rows, j]
                    u = lo + self.rng.random(self.n) * (hi - lo)     # random tie-breaking
                    sample[:, j] = apply_target(u, self._targets[c])
            self._sample = np.clip(sample * self._scale, 0.0, 1.0)
        col = self._sample[:, self._calls]
        self._calls += 1
        return col.copy()
