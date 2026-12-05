# ruff: noqa
"""Design-time check of the Stage-0 independence invariant (SPEC I10). stdlib only, seed 20261203.
Null children (true gain 0), binary rows iid Bernoulli(0.5), n = 70 fresh rows, exact one-sided McNemar at alpha 0.05
(smallest k with P(Bin(m, 1/2) >= k) <= alpha; ACCEPT iff child-only wins b >= k(m)); no futility, no certificates
(they preserve the endpoint decision, so the endpoint alone fixes the false-ACCEPT rate).
Screens read only what the arm says. Arm P = contract-respecting, arm V = violates the contract."""
import json, random, sys
from math import comb
N, ALPHA, TRIALS = 70, 0.05, 200_000
def kcut(m):
    for k in range(m + 1):
        if sum(comb(m, j) for j in range(k, m + 1)) / 2 ** m <= ALPHA: return k
    return m + 1
K = [kcut(m) for m in range(N + 1)]
pc = lambda x: bin(x).count("1")
MASK20 = (1 << 20) - 1
def draw(rng):
    P, C = rng.getrandbits(N), rng.getrandbits(N)
    b, c = pc(C & ~P), pc(P & ~C)
    return P, C, b, c, b >= K[b + c]
def sel(rng):  # 3-case selection minibatch (v0.1.0 R2 size): child minus parent, independent of the fresh rows under the null
    return sum(rng.getrandbits(1) for _ in range(3)) - sum(rng.getrandbits(1) for _ in range(3))
SCREENS = {
 "P0 pass-all": lambda P, C, b, c, s: True,
 "P1 random drop 50%": None,  # needs rng
 "P2 selection gain > 0 only": lambda P, C, b, c, s: s > 0,
 "P3 drop when selection gain >= 2": lambda P, C, b, c, s: s < 2,
 "V1 peek: pass only if child leads on first 20 confirm rows": lambda P, C, b, c, s: pc((C & ~P) & MASK20) > pc((P & ~C) & MASK20),
 "V2 cache leak: pass only if parent scores <= 8 of its first 20 cached rows": lambda P, C, b, c, s: pc(P & MASK20) <= 8,
}
def run_single(seed):
    out = {}
    for name in SCREENS:
        rng = random.Random(f"{seed}/{name}")
        passed = acc = 0
        for _ in range(TRIALS):
            P, C, b, c, a = draw(rng); s = sel(rng)
            ok = (rng.random() < 0.5) if SCREENS[name] is None else SCREENS[name](P, C, b, c, s)
            if ok: passed += 1; acc += a
        r = acc / max(1, passed)
        out[name] = dict(pass_rate=passed / TRIALS, false_accept_given_gated=r, false_accept_per_candidate=acc / TRIALS,
                         mc_se_given_gated=(r * (1 - r) / max(1, passed)) ** 0.5)
    return out
def run_siblings(seed, parents=20_000, sibs=10):
    """Parent stream shared by siblings (SPEC 6 cache, EXACT, bit-only feedback). Gate until first ACCEPT. Pr(A_j | gated, j >= 2)."""
    res = {}
    for name in ["P0 pass-all", "P1 random drop 50%", "P2 selection gain > 0 only", "P3 drop when selection gain >= 2",
                 "V2 cache leak: pass only if parent scores <= 8 of its first 20 cached rows"]:
        rng = random.Random(f"{seed}/sib/{name}")
        gated = acc = tot_gated = tot_acc = 0
        for _ in range(parents):
            P = rng.getrandbits(N)
            for j in range(sibs):
                C = rng.getrandbits(N); s = sel(rng)
                ok = (rng.random() < 0.5) if SCREENS[name] is None else SCREENS[name](P, C, 0, 0, s)
                if not ok: continue
                b, c = pc(C & ~P), pc(P & ~C); a = b >= K[b + c]
                tot_gated += 1; tot_acc += a
                if j >= 1: gated += 1; acc += a
                if a: break
        res[name] = dict(gated_j_ge_2=gated, false_accept_rate_j_ge_2=acc / max(1, gated), overall=tot_acc / max(1, tot_gated))
    return res
if __name__ == "__main__":
    r = dict(single=run_single(20261203), siblings=run_siblings(20261203), n=N, alpha=ALPHA, trials=TRIALS)
    json.dump(r, open(sys.argv[1], "w"), indent=1)
    for k, v in r["single"].items(): print(f"{k:76s} pass {v['pass_rate']:.3f}  FA|gated {v['false_accept_given_gated']:.4f} (+-{v['mc_se_given_gated']:.4f})  FA/candidate {v['false_accept_per_candidate']:.4f}")
    for k, v in r["siblings"].items(): print(f"SIB {k:68s} gated j>=2 {v['gated_j_ge_2']:6d}  Pr(A_j|gated) {v['false_accept_rate_j_ge_2']:.4f}  overall {v['overall']:.4f}")
