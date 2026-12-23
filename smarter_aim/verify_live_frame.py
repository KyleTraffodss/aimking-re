#!/usr/bin/env python3
"""Compare live on-device frames (`live_frames.jsonl`) against `smarter_aim` physics & planner.

For each captured frame sequence:
1. Parses `Table->mTableProperties` class, `tableBounds`, `visualOrigin`, and `Ball*` states.
2. Runs `plan_best_shots` on stationary pre-shot frames and reports top recommendations + latency.
3. Detects real shot transitions (stationary -> cue moving -> settled) and compares
   `simulate_shot` predicted post-shot ball positions & potted balls against observed positions.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import sys
import time
from typing import List, Optional

THIS_DIR = Path(__file__).resolve().parent
if str(THIS_DIR) not in sys.path:
    sys.path.insert(0, str(THIS_DIR))

from physics import Ball, TableSpec, Vec2, simulate_shot
from planner import plan_best_shots


def table_spec_from_frame(frame: dict) -> TableSpec:
    cls_name = str(frame.get("tablePropsClass", ""))
    spec = TableSpec.narrow() if "Narrow" in cls_name else TableSpec()
    bounds = frame.get("bounds")
    if isinstance(bounds, list) and len(bounds) == 4:
        w, h = float(bounds[2]), float(bounds[3])
        if 200.0 <= w <= 300.0 and 100.0 <= h <= 160.0:
            new_half_w = 0.5 * w
            new_half_h = 0.5 * h
            dw = new_half_w - spec.half_w
            dh = new_half_h - spec.half_h
            pockets = tuple(
                Vec2(
                    pk.x + (dw if pk.x > 0.0 else (-dw if pk.x < 0.0 else 0.0)),
                    pk.y + (dh if pk.y > 0.0 else (-dh if pk.y < 0.0 else 0.0)),
                )
                for pk in spec.pockets
            )
            spec = TableSpec(
                half_w=new_half_w,
                half_h=new_half_h,
                ball_radius=spec.ball_radius,
                pocket_radius=spec.pocket_radius,
                corner_jaw=spec.corner_jaw,
                side_jaw=spec.side_jaw,
                pockets=pockets,
                physics_areas=spec.physics_areas,
            )
    return spec


def balls_from_frame(frame: dict) -> List[Ball]:
    out: List[Ball] = []
    for item in frame.get("balls", []):
        spin = item.get("spin", [0.0, 0.0, 0.0])
        r = float(item.get("r", 0.0))
        out.append(
            Ball(
                number=int(item["n"]),
                pos=Vec2(float(item["x"]), float(item["y"])),
                vel=Vec2(float(item.get("vx", 0.0)), float(item.get("vy", 0.0))),
                classification=int(item.get("cls", 0)),
                on_table=int(item.get("st", 1)) == 1,
                radius=r if 2.0 <= r <= 6.0 else None,
                spin_x=float(spin[0]) if len(spin) >= 3 else 0.0,
                spin_y=float(spin[1]) if len(spin) >= 3 else 0.0,
                spin_z=float(spin[2]) if len(spin) >= 3 else 0.0,
            )
        )
    return out


def max_ball_speed(balls: List[Ball]) -> float:
    return max((b.vel.norm() for b in balls if b.on_table), default=0.0)


def analyze_jsonl(path: Path) -> int:
    if not path.is_file():
        print(f"[ERR] File not found: {path}", file=sys.stderr)
        return 1

    frames = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            frames.append(json.loads(line))
        except json.JSONDecodeError:
            continue

    print(f"[INFO] Loaded {len(frames)} frame(s) from {path}")
    if not frames:
        return 1

    # 1. Run plan_best_shots on first stationary frame
    stationary_idx: Optional[int] = None
    for idx, fr in enumerate(frames):
        bs = balls_from_frame(fr)
        if bs and max_ball_speed(bs) < 0.5:
            stationary_idx = idx
            break

    if stationary_idx is not None:
        fr = frames[stationary_idx]
        spec = table_spec_from_frame(fr)
        bs = balls_from_frame(fr)
        targets = [b.number for b in bs if b.on_table and 1 <= b.number <= 7] or [
            b.number for b in bs if b.on_table and b.number != 0
        ]
        t0 = time.perf_counter()
        shots = plan_best_shots(bs, legal_targets=targets, table=spec, top_k=3)
        dt_ms = (time.perf_counter() - t0) * 1000.0
        print(
            f"[PLAN] Frame #{stationary_idx} (props={fr.get('tablePropsClass', '?')}, "
            f"balls={len(bs)}, {dt_ms:.2f} ms): {len(shots)} verified candidate(s)"
        )
        for rank, s in enumerate(shots, 1):
            print(
                f"       #{rank}: ball {s.target_ball} -> pocket {s.pocket_index} ({s.shot_type}) "
                f"angle={math.degrees(s.aim_angle_rad):.2f} deg power={s.power_norm:.2f} score={s.score:.1f}"
            )

    # 2. Detect shot transitions: stationary -> moving -> settled
    comparisons = 0
    i = 0
    while i < len(frames) - 2:
        b_pre = balls_from_frame(frames[i])
        b_mov = balls_from_frame(frames[i + 1])
        if max_ball_speed(b_pre) < 0.5 and max_ball_speed(b_mov) > 5.0:
            cue_mov = next((b for b in b_mov if b.number == 0 and b.on_table), None)
            if cue_mov is not None and cue_mov.vel.norm() > 5.0:
                j = i + 2
                while j < len(frames) - 1 and max_ball_speed(balls_from_frame(frames[j])) >= 0.5:
                    j += 1
                b_post = balls_from_frame(frames[j])
                if max_ball_speed(b_post) < 0.5:
                    spec = table_spec_from_frame(frames[i])
                    ang = math.atan2(cue_mov.vel.y, cue_mov.vel.x)
                    spd = cue_mov.vel.norm()
                    # Continue from the exact captured live velocities & 3D spins of ALL moving balls
                    sim = simulate_shot(b_mov, ang, 0.0, spec, use_3d_spin=True, preserve_initial_vel=True, max_time=15.0)
                    pred_by_num = {b.number: b for b in sim.final_balls}
                    errs = []
                    for ob in b_post:
                        pb = pred_by_num.get(ob.number)
                        if pb is not None and ob.on_table and pb.on_table:
                            errs.append((ob.pos - pb.pos).norm())
                    mean_err = sum(errs) / len(errs) if errs else 0.0
                    max_err = max(errs) if errs else 0.0
                    n_mov = sum(1 for b in b_mov if b.on_table and b.vel.norm() > 0.5)
                    print(
                        f"[SHOT #{comparisons + 1}] frames {i}->{i + 1}->{j} ({n_mov} moving): "
                        f"v0={spd:.1f} cm/s ang={math.degrees(ang):.2f} deg | "
                        f"compared {len(errs)} balls: mean_err={mean_err:.2f} cm, max_err={max_err:.2f} cm"
                    )
                    comparisons += 1
                    i = j
                    continue
        i += 1

    if comparisons == 0:
        print("[INFO] No complete stationary->moving->settled shot transition found in this capture.")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Verify live captured frames against smarter_aim.")
    ap.add_argument("jsonl", type=Path, help="Path to live_frames.jsonl")
    args = ap.parse_args()
    return analyze_jsonl(args.jsonl)


if __name__ == "__main__":
    raise SystemExit(main())
