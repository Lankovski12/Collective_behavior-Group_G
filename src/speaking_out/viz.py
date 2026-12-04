"""Custom Solara/Mesa visualisation components."""
from __future__ import annotations

import numpy as np
import solara
from matplotlib.figure import Figure
from mesa.visualization.utils import update_counter

from .model import TRAITS

COLORS = {1: "#d62728", 2: "#1f77b4", 3: "#9467bd"}   # A, B, AB
LABELS = {1: "A", 2: "B", 3: "A+B (knows both)"}
NAME_LABEL = {1: "A", 2: "B"}


def _size(model):
    return float(np.clip(30000 / model.n, 4, 60))


# ---------------------------------------------------------------------------
# Agents on the disc, coloured by state
# ---------------------------------------------------------------------------
def draw_agents(model, ax, show_last_group=True):
    agents = model._agents_list
    xy = model.layout
    vocab = np.array([a.vocab for a in agents])
    committed = model.committed_mask
    size = _size(model)

    for v in (1, 2, 3):
        m = (vocab == v) & ~committed
        ax.scatter(xy[m, 0], xy[m, 1], s=size, c=COLORS[v], linewidths=0,
                   label=f"{LABELS[v]}  ({m.sum()})")
    if committed.any():
        ax.scatter(xy[committed, 0], xy[committed, 1], s=size * 2.2,
                   c=COLORS[1], edgecolors="black", linewidths=1.0, marker="D",
                   label=f"committed A  ({committed.sum()})")
    if show_last_group and model.last_group is not None:
        spk, hrs = model.last_group
        for h in hrs:
            ax.plot(*zip(xy[spk], xy[h]), color="black", lw=0.8, alpha=0.7, zorder=0)
        ax.scatter(*xy[spk], s=size * 5, facecolors="none", edgecolors="black",
                   linewidths=1.5)
    ax.set_aspect("equal")
    ax.axis("off")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, 0.0), ncol=2,
              frameon=False, fontsize=8, markerscale=1.5)
    ax.set_title(f"Agents  (interaction {model.interactions:,})", fontsize=10)


@solara.component
def AgentPlot(model, show_last_group=True):
    update_counter.get()
    fig = Figure(figsize=(5, 5.6))
    draw_agents(model, fig.subplots(), show_last_group)
    solara.FigureMatplotlib(fig, format="png", bbox_inches="tight")


def make_agent_plot_component(show_last_group=True, page=0):
    return (lambda model: AgentPlot(model, show_last_group), page)


# ---------------------------------------------------------------------------
# Columns view: where did agents move between opinion states?
# ---------------------------------------------------------------------------
COLUMN_ORDER = (2, 3, 1)  # B | A+B | A  (old norm -> undecided -> new norm)
COLUMN_X = {v: i * 2.6 for i, v in enumerate(COLUMN_ORDER)}


def draw_columns(model, ax, window=3):
    hist = model.history
    now = hist[-1]
    past = hist[max(0, len(hist) - 1 - window)]
    xy = model.layout
    committed = model.committed_mask
    size = _size(model)
    off = np.array([COLUMN_X[v] for v in now])
    off_past = np.array([COLUMN_X[v] for v in past])

    moved = np.flatnonzero(now != past)
    for i in moved:
        ax.plot([xy[i, 0] + off_past[i], xy[i, 0] + off[i]], [xy[i, 1], xy[i, 1]],
                color=COLORS[int(now[i])], lw=0.6, alpha=0.45, zorder=0)
    for v in COLUMN_ORDER:
        m = (now == v) & ~committed
        ax.scatter(xy[m, 0] + COLUMN_X[v], xy[m, 1], s=size, c=COLORS[v], linewidths=0)
        ax.text(COLUMN_X[v], -1.15, f"{LABELS[v]}\n{(now == v).sum()} agents",
                ha="center", va="top", fontsize=9)
    if committed.any():
        ax.scatter(xy[committed, 0] + COLUMN_X[1], xy[committed, 1], s=size * 2.2,
                   c=COLORS[1], edgecolors="black", linewidths=1.0, marker="D")
    ax.set_aspect("equal")
    ax.axis("off")
    ax.set_title(f"Opinion states — {len(moved)} agents changed state in the last "
                 f"{min(window, len(hist) - 1)} step(s)", fontsize=10)


