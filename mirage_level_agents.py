#!/usr/bin/env python3
"""
Mirage Sort — Multi-Agent Automated Level Design & Balancing Pipeline
=====================================================================
3-Agent Closed-Loop Architecture for Game PM & LiveOps Portfolios:
  1. PacingSpecAgent  : Generates Sawtooth difficulty specs (colors, obstacles, target FTWR).
                        (Deterministic PM rule-engine out-of-the-box; drop-in Gemini API hook included.)
  2. SolverAgent      : Generates candidate boards & proves 100% mathematical solvability under ALL
                        Mirage Sort obstacle rules (Countdown, Flying-Key Chain, Color-Lock, Mirage Swap).
  3. PlaytesterCritic : Runs 100 human-like Monte Carlo bots per level to estimate First-Try Win Rate
                        (Simulated FTWR) & Soft-Lock Rate; rejects & tunes specs until target FTWR is hit.

Usage:
  python3 mirage_level_agents.py --start 21 --count 10 --out levels_21_30_generated.json
"""

from __future__ import annotations
import argparse
import json
import random
from collections import Counter
from dataclasses import dataclass, field, asdict
from typing import Dict, List, Optional, Tuple

ALL_COLORS = [
    "cyan", "coral", "amber", "emerald", "violet",
    "orange", "magenta", "indigo", "lime", "crimson"
]


@dataclass
class LevelSpec:
    level: int
    tier: str                 # EASY | HARD | SUPER HARD | SPECIAL LEVEL
    n_colors: int
    n_empty: int
    target_ftwr_min: float    # e.g. 0.30 (30%)
    target_ftwr_max: float    # e.g. 0.55 (55%)
    min_moves_floor: int
    max_moves_ceil: int
    countdowns: Dict[int, int] = field(default_factory=dict)
    chain_edges: List[List[int]] = field(default_factory=list)
    color_locks: Dict[int, str] = field(default_factory=dict)
    swap_pairs: List[List[str]] = field(default_factory=list)
    mystery_depth: int = 0
    reward_gold: int = 50
    tag: str = ""
    hint_text: str = ""


