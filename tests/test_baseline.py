import numpy as np
 
from speaking_out import NamingGameModel
 
 
def test_no_committed_stays_all_B():
    m = NamingGameModel(n=200, p=0.0, beta=0.5, seed=1)
    for _ in range(20):
        m.step()
    assert m.fraction(2) == 1.0  # nobody ever hears A
 
 
def test_committed_never_change():
    m = NamingGameModel(n=200, p=0.05, beta=0.5, seed=1)
    for _ in range(50):
        m.step()
    assert all(a.vocab == 1 for a in m.agents if a.committed)
 
 
def test_intermediate_beta_minority_takeover():
    # paper: for intermediate beta a small committed minority can win (p=3%)
    wins = 0
    for s in range(5):
        m = NamingGameModel(n=500, k=3, beta=0.4, p=0.03, seed=s)
        m.run_until_absorbed(max_interactions=3_000_000)
        wins += m.fraction(1) == 1.0
    assert wins >= 3
 
 
def test_beta_one_minority_loses():
    m = NamingGameModel(n=500, k=3, beta=1.0, p=0.03, seed=0)
    m.run_until_absorbed(max_interactions=2_000_000)
    assert m.fraction(1) < 1.0
 
 
# ---- heterogeneous traits ----------------------------------------------
def test_trait_means_and_spread():
    m = NamingGameModel(n=3000, beta=0.4, c_sd=0.15, b_mean=0.6, b_sd=0.2, seed=2)
    c, b = m.traits["conformity"], m.traits["boldness"]
    assert abs(c.mean() - 0.4) < 0.02 and abs(c.std() - 0.15) < 0.02
    assert abs(b.mean() - 0.6) < 0.02 and abs(b.std() - 0.2) < 0.02
 
 
def test_silent_agents_change_nothing():
    m = NamingGameModel(n=300, p=0.1, b_mean=0.0, seed=1)
    for _ in range(20):
        m.step()
    assert m.fraction(2) == 0.9 and m.fraction(1) == 0.1
 
 
def test_full_belief_blocks_all_change():
    m = NamingGameModel(n=300, p=0.1, s_mean=1.0, seed=1)
    for _ in range(20):
        m.step()
    assert m.fraction(2) == 0.9
 
 
def test_boldest_are_committed():
    m = NamingGameModel(n=500, p=0.1, b_mean=0.5, b_sd=0.2, committed_choice="boldest", seed=3)
    b, com = m.traits["boldness"], m.committed_mask
    assert com.sum() == 50 and b[com].min() >= b[~com].max()
 
 
def test_full_tolerance_and_conformity_skip_the_AB_state():
    # tau=1 accepts any agreement and beta=1 always adopts it: nobody just "learns"
    m = NamingGameModel(n=300, k=3, beta=1.0, p=0.05, tau_mean=1.0,
                        interactions_per_step=50, seed=0)
    for _ in range(40):
        m.step()
        assert m.fraction(3) == 0.0
    # while in the baseline (tau=0) the undecided state does appear
    m = NamingGameModel(n=300, k=3, beta=1.0, p=0.05, interactions_per_step=50, seed=0)
    seen = 0.0
    for _ in range(40):
        m.step()
        seen = max(seen, m.fraction(3))
    assert seen > 0.0
 