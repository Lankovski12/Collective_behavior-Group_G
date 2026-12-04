"""Higher-order Naming Game with a committed minority and heterogeneous agents.

Baseline: Iacopini, Petri, Baronchelli & Barrat (2022), Commun. Phys. 5, 64,
doi:10.1038/s42005-022-00845-y  (original code: github.com/iaciac/higher-order-NG)

Vocabulary of an agent is a bitmask: A=1, B=2, AB=3 (knows both names).

Individual traits (all in [0, 1]):
  boldness  b_i : probability that i speaks when chosen as speaker (else silence)
  conformity c_i: probability that i adopts the name the group agreed on
                  (the baseline's beta, now per agent)
  tolerance tau_i: i accepts an agreement if the share of listeners who do not
                  know the spoken name is <= tau_i  (0 = unanimity)
  belief    s_i : probability that i resists *any* change in this interaction
                  (committed agents have s = 1)

Defaults (b=1, c=beta, tau=0, s=0, no spread) reproduce the baseline model.
One call to ``step()`` runs ``interactions_per_step`` group interactions
(the paper's "time step" is ONE group interaction).
"""
from __future__ import annotations

from collections import deque

import mesa
import numpy as np

A, B, AB = 1, 2, 3
TRAITS = ("boldness", "conformity", "tolerance", "belief strength")


class RowCollector:
    """Thread-safe replacement for mesa.DataCollector.

    The Solara dashboard redraws plots from another thread while the model
    steps. mesa.DataCollector appends to its columns one by one, so a redraw
    in between sees columns of unequal length. Here each collected row is a
    single list.append, which is atomic.
    """

    def __init__(self, reporters):
        self.reporters = reporters
        self.rows = []

    def collect(self, model):
        self.rows.append({k: f(model) for k, f in self.reporters.items()})

    def get_model_vars_dataframe(self):
        import pandas as pd
        return pd.DataFrame(list(self.rows))


class NamingGameAgent(mesa.Agent):
    def __init__(self, model, vocab, committed=False, boldness=1.0,
                 conformity=0.5, tolerance=0.0, belief=0.0):
        super().__init__(model)
        self.vocab = vocab
        self.committed = committed
        self.boldness = boldness
        self.conformity = conformity
        self.tolerance = tolerance
        self.belief = 1.0 if committed else belief

    def speak(self) -> int:
        """Pick a name from the own vocabulary uniformly at random."""
        if self.vocab == AB:
            return A if self.model.random.random() < 0.5 else B
        return self.vocab

    def knows(self, name: int) -> bool:
        return bool(self.vocab & name)