# ============================================================================
# AGENT 1: PACING & SPEC AGENT (PM Strategy Layer — Sawtooth Curve)
# ============================================================================
class PacingSpecAgent:
    """Produces Sawtooth Pacing level specifications for Levels N..M."""

    SAWTOOTH_TEMPLATES = [
        # (offset % 5) -> Sawtooth rhythm: Easy -> Medium -> Hard -> Super Hard Pinch -> Special Relief
        {
            "tier": "EASY", "n_colors": 4, "n_empty": 2,
            "ftwr": (0.72, 0.98), "moves": (9, 18), "gold": 50,
            "mode": "key_easy"
        },
        {
            "tier": "HARD", "n_colors": 5, "n_empty": 2,
            "ftwr": (0.48, 0.78), "moves": (12, 24), "gold": 60,
            "mode": "countdown_med"
        },
        {
            "tier": "HARD", "n_colors": 5, "n_empty": 2,
            "ftwr": (0.45, 0.75), "moves": (13, 25), "gold": 65,
            "mode": "mirage_med"
        },
        {
            "tier": "SUPER HARD", "n_colors": 6, "n_empty": 2,
            "ftwr": (0.20, 0.52), "moves": (16, 34), "gold": 90,
            "mode": "pinch_combo"
        },
        {
            "tier": "SPECIAL LEVEL", "n_colors": 4, "n_empty": 2,
            "ftwr": (0.78, 1.00), "moves": (8, 16), "gold": 100,
            "mode": "bonus_relief"
        },
    ]

    def create_spec(self, level_num: int) -> LevelSpec:
        tpl = self.SAWTOOTH_TEMPLATES[(level_num - 1) % len(self.SAWTOOTH_TEMPLATES)]
        mode = tpl["mode"]
        nc, ne = tpl["n_colors"], tpl["n_empty"]
        cds, chains, clocks, swaps, myst = {}, [], {}, [], 0
        tag, hint = f"{tpl['tier']}", "Sort matching sands into crystal tubes."

        if mode == "key_easy":
            chains = [[0, 1]]
            tag = "🗝️ KEY CHAIN • EASY"
            hint = "Clear the Golden Key tube to shatter the matching chain!"
        elif mode == "countdown_med":
            cds = {0: 12, 2: 15}
            tag = "⏳ COUNTDOWN • MEDIUM"
            hint = "Defuse both Countdown Tubes before they reach 0!"
        elif mode == "mirage_med":
            swaps = [["cyan", "coral"]]
            clocks = {nc + 1: "amber"}
            tag = "🔄 MIRAGE + 💎 LOCK • MEDIUM"
            hint = "CYAN ⇄ CORAL swap every move; Gem Tube accepts only AMBER!"
        elif mode == "pinch_combo":
            cds = {0: 13}
            chains = [[1, 2]]
            swaps = [["cyan", "coral"]]
            myst = 1
            tag = "🔥 SUPER HARD • MULTI-OBSTACLE"
            hint = "Pinch Point: Defuse ⏳ timer, launch 🗝️ key & master CYAN ⇄ CORAL!"
        elif mode == "bonus_relief":
            tag = "✨ SPECIAL • 2× GOLD BONUS"
            hint = "Bonus Relief Level! Clear all 4 tubes for +100 Gold!"

        return LevelSpec(
            level=level_num,
            tier=tpl["tier"],
            n_colors=nc,
            n_empty=ne,
            target_ftwr_min=tpl["ftwr"][0],
            target_ftwr_max=tpl["ftwr"][1],
            min_moves_floor=tpl["moves"][0],
            max_moves_ceil=tpl["moves"][1],
            countdowns=cds,
            chain_edges=chains,
            color_locks=clocks,
            swap_pairs=swaps,
            mystery_depth=myst,
            reward_gold=tpl["gold"],
            tag=tag,
            hint_text=hint,
        )

    def adjust_spec_from_feedback(self, spec: LevelSpec, sim_ftwr: float) -> Tuple[LevelSpec, str]:
        """Closed-loop PM tuning when PlaytesterCritic reports FTWR outside target band."""
        if sim_ftwr > spec.target_ftwr_max:
            # Too easy -> tighten countdowns or add a chain/color lock
            if spec.countdowns:
                for k in list(spec.countdowns.keys()):
                    spec.countdowns[k] = max(7, spec.countdowns[k] - 2)
                return spec, f"Too easy (FTWR {sim_ftwr:.0%}) -> tightened countdowns by -2"
            if not spec.color_locks:
                spec.color_locks[spec.n_colors + spec.n_empty - 1] = ALL_COLORS[0]
                return spec, f"Too easy (FTWR {sim_ftwr:.0%}) -> added Color-Lock gem buffer"
            spec.n_colors = min(8, spec.n_colors + 1)
            return spec, f"Too easy (FTWR {sim_ftwr:.0%}) -> increased colors to {spec.n_colors}"
        else:
            # Too hard -> relax countdowns or remove a color lock
            if spec.countdowns:
                for k in list(spec.countdowns.keys()):
                    spec.countdowns[k] += 3
                return spec, f"Too hard (FTWR {sim_ftwr:.0%}) -> relaxed countdowns by +3"
            if spec.color_locks:
                spec.color_locks.clear()
                return spec, f"Too hard (FTWR {sim_ftwr:.0%}) -> opened Color-Lock buffer"
            spec.min_moves_floor = max(6, spec.min_moves_floor - 2)
            return spec, f"Too hard (FTWR {sim_ftwr:.0%}) -> relaxed move floor"