@solara.component
def ColumnPlot(model):
    update_counter.get()
    window = solara.use_reactive(3)
    fig = Figure(figsize=(8, 3.6))
    draw_columns(model, fig.subplots(), window.value)
    with solara.Column():
        solara.FigureMatplotlib(fig, format="png", bbox_inches="tight")
        solara.SliderInt("Show moves over the last X steps", value=window, min=1, max=50)


def make_column_plot_component(page=0):
    return (lambda model: ColumnPlot(model), page)


# ---------------------------------------------------------------------------
# Conversations: who talked to whom, what was said, what happened  (animation)
# ---------------------------------------------------------------------------
def draw_conversations(model, ax, last_n=8):
    """The last ``last_n`` group interactions, older ones fading out.

    ring      = speaker (dashed ring and '...' = chose to stay silent)
    letter    = name the speaker uttered (newest conversation only)
    solid line  = listener adopted the name (dropped other names)
    dashed line = listener only learned the name
    grey line   = listener did not change
    Not a persistent network: the baseline draws every group at random."""
    events = list(model.recent_groups)[-last_n:]
    xy = model.layout
    vocab = model.history[-1] if len(events) == 0 else np.array([a.vocab for a in model._agents_list])
    committed = model.committed_mask
    size = _size(model)

    ax.scatter(xy[~committed, 0], xy[~committed, 1], s=size,
               c=[COLORS[int(v)] for v in vocab[~committed]], linewidths=0, zorder=2, alpha=0.55)
    if committed.any():
        ax.scatter(xy[committed, 0], xy[committed, 1], s=size * 2.2, c=COLORS[1],
                   edgecolors="black", linewidths=1.0, marker="D", zorder=2, alpha=0.55)

    n = len(events)
    for j, (spk, hrs, name, outcomes) in enumerate(events):
        newest = j == n - 1
        fade = 0.15 + 0.85 * (j + 1) / n
        col = COLORS[name] if name else "#888888"
        for h, oc in zip(hrs, outcomes[1:]):
            ax.plot([xy[spk, 0], xy[h, 0]], [xy[spk, 1], xy[h, 1]],
                    color=col if oc else "#666666",
                    lw=(2.2 if oc == 2 else 1.4 if oc == 1 else 0.9) * (1.3 if newest else 1),
                    ls="-" if oc == 2 else (":" if oc == 1 else "-"),
                    alpha=fade, zorder=1)
        members = (spk,) + tuple(hrs)
        for idx, oc in zip(members, outcomes):
            if oc:  # this agent changed: mark it with its new state's colour
                ax.scatter(*xy[idx], s=size * 3, facecolors="none",
                           edgecolors=COLORS[int(model.history[-1][idx])] if newest else "none",
                           linewidths=1.2, zorder=4)
        ax.scatter(*xy[spk], s=size * 5, facecolors="none", edgecolors="black",
                   linewidths=1.6 if newest else 0.8, linestyle="--" if name is None else "-",
                   alpha=fade, zorder=4)
        if newest:
            ax.annotate(NAME_LABEL[name] if name else "...", xy[spk], xytext=(7, 7),
                        textcoords="offset points", fontsize=13, fontweight="bold",
                        color=col, zorder=5)
    ax.set_aspect("equal")
    ax.axis("off")
    ax.set_title(f"Latest {n} conversations — interaction {model.interactions:,}", fontsize=10)
    ax.text(0.5, -0.02, "ring = speaker · letter = spoken name · solid = adopted · "
            "dotted = learned · grey = no change", transform=ax.transAxes,
            ha="center", va="top", fontsize=7, color="#555555")


