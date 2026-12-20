#!/usr/bin/env python3
"""Verification & demo suite for calibrated `smarter_aim` physics, planner, and AutoQueue scheduler."""
from __future__ import annotations

import math
from pathlib import Path
import statistics
import sys
import time

THIS_DIR = Path(__file__).resolve().parent
if str(THIS_DIR) not in sys.path:
    sys.path.insert(0, str(THIS_DIR))

from autoqueue_planner import AutoQueueProfile, DiverseAutoQueueScheduler, MatchOutcome
from physics import Ball, TableSpec, Vec2, can_ball_hit_ball, can_ball_reach_point, find_best_fit
from planner import plan_best_shots


def test_direct_and_obstructed():
    table = TableSpec()
    # Cue at (-40, 0), ball 1 aligned toward top-right pocket (idx 3), ball 2 dead-blocked by ball 9
    balls = [
        Ball(0, Vec2(-40.0, 0.0), classification=0),
        Ball(1, Vec2(60.0, 32.0), classification=1),
        Ball(2, Vec2(50.0, -35.0), classification=1),
        Ball(9, Vec2(5.0, -17.5), classification=2),  # dead-center blocker for cue -> ball 2
        Ball(8, Vec2(0.0, -40.0), classification=3),
    ]
    assert can_ball_hit_ball(balls[0], balls[1], balls, table)
    assert not can_ball_hit_ball(balls[0], balls[2], balls, table)
    assert can_ball_reach_point(balls[0], balls[1].pos, (0, 1), balls, table)

    t0 = time.perf_counter()
    shots = plan_best_shots(balls, legal_targets=[1, 2], table=table, top_k=3)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    assert len(shots) >= 1, "expected at least one verified shot"
    best = shots[0]
    assert best.target_ball == 1 and not best.scratched
    print(
        f"[PASS] Direct shot ({elapsed_ms:.2f} ms): target=#{best.target_ball} pocket={best.pocket_index} "
        f"type={best.shot_type} angle={math.degrees(best.aim_angle_rad):.2f} deg "
        f"power={best.power_norm:.2f} cut={best.cut_angle_deg:.1f} deg score={best.score:.2f}"
    )


def test_bank_shot():
    table = TableSpec()
    # All 6 direct pockets blocked; ball 3 must bank off the top rail into bottom-middle (pocket 1)
    balls = [
        Ball(0, Vec2(45.0, -35.0), classification=0),
        Ball(3, Vec2(30.0, -5.0), classification=1),
        Ball(10, Vec2(16.0, -36.0), classification=2),   # blocks direct bottom-mid
        Ball(11, Vec2(80.0, -35.0), classification=2),   # blocks direct bottom-right
        Ball(12, Vec2(80.0, 35.0), classification=2),    # blocks direct top-right
        Ball(13, Vec2(-50.0, 30.0), classification=2),   # blocks direct top-left
        Ball(14, Vec2(-50.0, -30.0), classification=2),  # blocks direct bottom-left
        Ball(15, Vec2(3.0, 52.0), classification=2),     # blocks direct top-mid
    ]
    t0 = time.perf_counter()
    shots = plan_best_shots(balls, legal_targets=[3], table=table, include_banks=True, top_k=3)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    assert len(shots) >= 1 and shots[0].shot_type.startswith("bank_"), f"expected verified bank shot, got {shots}"
    print(
        f"[PASS] Bank shot ({elapsed_ms:.2f} ms): {len(shots)} verified candidate(s); "
        f"top: #{shots[0].target_ball} pocket={shots[0].pocket_index} type={shots[0].shot_type} "
        f"power={shots[0].power_norm:.2f} score={shots[0].score:.2f}"
    )


def test_find_best_fit():
    table = TableSpec()
    balls = [Ball(1, Vec2(-80.0, 2.0), classification=1)]
    pos = find_best_fit(Vec2(-80.0, 0.0), obey_respot_bounds=True, all_balls=balls, table=table)
    dist = (pos - balls[0].pos).norm()
    assert dist > 2.0 * table.ball_radius, f"overlap detected: dist={dist}"
    assert pos.x <= -table.half_w * 0.5 - table.ball_radius
    print(
        f"[PASS] find_best_fit: respot (-80, 0) blocked by (-80, 2) -> ({pos.x:.6f}, {pos.y:.6f}), "
        f"clearance={dist:.6f} (2*R={2.0*table.ball_radius:.6f})"
    )