class NamingGameModel(mesa.Model):
    """Naming game on a homogeneously mixed population, groups of size k.

    n, k, p : population size, group size, fraction of committed agents (name A)
    beta, c_sd : mean / spread of conformity (beta is the baseline's single value)
    b_mean, b_sd : boldness;  tau_mean, tau_sd : tolerance;  s_mean, s_sd : belief
        (spread is a standard deviation; traits follow a Beta distribution.
         A spread needs a mean strictly between 0 and 1.)
    committed_choice : "random" or "boldest" - who the committed agents are
    coin : "group" (one random draw shared by the whole group, as in the
           baseline) or "agent" (every member flips its own coin)
    interactions_per_step : group interactions executed per model step
    """

    def __init__(self, n=1000, k=3, beta=0.5, p=0.05, c_sd=0.0,
                 b_mean=1.0, b_sd=0.0, tau_mean=0.0, tau_sd=0.0,
                 s_mean=0.0, s_sd=0.0, committed_choice="random",
                 coin="group", interactions_per_step=100, seed=None):
        super().__init__(rng=seed)
        assert committed_choice in ("random", "boldest") and coin in ("group", "agent")
        self.n, self.k, self.beta, self.p = n, k, beta, p
        self.coin = coin
        self.interactions_per_step = interactions_per_step
        self.interactions = 0

        boldness = self._draw(b_mean, b_sd)
        conformity = self._draw(beta, c_sd)
        tolerance = self._draw(tau_mean, tau_sd)
        belief = self._draw(s_mean, s_sd)

        n_committed = int(round(p * n))
        if committed_choice == "boldest":
            chosen = np.argsort(-boldness, kind="stable")[:n_committed]
        else:
            chosen = self.rng.choice(n, n_committed, replace=False)
        is_committed = np.zeros(n, dtype=bool)
        is_committed[chosen] = True
        belief = np.where(is_committed, 1.0, belief)

        for i in range(n):
            NamingGameAgent(self, vocab=A if is_committed[i] else B,
                            committed=bool(is_committed[i]),
                            boldness=float(boldness[i]), conformity=float(conformity[i]),
                            tolerance=float(tolerance[i]), belief=float(belief[i]))
        self._agents_list = list(self.agents)
        self._index = {a.unique_id: i for i, a in enumerate(self._agents_list)}
        self.traits = {"boldness": boldness, "conformity": conformity,
                       "tolerance": tolerance, "belief strength": belief}
        self.committed_mask = is_committed

        self.last_group = None                    # (speaker_index, [hearer_indices])
        self.recent_groups = deque(maxlen=1000)   # events: (speaker, hearers, name, outcomes)
        self.history = deque(maxlen=200)          # vocab snapshot of every agent, per step
        self.history.append(self.snapshot())
        self.layout = self._make_layout()

        self.datacollector = RowCollector({
            "n_A": lambda m: m.fraction(A),
            "n_B": lambda m: m.fraction(B),
            "n_AB": lambda m: m.fraction(AB),
            "interactions": lambda m: m.interactions,
        })
        self.datacollector.collect(self)

    # ---- setup helpers -----------------------------------------------
    def _draw(self, mean, sd):
        """n draws of a trait: constant if sd=0, otherwise Beta(mean, sd)."""
        if sd <= 0 or mean <= 0 or mean >= 1:
            return np.full(self.n, float(mean))
        var = min(sd ** 2, 0.99 * mean * (1 - mean))
        kappa = mean * (1 - mean) / var - 1
        return self.rng.beta(mean * kappa, (1 - mean) * kappa, self.n)

    def _make_layout(self):
        """Fixed 2D positions for drawing (sunflower spiral, randomly assigned).

        Homogeneous mixing has no real geometry, so positions carry no meaning;
        they only give every agent a stable spot in the picture.
        """
        i = np.arange(self.n)
        r, th = np.sqrt(i + 0.5), i * 2.399963229728653
        pts = np.column_stack([r * np.cos(th), r * np.sin(th)]) / np.sqrt(self.n)
        return pts[self.rng.permutation(self.n)]

    def snapshot(self):
        """Vocabulary of every agent as an int array (index = agent index)."""
        return np.fromiter((a.vocab for a in self._agents_list), dtype=np.int8, count=self.n)

    # ---- observables -------------------------------------------------
    def fraction(self, vocab: int) -> float:
        """Fraction of agents with exactly this vocabulary (committed count as A)."""
        return sum(1 for a in self._agents_list if a.vocab == vocab) / self.n

    @property
    def absorbed(self) -> bool:
        v = self._agents_list[0].vocab
        return all(a.vocab == v for a in self._agents_list)

    # ---- dynamics ----------------------------------------------------
    def interact(self):
        group = self.random.sample(self._agents_list, self.k)
        speaker, hearers = group[0], group[1:]
        spk = self._index[speaker.unique_id]
        hrs = tuple(self._index[h.unique_id] for h in hearers)
        self.last_group = (spk, list(hrs))
        self.interactions += 1

        # boldness: a silent speaker reveals nothing, nothing happens
        if speaker.boldness < 1.0 and self.random.random() >= speaker.boldness:
            self.recent_groups.append((spk, hrs, None, (0,) * self.k))
            return

        name = speaker.speak()
        unknown = sum(not h.knows(name) for h in hearers) / (self.k - 1)
        shared = self.random.random()
        outcomes = []
        for a in group:
            old = a.vocab
            resists = a.committed or (a.belief > 0 and self.random.random() < a.belief)
            if not resists:
                r = shared if self.coin == "group" else self.random.random()
                if unknown <= a.tolerance + 1e-12 and r < a.conformity:
                    a.vocab = name                       # adopt: drop all other names
                elif not a.knows(name):
                    a.vocab |= name                      # just learn the name
            outcomes.append(0 if a.vocab == old else (2 if a.vocab == name else 1))
        self.recent_groups.append((spk, hrs, name, tuple(outcomes)))

    def step(self):
        for _ in range(self.interactions_per_step):
            self.interact()
        self.history.append(self.snapshot())
        self.datacollector.collect(self)

    def run_until_absorbed(self, max_interactions=5_000_000):
        while not self.absorbed and self.interactions < max_interactions:
            self.step()
        return self.absorbed