"""Estimate the agents' trait distributions from the European Social Survey (ESS).

    python survey/prepare_traits.py ESS11.csv                 # Slovenia + all countries
    python survey/prepare_traits.py ESS11.csv --country SI DE # other countries

Input: an ESS integrated data file (CSV, or .sav/.dta if pyreadstat is installed),
downloaded from the ESS Data Portal (free registration). The raw data may not be
redistributed, so keep it out of git (results/ is already in .gitignore).

Each trait is a number in [0, 1] built from ESS items (see TRAIT_ITEMS below;
in Round 11 some items carry an "a" suffix, e.g. ipfrulea, pbldmna):

  conformity  c = (6 - mean(ipfrule, ipbhprp)) / 5         Schwartz value "conformity"
  tolerance   t = (6 - ipudrst) / 5                         "listens to people who are
                                                             different, wants to understand"
  belief      s = |lrscale - 5| / 5                         left-right extremity
  boldness    b = (interest + voice) / 2                    interest = (4 - polintr) / 3,
                                                             voice = share of "voice" acts
                                                             done in the last 12 months

Two mappings of the answers to [0, 1] are computed for every trait:

  linear  the formulas above (equal distances between answer categories)
  ridit   the respondent's position among ALL respondents in the file (Bross 1958):
          share of the (weighted) reference population with a lower value plus half
          the share with the same value. Only the order of the answers is used, as
          suits an ordinal scale (Stevens 1946). The reference population is the
          pooled sample of all countries, so countries keep their differences; the
          ridit of the pooled sample has mean 0.5 by construction.
          <trait>_lo / <trait>_hi are the bounds of the respondent's tie band
          (share below / share below or equal); the ridit is their midpoint.

Outputs (in --out, default results/survey/):
  traits_<scope>.csv   one row per respondent: weight, the four traits (linear),
                       and <trait>_ridit, <trait>_lo, <trait>_hi (derived data)
  params_<scope>.json  weighted mean / sd of every trait, as NamingGameModel keyword
                       args, for both mappings
  summary.md           means, sds, correlations and data loss for every scope
  traits_hist.png/pdf  weighted histograms, linear (top) and ridit (bottom)
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

# ---- ESS items ---------------------------------------------------------------
HVS = ["ipfrule", "ipbhprp", "ipudrst"]          # Human Values Scale, 1 (very much like me) .. 6
VOICE = ["contplt", "badge", "sgnptit", "pbldmn", "pstplonl"]   # 1 = yes, 2 = no
OTHER = ["lrscale", "polintr"]                   # 0..10 ; 1 (very interested) .. 4
WEIGHTS = ["anweight", "pspwght", "pweight", "dweight"]
# ESS Round 11 renamed some items with an "a" suffix (ipfrulea, pbldmna, ...);
# the questions and answer scales are the same. Both spellings are accepted.
ALIASES = {c + "a": c for c in [*HVS, *VOICE]}

TRAIT_ITEMS = {
    "boldness": ["polintr"] + VOICE,
    "conformity": ["ipfrule", "ipbhprp"],
    "tolerance": ["ipudrst"],
    "belief strength": ["lrscale"],
}
# names of the NamingGameModel keyword arguments for (mean, sd) of every trait
MODEL_KW = {
    "boldness": ("b_mean", "b_sd"),
    "conformity": ("beta", "c_sd"),
    "tolerance": ("tau_mean", "tau_sd"),
    "belief strength": ("s_mean", "s_sd"),
}


def load(path: Path) -> pd.DataFrame:
    want = {"cntry", *HVS, *VOICE, *OTHER, *WEIGHTS, *ALIASES}
    if path.suffix == ".csv":
        df = pd.read_csv(path, usecols=lambda c: c.lower() in want, low_memory=False)
    elif path.suffix == ".sav":
        df = pd.read_spss(path, convert_categoricals=False)
    elif path.suffix == ".dta":
        df = pd.read_stata(path, convert_categoricals=False)
    else:
        raise SystemExit(f"unknown file type: {path.suffix}")
    df.columns = [c.lower() for c in df.columns]
    df = df[[c for c in df.columns if c in want]]
    df = df.rename(columns={a: c for a, c in ALIASES.items() if a in df and c not in df})
    missing = [c for c in ["cntry", *HVS, *OTHER] if c not in df]
    if missing:
        raise SystemExit(f"columns not in the file: {missing}. Check the ESS codebook "
                         "of this round and edit the item lists at the top of the script.")
    return df


def valid(x: pd.Series, lo: float, hi: float) -> pd.Series:
    """Numeric value if inside [lo, hi], else NaN (ESS codes 7/8/9, 77/88/99 = missing)."""
    x = pd.to_numeric(x, errors="coerce")
    return x.where((x >= lo) & (x <= hi))


def weights(df: pd.DataFrame) -> pd.Series:
    if "anweight" in df:                                     # rounds 9+
        w = pd.to_numeric(df["anweight"], errors="coerce")
    elif {"pspwght", "pweight"} <= set(df):                  # older rounds
        w = pd.to_numeric(df["pspwght"], errors="coerce") * pd.to_numeric(df["pweight"], errors="coerce")
    elif "dweight" in df:
        w = pd.to_numeric(df["dweight"], errors="coerce")
    else:
        print("warning: no ESS weight found, using equal weights")
        w = pd.Series(1.0, index=df.index)
    return w.fillna(0.0)


def traits(df: pd.DataFrame) -> pd.DataFrame:
    hvs = {c: valid(df[c], 1, 6) for c in HVS}
    out = pd.DataFrame(index=df.index)
    out["cntry"] = df["cntry"].astype(str).str.upper()
    out["weight"] = weights(df)

    interest = (4 - valid(df["polintr"], 1, 4)) / 3
    voice_items = [c for c in VOICE if c in df]
    if not voice_items:
        print("warning: no voice items found, boldness = political interest only")
        out["boldness"] = interest
    else:
        acts = pd.concat([(valid(df[c], 1, 2) == 1).where(valid(df[c], 1, 2).notna())
                          for c in voice_items], axis=1).astype(float)
        voice = acts.mean(axis=1)                    # share of answered items done
        out["boldness"] = (interest + voice) / 2
    out["conformity"] = (6 - pd.concat([hvs["ipfrule"], hvs["ipbhprp"]], axis=1).mean(axis=1)) / 5
    out["tolerance"] = (6 - hvs["ipudrst"]) / 5
    out["belief strength"] = (valid(df["lrscale"], 0, 10) - 5).abs() / 5
    return out


def wstats(x: np.ndarray, w: np.ndarray) -> tuple[float, float]:
    m = np.average(x, weights=w)
    return float(m), float(np.sqrt(np.average((x - m) ** 2, weights=w)))


def wcorr(t: pd.DataFrame, w: np.ndarray) -> pd.DataFrame:
    x = t.to_numpy()
    xc = x - np.average(x, axis=0, weights=w)
    cov = (xc * w[:, None]).T @ xc / w.sum()
    d = np.sqrt(np.diag(cov))
    return pd.DataFrame(cov / np.outer(d, d), index=t.columns, columns=t.columns)


def md_table(df: pd.DataFrame) -> str:
    rows = ["| | " + " | ".join(df.columns) + " |", "|---" * (len(df.columns) + 1) + "|"]
    rows += [f"| {i} | " + " | ".join(f"{v:.2f}" for v in r) + " |" for i, r in df.iterrows()]
    return "\n".join(rows)


def ridit(x: np.ndarray, w: np.ndarray, ref_x: np.ndarray, ref_w: np.ndarray):
    """Weighted ridit of x against a reference sample: (lo, hi, mid) per value.

    lo = weighted share of the reference strictly below x, hi = share <= x."""
    ref_x, x = np.round(ref_x, 9), np.round(x, 9)
    vals = np.unique(ref_x)
    mass = np.array([ref_w[ref_x == v].sum() for v in vals]) / ref_w.sum()
    cum = np.concatenate([[0.0], np.cumsum(mass)])
    idx = np.searchsorted(vals, x)          # every x is a value of the reference
    lo, hi = cum[idx], cum[idx + 1]
    return lo, hi, (lo + hi) / 2


def add_ridits(full: pd.DataFrame) -> pd.DataFrame:
    """Ridit of every trait, with the pooled complete cases as reference."""
    w = full["weight"].to_numpy()
    for c in MODEL_KW:
        x = full[c].to_numpy()
        full[f"{c}_lo"], full[f"{c}_hi"], full[f"{c}_ridit"] = ridit(x, w, x, w)
    return full


def summarise(name: str, sub: pd.DataFrame, full: pd.DataFrame, out: Path) -> tuple[dict, str]:
    cols = list(MODEL_KW)
    lost = {c: float(sub[c].isna().mean()) for c in cols}
    w = full["weight"].to_numpy()
    keep = ["weight", *cols] + [f"{c}_{k}" for c in cols for k in ("ridit", "lo", "hi")]
    full[keep].to_csv(out / f"traits_{name}.csv", index=False)

    stats, kwargs = {}, {"linear": {}, "ridit": {}}
    for mapping, suffix in (("linear", ""), ("ridit", "_ridit")):
        for c in cols:
            m, s = wstats(full[c + suffix].to_numpy(), w)
            stats[(mapping, c)] = (m, s)
            km, ks = MODEL_KW[c]
            kwargs[mapping][km], kwargs[mapping][ks] = round(m, 3), round(s, 3)
    union = {m: float(np.average(full["tolerance" + sfx].to_numpy() >= 0.5, weights=w))
             for m, sfx in (("linear", ""), ("ridit", "_ridit"))}
    (out / f"params_{name}.json").write_text(json.dumps(
        {"scope": name, "n_respondents": int(len(sub)), "n_complete": int(len(full)),
         "model_kwargs": kwargs["linear"], "model_kwargs_ridit": kwargs["ridit"],
         "share_tolerance_ge_0.5": round(union["linear"], 3),
         "share_tolerance_ge_0.5_ridit": round(union["ridit"], 3)}, indent=2))

    lines = [f"## {name}  (respondents: {len(sub)}, complete cases: {len(full)})", "",
             "| trait | items | linear mean | linear sd | ridit mean | ridit sd | missing |",
             "|---|---|---|---|---|---|---|"]
    for c in cols:
        (lm, ls), (rm, rs) = stats[("linear", c)], stats[("ridit", c)]
        lines.append(f"| {c} | {', '.join(TRAIT_ITEMS[c])} | {lm:.3f} | {ls:.3f} | "
                     f"{rm:.3f} | {rs:.3f} | {lost[c]:.1%} |")
    n_cat = {c: full[c].round(9).nunique() for c in cols}
    share = lambda mask: float(np.average(mask, weights=w))
    ext = [
        ("never speak (boldness = 0)", "boldness", 0.0),
        ("never adopt an agreement (conformity = 0)", "conformity", 0.0),
        ("never change at all (belief = 1), i.e. committed to B", "belief strength", 1.0),
    ]
    diag = ["", "Extreme agents (they change the dynamics qualitatively):", "",
            "| agents that ... | linear | ridit (min / max of the trait) |", "|---|---|---|"]
    for label, c, v in ext:
        r = full[c + "_ridit"]
        diag.append(f"| {label} | {share(full[c].round(9) == v):.1%} | "
                    f"{r.min():.3f} / {r.max():.3f} |")
    lines += ["", "Distinct values (answer categories) per trait: "
              + ", ".join(f"{c} {n}" for c, n in n_cat.items()),
              "", "Share of agents with tolerance >= 0.5 (union-like for k=3): "
              f"linear {union['linear']:.1%}, ridit {union['ridit']:.1%}", *diag,
              "", "Weighted correlations, linear (the ridit keeps the order, so rank "
              "correlations are the same for both):", "", md_table(wcorr(full[cols], w)),
              "", "Weighted correlations, ridit:", "",
              md_table(wcorr(full[[c + '_ridit' for c in cols]].set_axis(cols, axis=1), w)), ""]
    return {"full": full, "stats": stats}, "\n".join(lines)


def plot(results: dict, out: Path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, axes = plt.subplots(2, 4, figsize=(13, 5.5), constrained_layout=True, sharex=True)
    bins = np.linspace(0, 1, 21)
    for name, r in results.items():
        f = r["full"]
        for row, sfx in enumerate(("", "_ridit")):
            for ax, c in zip(axes[row], MODEL_KW):
                ax.hist(f[c + sfx], bins=bins, weights=f["weight"] / f["weight"].sum(),
                        histtype="step", lw=1.5, label=name)
                ax.set_title(f"{c} ({'linear' if row == 0 else 'ridit'})")
    for ax in axes[1]:
        ax.set_xlabel("trait value")
    for ax in axes[:, 0]:
        ax.set_ylabel("weighted share")
    axes[0, -1].legend(frameon=False)
    fig.savefig(out / "traits_hist.png", dpi=200)
    fig.savefig(out / "traits_hist.pdf")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("data", type=Path)
    ap.add_argument("--country", nargs="*", default=["SI"], help="ESS country codes (default SI)")
    ap.add_argument("--out", type=Path, default=Path("results/survey"))
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)

    t = traits(load(args.data))
    cols = list(MODEL_KW)
    complete = t.dropna(subset=cols)
    complete = add_ridits(complete[complete["weight"] > 0].copy())   # reference: all countries

    scopes = [c.upper() for c in args.country] + ["all"]
    results, text = {}, ["# Trait distributions from the ESS", ""]
    for name in scopes:
        sub = t if name == "all" else t[t["cntry"] == name]
        full = complete if name == "all" else complete[complete["cntry"] == name]
        if full.empty:
            print(f"no respondents for {name}, skipped")
            continue
        results[name], md = summarise(name, sub, full, args.out)
        text.append(md)
    (args.out / "summary.md").write_text("\n".join(text))
    plot(results, args.out)
    print("\n".join(text))
    print(f"written to {args.out}/")


if __name__ == "__main__":
    main()