@solara.component
def ConversationPlot(model):
    update_counter.get()
    last_n = solara.use_reactive(8)
    fig = Figure(figsize=(5, 5.2))
    draw_conversations(model, fig.subplots(), last_n.value)
    with solara.Column():
        solara.FigureMatplotlib(fig, format="png", bbox_inches="tight")
        solara.SliderInt("Conversations shown (older ones fade)", value=last_n, min=1, max=200)


def make_conversation_plot_component(page=0):
    return (lambda model: ConversationPlot(model), page)


# ---------------------------------------------------------------------------
# Trait map: agents positioned by two traits
# ---------------------------------------------------------------------------
def draw_trait_map(model, ax, x_trait="conformity", y_trait="boldness"):
    now = model.history[-1]
    committed = model.committed_mask
    jit = 0.012 * model.layout  # tiny fixed jitter so identical traits do not overlap exactly
    x = model.traits[x_trait] + jit[:, 0]
    y = model.traits[y_trait] + jit[:, 1]
    belief = model.traits["belief strength"]
    size = 8 + 80 * belief

    for v in (2, 3, 1):
        m = (now == v) & ~committed
        ax.scatter(x[m], y[m], s=size[m], c=COLORS[v], alpha=0.8, linewidths=0,
                   label=f"{LABELS[v]} ({m.sum()})")
    if committed.any():
        ax.scatter(x[committed], y[committed], s=size[committed], c=COLORS[1], marker="D",
                   edgecolors="black", linewidths=1, label=f"committed ({committed.sum()})")
    ax.set_xlim(-0.06, 1.06)
    ax.set_ylim(-0.06, 1.06)
    ax.set_xlabel(x_trait)
    ax.set_ylabel(y_trait)
    ax.set_title("Trait map — size = belief strength, colour = state", fontsize=10)
    ax.legend(frameon=False, fontsize=7, loc="upper center", bbox_to_anchor=(0.5, -0.18), ncol=2)


@solara.component
def TraitMap(model):
    update_counter.get()
    xt = solara.use_reactive("conformity")
    yt = solara.use_reactive("boldness")
    fig = Figure(figsize=(5, 5))
    draw_trait_map(model, fig.subplots(), xt.value, yt.value)
    with solara.Column():
        solara.FigureMatplotlib(fig, format="png", bbox_inches="tight")
        with solara.Row():
            solara.Select("x axis", value=xt, values=list(TRAITS))
            solara.Select("y axis", value=yt, values=list(TRAITS))


def make_trait_map_component(page=0):
    return (lambda model: TraitMap(model), page)


# ---------------------------------------------------------------------------
# Trait distributions per state
# ---------------------------------------------------------------------------
def draw_trait_hists(model, axes):
    now = model.history[-1]
    committed = model.committed_mask
    bins = np.linspace(0, 1, 21)
    for i, (ax, name) in enumerate(zip(axes, TRAITS)):
        x = model.traits[name]
        groups = [x[(now == v) & ~committed] for v in (1, 3, 2)]
        ax.hist(groups, bins=bins, stacked=True, color=[COLORS[1], COLORS[3], COLORS[2]],
                linewidth=0)
        ax.set_ylabel(name, fontsize=9)
        ax.tick_params(labelsize=7)
        if i == 0:
            ax.set_title("Traits per state (stacked; committed agents excluded)", fontsize=10)


@solara.component
def TraitHistograms(model):
    update_counter.get()
    fig = Figure(figsize=(5, 5.4))
    draw_trait_hists(model, fig.subplots(4, 1))
    fig.subplots_adjust(hspace=0.7)
    solara.FigureMatplotlib(fig, format="png", bbox_inches="tight")


def make_trait_hist_component(page=0):
    return (lambda model: TraitHistograms(model), page)