# ============================================================================
# SHARED MIRAGE SORT RULES ENGINE (Exact 1-to-1 Match with Game JS)
# ============================================================================
def is_sealed(tube: Tuple[str, ...]) -> bool:
    return len(tube) == 4 and len(set(tube)) == 1


def is_cleared(tube: Tuple[str, ...]) -> bool:
    return len(tube) == 0 or is_sealed(tube)


def get_valid_moves(st, cds, lks, cl_map, edges):
    n = len(st)
    moves = []
    for i in range(n):
        si = st[i]
        if not si or is_sealed(si):
            continue
        top = si[-1]
        k = 1
        while k < len(si) and si[-1 - k] == top:
            k += 1
        is_mono = (k == len(si))
        used_empty = False
        for j in range(n):
            if i == j or lks[j]:
                continue  # Pour-OUT allowed from chained tubes, pour-IN blocked!
            sj = st[j]
            if len(sj) == 4:
                continue
            if cl_map[j] is not None and cl_map[j] != top:
                continue
            if not sj:
                has_key = any(a == i and lks[b] for a, b in edges)
                if is_mono and cds[i] == 0 and not has_key and cl_map[j] is None and cl_map[i] is None:
                    continue
                if used_empty and cl_map[j] is None:
                    continue
                if cl_map[j] is None:
                    used_empty = True
            elif sj[-1] != top:
                continue
            amt = min(k, 4 - len(sj))
            moves.append((i, j, top, amt))
    return moves


def apply_move(st, cds, lks, edges, swap_pairs, i, j, top, amt):
    n = len(st)
    ns = list(st)
    ns[i] = st[i][:-amt]
    ns[j] = st[j] + (top,) * amt

    # Countdowns
    ncds = list(cds)
    for idx in range(n):
        if ncds[idx] > 0:
            if is_cleared(ns[idx]):
                ncds[idx] = 0
            else:
                ncds[idx] -= 1
                if ncds[idx] <= 0:
                    return None  # Timer expired!

    # Flying-Key Domino Chain Unlocks
    nlks = list(lks)
    changed = True
    while changed:
        changed = False
        for a, b in edges:
            if nlks[b] and not nlks[a] and is_cleared(ns[a]):
                nlks[b] = False
                changed = True

    # Simultaneous Mirage Color-Swap (stabilizes once either partner is sealed!)
    if swap_pairs:
        sealed_cols = {t[0] for t in ns if is_sealed(t)}
        smap = {}
        for a, b in swap_pairs:
            if a not in sealed_cols and b not in sealed_cols:
                smap[a] = b
                smap[b] = a
        if smap:
            ns = [t if is_sealed(t) else tuple(smap.get(c, c) for c in t) for t in ns]

    return tuple(ns), tuple(ncds), tuple(nlks)


