"""Fast calibrated billiard shot planner using native `canBallReachPoint` + physics verification.

Pipeline designed for real-time low-latency in-game advice (< 20 ms even on a full 16-ball table):
1. Geometric screening across all legal targets x 6 native pocket aim points (direct + 1-cushion
   banks) via `can_ball_reach_point` (`Table->canBallReachPoint:point:excludedBalls:`).
2. Analytic kinematic power estimation using calibrated constants (`a_roll = 10.878 cm/s^2`,
   `e_ball = 1.0`, `e_cushion = 0.804`, `v in [35.0, 685.0] cm/s`).
3. Physics verification (`simulate_shot`) only on top-ranked geometric candidates, rejecting
   cue-ball scratches and early 8-ball fouls while scoring cut angle, distance, and next-ball leave.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
from typing import List, Optional, Sequence, Tuple

from physics import (
    Ball,
    SimResult,
    TableSpec,
    Vec2,
    can_ball_reach_point,
    simulate_shot,
)


@dataclass
class ShotCandidate:
    target_ball: int
    pocket_index: int
    shot_type: str  # "direct" or "bank_<cushion>"
    aim_angle_rad: float
    power_norm: float
    cut_angle_deg: float
    score: float
    scratched: bool
    potted_balls: List[int]
    next_ball_dist: Optional[float]
    sim: SimResult


def _mirror_point_across_cushion(p: Vec2, cushion: str, table: TableSpec) -> Vec2:
    """Mirror `p` across a cushion with compensation for native `BallCushionImpulse` ratio (`0.84 / e_cushion`)."""
    max_x = table.half_w - table.ball_radius
    max_y = table.half_h - table.ball_radius
    # Under native BallCushionImpulse (0x02cbd304), steep/moderate zero-spin hits retain ~0.84*vt
    # and -e_cushion*vn, widening the rebound angle by ~0.84 / e_cushion (~1.0448).
    stretch = 0.84 / max(0.2, table.restitution_cushion)
    if cushion == "top":
        return Vec2(p.x, max_y + (max_y - p.y) * stretch)
    if cushion == "bottom":
        return Vec2(p.x, -max_y - (p.y + max_y) * stretch)
    if cushion == "left":
        return Vec2(-max_x - (p.x + max_x) * stretch, p.y)
    if cushion == "right":
        return Vec2(max_x + (max_x - p.x) * stretch, p.y)
    raise ValueError(f"unknown cushion: {cushion}")


def _bank_bounce_point(origin: Vec2, mirrored: Vec2, cushion: str, table: TableSpec) -> Optional[Vec2]:
    """Compute rail impact point for a 1-cushion bank and reject hits inside pocket mouths."""
    max_x = table.half_w - table.ball_radius
    max_y = table.half_h - table.ball_radius
    dx = mirrored.x - origin.x
    dy = mirrored.y - origin.y

    if cushion == "top":
        if dy <= 1e-6:
            return None
        t = (max_y - origin.y) / dy
        if not (0.05 < t < 0.95):
            return None
        bx = origin.x + dx * t
        if abs(bx) < table.side_jaw or abs(bx) > table.half_w - table.corner_jaw:
            return None
        return Vec2(bx, max_y)
    if cushion == "bottom":
        if dy >= -1e-6:
            return None
        t = (-max_y - origin.y) / dy
        if not (0.05 < t < 0.95):
            return None
        bx = origin.x + dx * t
        if abs(bx) < table.side_jaw or abs(bx) > table.half_w - table.corner_jaw:
            return None
        return Vec2(bx, -max_y)
    if cushion == "right":
        if dx <= 1e-6:
            return None
        t = (max_x - origin.x) / dx
        if not (0.05 < t < 0.95):
            return None
        by = origin.y + dy * t
        if abs(by) > table.half_h - table.corner_jaw:
            return None
        return Vec2(max_x, by)
    if cushion == "left":
        if dx >= -1e-6:
            return None
        t = (-max_x - origin.x) / dx
        if not (0.05 < t < 0.95):
            return None
        by = origin.y + dy * t
        if abs(by) > table.half_h - table.corner_jaw:
            return None
        return Vec2(-max_x, by)
    return None


def _recommend_power(
    cue_to_ghost: float,
    obj_to_pocket: float,
    cos_cut: float,
    table: TableSpec,
    is_bank: bool = False,
    pocket_entry_speed: float = 28.0,
) -> float:
    """Estimate normalized shot power `(0.05..0.96)` from exact calibrated kinematics."""
    a_roll = table.rolling_friction
    # Extra travel energy needed to compensate for cushion restitution (~0.804) on banks
    eff_obj_dist = obj_to_pocket / (table.restitution_cushion ** 2) if is_bank else obj_to_pocket
    v_obj_req = math.sqrt(pocket_entry_speed * pocket_entry_speed + 2.0 * a_roll * eff_obj_dist)
    v_impact = v_obj_req / max(0.22, cos_cut * 0.5 * (1.0 + table.restitution_ball))
    v_launch = math.sqrt(v_impact * v_impact + 2.0 * a_roll * cue_to_ghost)
    return max(0.05, min(0.96, table.power_from_speed(v_launch)))


@dataclass
class _GeoCandidate:
    heuristic: float
    target: Ball
    pocket_idx: int
    shot_type: str
    aim_angle: float
    cut_deg: float
    cos_cut: float
    cue_dist: float
    obj_dist: float
    base_power: float


def _screen_geometry(
    balls: Sequence[Ball],
    cue: Ball,
    target: Ball,
    pocket_idx: int,
    aim_target_pos: Vec2,
    shot_type: str,
    table: TableSpec,
    bounce_pt: Optional[Vec2] = None,
    pocket_aim: Optional[Vec2] = None,
) -> Optional[_GeoCandidate]:
    obj_to_aim = aim_target_pos - target.pos
    obj_dist = obj_to_aim.norm()
    if obj_dist < 1e-6:
        return None
    obj_dir = obj_to_aim * (1.0 / obj_dist)
    ghost = target.pos - obj_dir * (2.0 * table.ball_radius)
    if not table.in_playable_bounds(ghost):
        return None

    cue_to_ghost = ghost - cue.pos
    cue_dist = cue_to_ghost.norm()
    if cue_dist < 1e-6:
        return None
    cue_dir = cue_to_ghost * (1.0 / cue_dist)

    cos_cut = cue_dir.dot(obj_dir)
    if cos_cut <= 0.18:  # > ~79.6 deg cut is physically impractical
        return None

    # Fast native-equivalent visibility filter (`Table->canBallReachPoint`)
    if not can_ball_reach_point(cue, ghost, (cue.number, target.number), balls, table):
        return None
    if shot_type == "direct":
        if not can_ball_reach_point(target, aim_target_pos, (cue.number, target.number), balls, table):
            return None
    elif bounce_pt is not None:
        if not can_ball_reach_point(target, bounce_pt, (cue.number, target.number), balls, table):
            return None
        if pocket_aim is not None:
            virtual_bounce = Ball(target.number, bounce_pt, radius=target.eff_radius(table))
            if not can_ball_reach_point(virtual_bounce, pocket_aim, (cue.number, target.number), balls, table):
                return None

    aim_angle = math.atan2(cue_dir.y, cue_dir.x)
    cut_deg = math.degrees(math.acos(max(-1.0, min(1.0, cos_cut))))
    is_bank = shot_type != "direct"
    base_power = _recommend_power(cue_dist, obj_dist, cos_cut, table, is_bank=is_bank)
    bank_penalty = 0.0 if not is_bank else 22.0
    heuristic = 60.0 * cos_cut - 0.08 * (cue_dist + obj_dist) - bank_penalty

    return _GeoCandidate(
        heuristic=heuristic,
        target=target,
        pocket_idx=pocket_idx,
        shot_type=shot_type,
        aim_angle=aim_angle,
        cut_deg=cut_deg,
        cos_cut=cos_cut,
        cue_dist=cue_dist,
        obj_dist=obj_dist,
        base_power=base_power,
    )


def _verify_candidate(
    balls: Sequence[Ball],
    geo: _GeoCandidate,
    legal_targets: Sequence[int],
    table: TableSpec,
    record_paths: bool = False,
) -> Optional[ShotCandidate]:
    # Try calibrated kinematic power first; only probe secondary power/angle offsets if needed
    # (for banks, include tiny angle offsets to account for BallCushionImpulse tangential slip).
    trials: List[Tuple[float, float]] = [(0.0, 1.0), (0.0, 1.22)]
    if geo.shot_type != "direct":
        trials.extend([(-0.03, 1.12), (0.03, 1.12)])

    best: Optional[ShotCandidate] = None
    for d_ang, p_scale in trials:
        ang = geo.aim_angle + d_ang
        pwr = max(0.05, min(0.96, geo.base_power * p_scale))
        sim = simulate_shot(
            balls,
            ang,
            pwr,
            table,
            track_target_number=geo.target.number,
            record_paths=record_paths,
            abort_on_foul_target=geo.target.number,
        )
        if sim.first_hit_ball != geo.target.number:
            continue
        if geo.target.number not in sim.potted_balls:
            continue
        if sim.scratched:
            continue
        if 8 in sim.potted_balls and geo.target.number != 8:
            continue

        final_cue = next((b for b in sim.final_balls if b.number == 0 and b.on_table), None)
        next_dist: Optional[float] = None
        if final_cue is not None:
            rem = [
                b for b in sim.final_balls
                if b.on_table and b.number in legal_targets and b.number != geo.target.number
            ]
            if rem:
                next_dist = min((final_cue.pos - b.pos).norm() for b in rem)

        bank_penalty = 0.0 if geo.shot_type == "direct" else 22.0
        leave_bonus = max(0.0, 20.0 - 0.12 * next_dist) if next_dist is not None else 10.0
        own_extra = sum(1 for n in sim.potted_balls if n != geo.target.number and n in legal_targets)
        opp_extra = sum(1 for n in sim.potted_balls if n not in legal_targets)
        score = (
            60.0 * geo.cos_cut
            - 0.08 * (geo.cue_dist + geo.obj_dist)
            + leave_bonus
            - bank_penalty
            + 5.0 * own_extra
            - 8.0 * opp_extra
        )
        cand = ShotCandidate(
            target_ball=geo.target.number,
            pocket_index=geo.pocket_idx,
            shot_type=geo.shot_type,
            aim_angle_rad=ang,
            power_norm=pwr,
            cut_angle_deg=geo.cut_deg,
            score=score,
            scratched=sim.scratched,
            potted_balls=sim.potted_balls,
            next_ball_dist=next_dist,
            sim=sim,
        )
        if best is None or cand.score > best.score:
            best = cand
        # Fast exit once a clean pot is verified
        break

    return best


def plan_best_shots(
    balls: Sequence[Ball],
    legal_targets: Sequence[int],
    table: TableSpec = TableSpec(),
    include_banks: bool = True,
    top_k: int = 5,
    max_direct_sims: int = 8,
    max_bank_sims: int = 5,
    record_paths: bool = False,
) -> List[ShotCandidate]:
    """Return top-`top_k` calibrated, physics-verified shot candidates in low-millisecond time."""
    cue = next((b for b in balls if b.number == 0 and b.on_table), None)
    if cue is None:
        return []

    aim_pockets = table.pocket_aim_points
    direct_geos: List[_GeoCandidate] = []

    for b in balls:
        if not b.on_table or b.number not in legal_targets:
            continue
        for p_idx, pk_aim in enumerate(aim_pockets):
            g = _screen_geometry(balls, cue, b, p_idx, pk_aim, "direct", table)
            if g is not None:
                direct_geos.append(g)

    direct_geos.sort(key=lambda g: g.heuristic, reverse=True)

    verified: List[ShotCandidate] = []
    for g in direct_geos[:max_direct_sims]:
        cand = _verify_candidate(balls, g, legal_targets, table, record_paths=record_paths)
        if cand is not None:
            verified.append(cand)
            if len(verified) >= top_k:
                break

    # Only spend time screening & simulating 1-cushion banks if fewer than 2 strong direct shots exist
    if include_banks and len(verified) < min(top_k, 2):
        bank_geos: List[_GeoCandidate] = []
        for b in balls:
            if not b.on_table or b.number not in legal_targets:
                continue
            for p_idx, pk_aim in enumerate(aim_pockets):
                for cushion in ("top", "bottom", "left", "right"):
                    mirrored = _mirror_point_across_cushion(pk_aim, cushion, table)
                    bounce = _bank_bounce_point(b.pos, mirrored, cushion, table)
                    if bounce is None:
                        continue
                    g = _screen_geometry(
                        balls,
                        cue,
                        b,
                        p_idx,
                        mirrored,
                        f"bank_{cushion}",
                        table,
                        bounce_pt=bounce,
                        pocket_aim=pk_aim,
                    )
                    if g is not None:
                        bank_geos.append(g)
        bank_geos.sort(key=lambda g: g.heuristic, reverse=True)
        for g in bank_geos[:max_bank_sims]:
            cand = _verify_candidate(balls, g, legal_targets, table, record_paths=record_paths)
            if cand is not None:
                verified.append(cand)
                if len(verified) >= top_k:
                    break

    verified.sort(key=lambda c: c.score, reverse=True)
    return verified[:top_k]