def test_full_rack_latency():
    table = TableSpec()
    balls = [
        Ball(0, Vec2(-55.0, -10.0), classification=0),
        Ball(1, Vec2(65.0, 32.0), classification=1),
        Ball(2, Vec2(20.0, -40.0), classification=1),
        Ball(3, Vec2(-95.0, 38.0), classification=1),
        Ball(4, Vec2(85.0, -35.0), classification=1),
        Ball(5, Vec2(-15.0, 44.0), classification=1),
        Ball(6, Vec2(100.0, 12.0), classification=1),
        Ball(7, Vec2(-30.0, -42.0), classification=1),
        Ball(8, Vec2(5.0, 5.0), classification=3),
        Ball(9, Vec2(-80.0, -25.0), classification=2),
        Ball(10, Vec2(40.0, 18.0), classification=2),
        Ball(11, Vec2(55.0, -12.0), classification=2),
        Ball(12, Vec2(-20.0, 15.0), classification=2),
        Ball(13, Vec2(95.0, 45.0), classification=2),
        Ball(14, Vec2(-70.0, 20.0), classification=2),
        Ball(15, Vec2(35.0, -48.0), classification=2),
    ]
    samples = []
    for _ in range(5):
        t0 = time.perf_counter()
        shots = plan_best_shots(balls, legal_targets=[1, 2, 3, 4, 5, 6, 7], table=table, top_k=5)
        samples.append((time.perf_counter() - t0) * 1000.0)
    med_ms = statistics.median(samples)
    assert len(shots) >= 1 and med_ms < 50.0, f"latency budget exceeded: {med_ms:.2f} ms"
    print(f"[PASS] Full 16-ball aim latency: median={med_ms:.2f} ms (max={max(samples):.2f} ms, budget < 50 ms)")


def test_autoqueue_diversity():
    sched = DiverseAutoQueueScheduler(AutoQueueProfile(tables_8ball_mask=63, max_table_8ball=3), seed=42)
    outcomes = [True, True, False, False, False, True, True, True, True, False] * 5
    decisions = [sched.next_decision(coin_balance_millions=0.8, last_won=w) for w in outcomes]
    tiers = {d.selected_tier for d in decisions}
    delays = [d.delay_sec for d in decisions]
    assert len(tiers) >= 3, f"expected >=3 distinct tiers, got {tiers}"
    assert min(delays) >= 35.0 and max(delays) <= 120.0, f"delay outside 35-120s: [{min(delays)}, {max(delays)}]"
    assert max(delays) - min(delays) >= 20.0, "expected varied human-like delays"
    print(
        f"[PASS] AutoQueue diversity: {len(decisions)} matches, tiers={sorted(tiers)}, "
        f"delay range=[{min(delays):.1f}s..{max(delays):.1f}s], median={statistics.median(delays):.1f}s"
    )
    for d in decisions[:5]:
        print(f"       match {d.match_index}: tier={d.selected_tier} mask={d.tables_mask} delay={d.delay_sec:.1f}s ({d.reason})")

    # Adaptive cheater-avoidance check: infest tier 3 with 85% cheaters, clean tiers 0..2
    adapt = DiverseAutoQueueScheduler(AutoQueueProfile(tables_8ball_mask=63, max_table_8ball=3), seed=77)
    counts = {0: 0, 1: 0, 2: 0, 3: 0}
    desync_hits = 0
    for i in range(80):
        dec = adapt.next_decision(coin_balance_millions=1.2)
        counts[dec.selected_tier] += 1
        if dec.reason == "cheater_wave_desync":
            desync_hits += 1
        is_cheater = (dec.selected_tier == 3) and ((i % 10) < 9)
        adapt.record_outcome(
            MatchOutcome(
                tier=dec.selected_tier,
                won=not is_cheater,
                opponent_avg_shot_sec=0.8 if is_cheater else 4.2,
                opponent_runout_turns=1 if is_cheater else 4,
            )
        )
    assert counts[3] < min(counts[0], counts[1], counts[2]), f"tier 3 not avoided: {counts}"
    assert desync_hits >= 1, "expected cheater_wave_desync cooldowns"
    print(f"[PASS] Adaptive cheater avoidance: tier_counts={counts}, desync_cooldowns={desync_hits}")


if __name__ == "__main__":
    test_direct_and_obstructed()
    test_bank_shot()
    test_find_best_fit()
    test_full_rack_latency()
    test_autoqueue_diversity()
    print("ALL CHECKS PASSED.")