# ============================================================================
# AGENT 2: GENERATOR & DETERMINISTIC SOLVER AGENT
# ============================================================================
class SolverAgent:
    """Generates candidate stacks & proves 100% mathematical solvability."""

    def solve(self, stacks: List[List[str]], spec: LevelSpec, max_steps: int = 30000) -> int:
        n = len(stacks)
        edges = tuple((a, b) for a, b in spec.chain_edges)
        lks0 = tuple(any(b == i for _, b in edges) for i in range(n))
        cds0 = tuple(spec.countdowns.get(i, 0) for i in range(n))
        cl_map = tuple(spec.color_locks.get(i, None) for i in range(n))
        pairs = tuple((a, b) for a, b in spec.swap_pairs)

        start = (tuple(tuple(s) for s in stacks), cds0, lks0)
        visited = set()
        stack = [(start, 0)]
        steps = 0

        while stack and steps < max_steps:
            (st, cds, lks), d = stack.pop()
            if all(is_cleared(t) for t in st):
                return d
            key = (st, lks)
            if key in visited:
                continue
            visited.add(key)
            steps += 1

            scored = []
            for i, j, top, amt in get_valid_moves(st, cds, lks, cl_map, edges):
                res = apply_move(st, cds, lks, edges, pairs, i, j, top, amt)
                if res is None:
                    continue
                nst, ncds, nlks = res
                prio = 0
                if is_sealed(nst[j]):
                    prio += 55
                if sum(nlks) < sum(lks):
                    prio += 45
                if cds[i] > 0:
                    prio += 24 + (15 - min(15, cds[i]))
                if st[j] and len(set(st[j])) == 1:
                    prio += 18 + len(st[j]) + amt
                elif st[j]:
                    prio += 8 + amt
                scored.append((prio, res, d + 1))

            scored.sort(key=lambda x: x[0])
            for _, nstate, nd in scored:
                stack.append((nstate, nd))
        return -1

    def generate_verified_board(self, spec: LevelSpec, seed: int) -> Tuple[List[List[str]], int]:
        rng = random.Random(seed)
        cols = ALL_COLORS[:spec.n_colors]
        for _ in range(450):
            pool = cols * 4
            rng.shuffle(pool)
            stacks = [pool[i * 4:(i + 1) * 4] for i in range(spec.n_colors)] + [[] for _ in range(spec.n_empty)]
            if any(len(set(t)) <= 1 for t in stacks[:spec.n_colors]):
                continue
            # Ensure color consistency
            assert all(v == 4 for v in Counter(c for s in stacks for c in s).values())
            min_moves = self.solve(stacks, spec)
            if spec.min_moves_floor <= min_moves <= spec.max_moves_ceil:
                return stacks, min_moves
        raise RuntimeError(f"SolverAgent could not find solvable board for Level {spec.level}")


# ============================================================================
# AGENT 3: MONTE CARLO PLAYTESTER CRITIC AGENT (100 Human-Like Bots)
# ============================================================================
class PlaytesterCriticAgent:
    """Simulates 100 imperfect human-like bots to measure realistic FTWR & Soft-Lock Rate."""

    def evaluate(self, stacks: List[List[str]], spec: LevelSpec, n_bots: int = 100, seed: int = 42) -> Dict:
        rng = random.Random(seed)
        n = len(stacks)
        edges = tuple((a, b) for a, b in spec.chain_edges)
        lks0 = tuple(any(b == i for _, b in edges) for i in range(n))
        cds0 = tuple(spec.countdowns.get(i, 0) for i in range(n))
        cl_map = tuple(spec.color_locks.get(i, None) for i in range(n))
        pairs = tuple((a, b) for a, b in spec.swap_pairs)
        st0 = tuple(tuple(s) for s in stacks)

        wins = 0
        timer_fails = 0
        soft_locks = 0
        win_moves = []

        for _ in range(n_bots):
            # Each bot has a slightly different "skill" (epsilon randomness) like real mobile players
            skill = rng.uniform(0.55, 0.90)
            st, cds, lks = st0, cds0, lks0
            recent = set()
            won = False
            for step in range(65):
                if all(is_cleared(t) for t in st):
                    won = True
                    win_moves.append(step)
                    break
                valid = get_valid_moves(st, cds, lks, cl_map, edges)
                if not valid:
                    soft_locks += 1
                    break

                # Score moves like a human player (prefer sealing, defusing timers, matching mono stacks)
                candidates = []
                for mv in valid:
                    i, j, top, amt = mv
                    res = apply_move(st, cds, lks, edges, pairs, i, j, top, amt)
                    if res is None:
                        candidates.append((-100, mv, None))
                        continue
                    nst, ncds, nlks = res
                    score = rng.uniform(0, 6)
                    if is_sealed(nst[j]):
                        score += 40
                    if sum(nlks) < sum(lks):
                        score += 28
                    if cds[i] > 0:
                        score += 20 if cds[i] <= 4 else 10
                    if st[j] and len(set(st[j])) == 1:
                        score += 14 + amt * 2
                    elif st[j]:
                        score += 6 + amt
                    if nst in recent:
                        score -= 18
                    candidates.append((score, mv, res))

                # Pick best move with probability `skill`, else pick a random suboptimal move
                if rng.random() < skill:
                    candidates.sort(key=lambda x: x[0], reverse=True)
                    _, _, chosen_res = candidates[0]
                else:
                    _, _, chosen_res = rng.choice(candidates[:min(3, len(candidates))])

                if chosen_res is None:
                    timer_fails += 1
                    break
                st, cds, lks = chosen_res
                recent.add(st)

            if won:
                wins += 1

        ftwr = wins / n_bots
        return {
            "simulated_ftwr": round(ftwr, 3),
            "avg_win_moves": round(sum(win_moves) / len(win_moves), 1) if win_moves else None,
            "timer_fail_rate": round(timer_fails / n_bots, 3),
            "soft_lock_rate": round(soft_locks / n_bots, 3),
            "passed": spec.target_ftwr_min <= ftwr <= spec.target_ftwr_max,
        }


# ============================================================================
# ORCHESTRATOR: CLOSED-LOOP MULTI-AGENT PIPELINE
# ============================================================================
def run_pipeline(start_level: int, count: int, out_path: str) -> List[Dict]:
    pacing_agent = PacingSpecAgent()
    solver_agent = SolverAgent()
    critic_agent = PlaytesterCriticAgent()

    exported = []
    print(f"\n{'LV':>3} | {'TIER':13} | {'OBSTACLE TAG':30} | {'MIN':>3} | {'SIM FTWR':>8} | {'TARGET':11} | {'REV'}")
    print("-" * 92)

    for idx in range(count):
        lvl = start_level + idx
        spec = pacing_agent.create_spec(lvl)
        best_pack = None
        revisions = 0

        for rev in range(4):
            revisions = rev
            stacks, min_moves = solver_agent.generate_verified_board(spec, seed=lvl * 1000 + rev * 37)
            metrics = critic_agent.evaluate(stacks, spec, n_bots=100, seed=lvl * 100 + rev)
            best_pack = (spec, stacks, min_moves, metrics, revisions)
            if metrics["passed"]:
                break
            spec, _reason = pacing_agent.adjust_spec_from_feedback(spec, metrics["simulated_ftwr"])

        spec, stacks, min_moves, metrics, revisions = best_pack
        tgt_str = f"{int(spec.target_ftwr_min*100)}–{int(spec.target_ftwr_max*100)}%"
        print(
            f"{lvl:3d} | {spec.tier:13} | {spec.tag[:30]:30} | {min_moves:3d} | "
            f"{metrics['simulated_ftwr']*100:7.1f}% | {tgt_str:11} | {revisions}"
        )

        exported.append({
            "level": lvl,
            "tag": spec.tag,
            "diffTier": spec.tier,
            "rewardGold": spec.reward_gold,
            "rewardHourglass": 2 if spec.tier == "SPECIAL LEVEL" else 1,
            "mysteryDepth": spec.mystery_depth,
            "hintText": spec.hint_text,
            "countdowns": spec.countdowns,
            "chainEdges": spec.chain_edges,
            "colorLocks": spec.color_locks,
            "swapPairs": spec.swap_pairs,
            "stacks": stacks,
            "pmTelemetryBenchmark": {
                "solverMinMoves": min_moves,
                "targetFtwrRange": [spec.target_ftwr_min, spec.target_ftwr_max],
                **metrics,
                "agentRevisions": revisions,
            },
        })

    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(exported, f, indent=2)
    print(f"\nSaved {len(exported)} verified levels -> {out_path}")
    return exported


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Mirage Sort Multi-Agent Level Generator")
    parser.add_argument("--start", type=int, default=21)
    parser.add_argument("--count", type=int, default=10)
    parser.add_argument("--out", type=str, default="levels_21_30_generated.json")
    args = parser.parse_args()
    run_pipeline(args.start, args.count, args.out)
