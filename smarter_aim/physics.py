"""2D billiard physics engine calibrated 1:1 against native `libgame_dump.so` ARM64 IMPs.

Coordinate system (standard 2D table space, matching `CGPoint` / `MCPoint{double x, double y}`):
- Origin `(0, 0)` at table center; `+x` right (length 254.0), `+y` up (width 127.0).
- Angles in radians (`atan2(dy, dx)` for velocities; `atan2(dx, dy)` internally in `canBallReachPoint`).
- All default constants are extracted directly from `lib/libgame_dump.so` and verified
  by ARM64 Unicorn emulation in `smarter_aim/calibrate.py` (see `CALIBRATION.md`).

Native method equivalents in `lib/libgame_dump.so`:
- `can_ball_reach_point` <-> `Table->canBallReachPoint:point:excludedBalls:` (RVA 0x036bff3c)
- `can_ball_hit_ball`    <-> `Table->canBallHitBall:ballB:` (RVA 0x036c0240)
- `find_best_fit`        <-> `Table->findBestFit:obeyRespotBounds:checkIfOtherBallsAreInPlay:` (RVA 0x036bf014)
- `is_legal_spot`        <-> `Table->isLegalSpot:point:considerTableBounds:considerRespotBounds:` (RVA 0x036bead0)
- `ball_ball_impulse`    <-> `BallBallImpulse` (RVA 0x02cbd058)
- `ball_cushion_impulse` <-> `BallCushionImpulse` (RVA 0x02cbd304)
"""
from __future__ import annotations

from dataclasses import dataclass, field
import math
from typing import Iterable, List, Optional, Sequence, Set, Tuple


_SQRT2_HALF = math.sin(math.pi / 4.0)  # sin(pi/4) used by TenByFiveTableProperties->init (0x036de140)


@dataclass(frozen=True)
class Vec2:
    x: float
    y: float

    def __add__(self, o: "Vec2") -> "Vec2":
        return Vec2(self.x + o.x, self.y + o.y)

    def __sub__(self, o: "Vec2") -> "Vec2":
        return Vec2(self.x - o.x, self.y - o.y)

    def __mul__(self, s: float) -> "Vec2":
        return Vec2(self.x * s, self.y * s)

    def dot(self, o: "Vec2") -> float:
        return self.x * o.x + self.y * o.y

    def norm_sq(self) -> float:
        return self.x * self.x + self.y * self.y

    def norm(self) -> float:
        return math.hypot(self.x, self.y)

    def normalized(self) -> "Vec2":
        n = self.norm()
        return Vec2(self.x / n, self.y / n) if n > 1e-12 else Vec2(0.0, 0.0)


@dataclass
class Ball:
    number: int
    pos: Vec2
    vel: Vec2 = field(default_factory=lambda: Vec2(0.0, 0.0))
    classification: int = 0  # 0=cue, 1=solid, 2=stripe, 3=8-ball
    on_table: bool = True    # Ball->state (+0xac) == 1
    radius: Optional[float] = None  # defaults to TableSpec.ball_radius when None
    spin_z: float = 0.0      # sidespin / English component (rad/s) for BallCushionImpulse
    spin_x: float = 0.0      # horizontal angular velocity around +x (rad/s)
    spin_y: float = 0.0      # horizontal angular velocity around +y (rad/s)

    def eff_radius(self, table: "TableSpec") -> float:
        return table.ball_radius if self.radius is None else self.radius

    def clone(self) -> "Ball":
        return Ball(
            self.number,
            self.pos,
            self.vel,
            self.classification,
            self.on_table,
            self.radius,
            self.spin_z,
            self.spin_x,
            self.spin_y,
        )


@dataclass(frozen=True)
class FrictionSpec:
    """1:1 mirror of native `FrictionProperties` (`0x02e46a8c`, `.bss` `0x4e7fb98/0x4e7fc50/0x4e7fc58`)."""
    mu_slide: float = 0.2
    mu_roll: float = 0.0111
    mu_spin: float = 0.025
    gravity: float = 980.0

    @property
    def time_of_equilibrium_factor(self) -> float:
        # [0x4e7fc58] / (mu_slide * g) where [0x4e7fc58] = 2/7
        denom = self.mu_slide * self.gravity
        return (2.0 / 7.0) / denom if denom > 1e-12 else 0.0

    @property
    def velocity_reduction_sliding(self) -> float:
        # g * mu_slide (196.0 cm/s^2)
        return self.gravity * self.mu_slide

    @property
    def velocity_reduction_rolling(self) -> float:
        # g * mu_roll (10.878 cm/s^2)
        return self.gravity * self.mu_roll

    @property
    def delta_spin_factor(self) -> float:
        # g * (mu_spin / 2.5) where [0x4e7fc50] = 2.5
        return self.gravity * (self.mu_spin / 2.5)


@dataclass(frozen=True)
class RectangularPhysicsArea:
    """Mirror of `RectangularPhysicsArea` created by `CustomPhysicsLoader.mm`."""
    name: str
    x_min: float
    y_min: float
    x_max: float
    y_max: float
    friction: FrictionSpec
    priority: int = 0

    def contains(self, x: float, y: float) -> bool:
        return self.x_min <= x <= self.x_max and self.y_min <= y <= self.y_max


@dataclass(frozen=True)
class CircularPhysicsArea:
    """Mirror of `CircularPhysicsArea` created by `CustomPhysicsLoader.mm`."""
    name: str
    cx: float
    cy: float
    radius: float
    friction: FrictionSpec
    priority: int = 0

    def contains(self, x: float, y: float) -> bool:
        dx = x - self.cx
        dy = y - self.cy
        return dx * dx + dy * dy <= self.radius * self.radius


PhysicsArea = RectangularPhysicsArea | CircularPhysicsArea


@dataclass(frozen=True)
class CueSpinInput:
    """Normalized cue-tip offset & cue elevation for 3D spin / swerve shots.

    - `top_back`: in `[-1.0, +1.0]` (`+1.0` = max topspin/follow, `-1.0` = max backspin/draw).
    - `side`: in `[-1.0, +1.0]` (`+1.0` = right English, `-1.0` = left English).
    - `elevation_rad`: cue butt elevation in `[0.0, pi/3]` (non-zero with `side` induces swerve).
    - `spin_scale`: cue spin stat multiplier (1.0 = standard cue; scales with `CUE_PROPERTIES_SPIN`).
    """
    top_back: float = 0.0
    side: float = 0.0
    elevation_rad: float = 0.0
    spin_scale: float = 1.0


def apply_cue_spin_to_ball(
    speed: float,
    angle_rad: float,
    spin_input: CueSpinInput,
    ball_radius: float,
) -> Tuple[float, float, float]:
    """Convert normalized tip offset + elevation into initial `(spin_x, spin_y, spin_z)` (rad/s).

    Pure rolling corresponds to `v_roll = (R * spin_y, -R * spin_x) == (vx, vy)`, i.e.:
      `spin_x_roll = -vy / R`, `spin_y_roll = +vx / R`.
    Topspin adds forward angular velocity beyond natural roll; backspin reverses it;
    elevated side-spin tilts the spin axis into the horizontal plane to produce swerve.
    """
    r = max(1e-6, ball_radius)
    ux = math.cos(angle_rad)
    uy = math.sin(angle_rad)
    tb = max(-1.0, min(1.0, spin_input.top_back))
    sd = max(-1.0, min(1.0, spin_input.side))
    elev = max(0.0, min(math.pi / 3.0, spin_input.elevation_rad))
    scale = max(0.0, spin_input.spin_scale)

    # Base horizontal spin along the shot direction:
    # tb = 0 -> sliding stun shot (0 spin); tb > 0 -> overspin (follow); tb < 0 -> backspin (draw)
    # Factor 2.5 * (offset / R) from solid-sphere cue-ball impact mechanics (capped at ~0.7*R tip offset).
    w_long = (tb * 0.7 * 2.5 * scale) * (speed / r)
    w_side_total = (sd * 0.7 * 2.5 * scale) * (speed / r)

    # Elevation splits side-spin into vertical English (cos) and horizontal swerve axis (sin)
    spin_z = w_side_total * math.cos(elev)
    w_swerve = w_side_total * math.sin(elev)

    # Live-verified sign convention from dumps/live_frames.jsonl (f190 pure rolling):
    #   r * spin_x = +vy,  r * spin_y = -vx  (i.e. +z into table)
    # Forward topspin along (ux, uy) has spin vector (+uy, -ux) * w_long;
    # swerve spin axis lies along (-ux, -uy) * w_swerve.
    spin_x = uy * w_long - ux * w_swerve
    spin_y = -ux * w_long - uy * w_swerve
    return spin_x, spin_y, spin_z


class CustomPhysicsLoader:
    """Loader for server-pushed special-table physics overrides (`CustomPhysicsLoader.mm`).

    Supports rectangular and circular `PhysicsArea` friction patches (e.g. `patches_default_rolling`,
    ice/slow/fast event zones) as well as table-level geometry/restitution overrides.
    """

    @staticmethod
    def from_dict(cfg: dict, base: Optional["TableSpec"] = None) -> "TableSpec":
        spec = TableSpec() if base is None else base
        areas: List[PhysicsArea] = list(spec.physics_areas)

        default_mu_slide = float(cfg.get("sliding_friction", spec.mu_slide))
        default_mu_roll = float(cfg.get("rolling_friction_mu", spec.mu_roll))
        default_mu_spin = float(cfg.get("spinning_friction", spec.mu_spin))
        gravity = float(cfg.get("gravity", spec.gravity))

        raw_areas = cfg.get("physics_areas") or cfg.get("patches") or []
        for idx, item in enumerate(raw_areas):
            shape = str(item.get("shape", item.get("type", "rect"))).lower()
            name = str(item.get("name", f"area_{idx}"))
            prio = int(item.get("priority", idx))
            f_spec = FrictionSpec(
                mu_slide=float(item.get("mu_slide", item.get("sliding_friction", default_mu_slide))),
                mu_roll=float(item.get("mu_roll", item.get("rolling_friction", default_mu_roll))),
                mu_spin=float(item.get("mu_spin", item.get("spinning_friction", default_mu_spin))),
                gravity=gravity,
            )
            if shape in ("circle", "circular"):
                areas.append(
                    CircularPhysicsArea(
                        name=name,
                        cx=float(item.get("cx", item.get("x", 0.0))),
                        cy=float(item.get("cy", item.get("y", 0.0))),
                        radius=float(item.get("radius", item.get("r", 20.0))),
                        friction=f_spec,
                        priority=prio,
                    )
                )
            else:
                if "x_min" in item and "x_max" in item:
                    x0, x1 = float(item["x_min"]), float(item["x_max"])
                    y0, y1 = float(item["y_min"]), float(item["y_max"])
                else:
                    cx = float(item.get("x", 0.0))
                    cy = float(item.get("y", 0.0))
                    w = float(item.get("width", 40.0))
                    h = float(item.get("height", 40.0))
                    x0, x1 = cx - 0.5 * w, cx + 0.5 * w
                    y0, y1 = cy - 0.5 * h, cy + 0.5 * h
                areas.append(
                    RectangularPhysicsArea(
                        name=name,
                        x_min=min(x0, x1),
                        y_min=min(y0, y1),
                        x_max=max(x0, x1),
                        y_max=max(y0, y1),
                        friction=f_spec,
                        priority=prio,
                    )
                )

        areas.sort(key=lambda a: a.priority, reverse=True)
        return TableSpec(
            half_w=float(cfg.get("half_w", spec.half_w)),
            half_h=float(cfg.get("half_h", spec.half_h)),
            ball_radius=float(cfg.get("ball_radius", spec.ball_radius)),
            pocket_radius=float(cfg.get("pocket_radius", spec.pocket_radius)),
            corner_jaw=float(cfg.get("corner_jaw", spec.corner_jaw)),
            side_jaw=float(cfg.get("side_jaw", spec.side_jaw)),
            restitution_ball=float(cfg.get("restitution_ball", spec.restitution_ball)),
            restitution_cushion=float(cfg.get("restitution_cushion", spec.restitution_cushion)),
            cushion_spin_ratio=float(cfg.get("cushion_spin_ratio", spec.cushion_spin_ratio)),
            gravity=gravity,
            mu_slide=default_mu_slide,
            mu_roll=default_mu_roll,
            mu_spin=default_mu_spin,
            rolling_friction=gravity * default_mu_roll,
            min_speed=float(cfg.get("min_speed", spec.min_speed)),
            max_speed=float(cfg.get("max_speed", spec.max_speed)),
            best_fit_tolerance=float(cfg.get("best_fit_tolerance", spec.best_fit_tolerance)),
            clearance_margin=float(cfg.get("clearance_margin", spec.clearance_margin)),
            physics_hz=float(cfg.get("physics_hz", spec.physics_hz)),
            pockets=spec.pockets,
            physics_areas=tuple(areas),
        )


@dataclass(frozen=True)
class TableSpec:
    # Table geometry: TenByFiveTableProperties (RVA 0x036de5ac, 0x036de5bc, 0x036de59c, 0x036dd6a0)
    half_w: float = 127.0             # length = 254.0 cm (0x4f33d90)
    half_h: float = 63.5              # width  = 127.0 cm (0x4f33d88)
    ball_radius: float = 3.800475     # 2.8575 * 1.33 cm (BallProperties 0x0297b1c0 / 0x0297ca30)
    pocket_radius: float = 8.0        # getPocketRadius (0x036de59c -> 0x4f33d98)
    corner_jaw: float = 10.0          # getPocketShapeCorner opening (0x036dd714..0x036dd8c4)
    side_jaw: float = 7.8             # getPocketShapeSide half-opening (0x036ddac0..0x036ddd0c)

    # Collision & friction: FrictionProperties (0x02e46a8c, 0x02e47188), BallBallImpulse (0x02cbd058),
    # BallCushionImpulse (0x02cbd304 -> 0x02e46c5c / 0x02e46c04)
    restitution_ball: float = 1.0     # exact equal-mass elastic impulse (0x02cbd244..0x02cbd2c8)
    restitution_cushion: float = 0.804  # 0x4e7fba0 / 0x4f30a58
    cushion_spin_ratio: float = 0.54  # 0x4e7fbb0 / 0x4f30a68
    gravity: float = 980.0            # 0x4f30a50 / 0x4e7fb98 (cm/s^2)
    mu_roll: float = 0.0111           # 0x02e47188 -> a_roll = 10.878 cm/s^2
    mu_slide: float = 0.2             # 0x02e47188 -> a_slide = 196.0 cm/s^2
    mu_spin: float = 0.025            # 0x02e47188
    rolling_friction: float = 10.878  # gravity * mu_roll = 980.0 * 0.0111 cm/s^2

    # Shot velocity bounds: CUE_PROPERTIES_MAX_POWER (0x0336aa44..0x0336abbc), 0x4f30a60 / 0x4f30a70
    min_speed: float = 35.0           # cm/s
    max_speed: float = 685.0          # cm/s

    # Geometry tolerances: Table->getBestFitTolerance (0x036bf788 -> 0x4f30b00), Table->canBallReachPoint (0x036bff3c)
    best_fit_tolerance: float = 1e-11
    clearance_margin: float = 0.0
    physics_hz: float = 120.0         # 0x4f30af8

    # Exact native pocket centers from TenByFiveTableProperties->init (0x036ddf98..0x036de12c)
    # Order matches native vector indices 0..5 (BL, BM, BR, TR, TM, TL).
    pockets: Tuple[Vec2, ...] = (
        Vec2(-130.8, -67.3),  # 0: bottom-left
        Vec2(0.0, -72.0),     # 1: bottom-middle
        Vec2(130.8, -67.3),   # 2: bottom-right
        Vec2(130.8, 67.3),    # 3: top-right
        Vec2(0.0, 72.0),      # 4: top-middle
        Vec2(-130.8, 67.3),   # 5: top-left
    )
    physics_areas: Tuple[PhysicsArea, ...] = ()

    @property
    def default_friction(self) -> FrictionSpec:
        return FrictionSpec(
            mu_slide=self.mu_slide,
            mu_roll=self.mu_roll,
            mu_spin=self.mu_spin,
            gravity=self.gravity,
        )

    def friction_at(self, x: float, y: float) -> FrictionSpec:
        for area in self.physics_areas:
            if area.contains(x, y):
                return area.friction
        return self.default_friction

    @classmethod
    def narrow(cls) -> "TableSpec":
        """Preset matching `TenByFiveNarrowTableProperties` (RVA 0x036df308 / 0x036df318)."""
        return cls(
            half_w=127.0,
            half_h=62.0,
            corner_jaw=7.0,
            side_jaw=5.8,
            pockets=(
                Vec2(-130.8, -65.8),
                Vec2(0.0, -70.5),
                Vec2(130.8, -65.8),
                Vec2(130.8, 65.8),
                Vec2(0.0, 70.5),
                Vec2(-130.8, 65.8),
            ),
        )

    @property
    def pocket_aim_points(self) -> Tuple[Vec2, ...]:
        """Exact pocket aim points from `TenByFiveTableProperties->init` (`0x036de140..0x036de208`)."""
        d_corner = _SQRT2_HALF * self.pocket_radius
        d_side = self.pocket_radius
        p = self.pockets
        return (
            Vec2(p[0].x + d_corner, p[0].y + d_corner),
            Vec2(p[1].x, p[1].y + d_side),
            Vec2(p[2].x - d_corner, p[2].y + d_corner),
            Vec2(p[3].x - d_corner, p[3].y - d_corner),
            Vec2(p[4].x, p[4].y - d_side),
            Vec2(p[5].x + d_corner, p[5].y - d_corner),
        )

    @property
    def table_bounds(self) -> Tuple[float, float, float, float]:
        """`(origin_x, origin_y, width, height)` matching `Table->tableBounds` (`+0x5d0`)."""
        return (-self.half_w, -self.half_h, 2.0 * self.half_w, 2.0 * self.half_h)

    @property
    def kitchen_respot_bounds(self) -> Tuple[float, float, float, float]:
        """Behind-the-head-string kitchen rect (`x <= -63.5`), matching `getHeadSpot` (`0x4f33dc0`)."""
        return (-self.half_w, -self.half_h, self.half_w * 0.5, 2.0 * self.half_h)

    def in_playable_bounds(self, p: Vec2, margin: Optional[float] = None) -> bool:
        m = self.ball_radius if margin is None else margin
        return (-self.half_w + m <= p.x <= self.half_w - m) and (
            -self.half_h + m <= p.y <= self.half_h - m
        )

    def speed_from_power(self, power_norm: float) -> float:
        p = max(0.0, min(1.0, power_norm))
        return self.min_speed + p * (self.max_speed - self.min_speed)

    def power_from_speed(self, speed: float) -> float:
        span = max(1e-6, self.max_speed - self.min_speed)
        return max(0.0, min(1.0, (speed - self.min_speed) / span))


def _rotate2d(vx: float, vy: float, angle: float) -> Tuple[float, float]:
    """Mirror `0x02d18b18`: standard 2D CCW rotation `(x*cos - y*sin, x*sin + y*cos)`."""
    s = math.sin(angle)
    c = math.cos(angle)
    return (vx * c - vy * s, vx * s + vy * c)


def is_ball_overlapping_any_pocket(
    pos: Vec2,
    ball_radius: float,
    table: TableSpec,
    ball_on_table: bool = True,
) -> bool:
    """Mirror `Table->isBallOverlappingAnyPocket:position:` (RVA `0x036bee28`)."""
    if not ball_on_table:
        return False
    thresh_sq = (table.pocket_radius + ball_radius) ** 2
    px, py = pos.x, pos.y
    for pk in table.pockets:
        dx = pk.x - px
        dy = pk.y - py
        if dx * dx + dy * dy <= thresh_sq:
            return True
    return False


def is_legal_spot(
    pos: Vec2,
    ball_radius: float,
    all_balls: Sequence[Ball],
    table: TableSpec,
    excluded_numbers: Iterable[int] = (),
    consider_table_bounds: bool = True,
    consider_respot_bounds: bool = False,
    respot_bounds: Optional[Tuple[float, float, float, float]] = None,
    ball_on_table: bool = True,
) -> bool:
    """Mirror `Table->isLegalSpot:point:considerTableBounds:considerRespotBounds:` (RVA `0x036bead0`)."""
    px, py = pos.x, pos.y
    r = ball_radius

    if consider_respot_bounds:
        rx, ry, rw, rh = table.kitchen_respot_bounds if respot_bounds is None else respot_bounds
        if px < rx + r or px > rx + rw - r or py < ry + r or py > ry + rh - r:
            return False

    if consider_table_bounds:
        tx, ty, tw, th = table.table_bounds
        if px < tx + r or px > tx + tw - r or py < ty + r or py > ty + th - r:
            return is_ball_overlapping_any_pocket(pos, r, table, ball_on_table=ball_on_table)

    excluded = set(excluded_numbers)
    for other in all_balls:
        if not other.on_table or other.number in excluded:
            continue
        dx = px - other.pos.x
        dy = py - other.pos.y
        r_sum = r + other.eff_radius(table)
        if dx * dx + dy * dy <= r_sum * r_sum:
            return False
    return True


def can_ball_reach_point(
    ball: Ball,
    target: Vec2,
    excluded_numbers: Iterable[int],
    all_balls: Sequence[Ball],
    table: TableSpec,
    clearance_margin: Optional[float] = None,
) -> bool:
    """Mirror `Table->canBallReachPoint:point:excludedBalls:` (RVA `0x036bff3c`) 1:1.

    Rotates `(other.pos - ball.pos)` by `theta = atan2(target.x - ball.x, target.y - ball.y)`
    so `+y` aligns with the shot vector, then rejects iff any active non-excluded ball satisfies:
        `|perp| < r_ball + r_other + clearance_margin`  AND  `0 < along`  AND  `along^2 < dist^2`.
    """
    excluded: Set[int] = set(excluded_numbers)
    margin = table.clearance_margin if clearance_margin is None else clearance_margin

    bx, by = ball.pos.x, ball.pos.y
    dx = target.x - bx
    dy = target.y - by
    dist_sq = dx * dx + dy * dy
    theta = math.atan2(dx, dy)
    s = math.sin(theta)
    c = math.cos(theta)
    r_ball = ball.eff_radius(table)

    for other in all_balls:
        if not other.on_table or other.number in excluded:
            continue
        ox = other.pos.x - bx
        oy = other.pos.y - by
        perp = ox * c - oy * s
        along = ox * s + oy * c
        r_sum = r_ball + other.eff_radius(table) + margin
        if abs(perp) < r_sum and along > 0.0 and (along * along) < dist_sq:
            return False
    return True


def can_ball_hit_ball(
    ball_a: Ball,
    ball_b: Ball,
    all_balls: Sequence[Ball],
    table: TableSpec,
    clearance_margin: Optional[float] = None,
) -> bool:
    """Mirror `Table->canBallHitBall:ballB:` (RVA `0x036c0240`) 1:1.

    Checks up to 5 aim points matching the native ARM64 implementation:
    1. Center of `ball_b`.
    2. Extreme grazing aim rotated by `+(r_a + r_b) / dist`, clamped to playable bounds.
    3. Extreme grazing aim rotated by `-(r_a + r_b) / dist`, clamped to playable bounds.
    4. Midpoint between `ball_b.pos` and the `+theta` clamped point.
    5. Midpoint between `ball_b.pos` and the `-theta` clamped point.
    """
    excl = (ball_a.number, ball_b.number)
    if can_ball_reach_point(ball_a, ball_b.pos, excl, all_balls, table, clearance_margin):
        return True

    ax, ay = ball_a.pos.x, ball_a.pos.y
    bx, by = ball_b.pos.x, ball_b.pos.y
    dx = bx - ax
    dy = by - ay
    dist = math.hypot(dx, dy)
    if dist < 1e-12:
        return True

    r_a = ball_a.eff_radius(table)
    r_b = ball_b.eff_radius(table)
    r_sum = r_a + r_b
    # Native 0x36c0404..0x36c041c: d10 = (2*pi) / ((dist * 2*pi) / (r_a + r_b)) = (r_a + r_b) / dist
    two_pi = 2.0 * math.pi
    theta = two_pi / ((dist * math.pi * 2.0) / r_sum)

    lim_x = table.half_w - r_a
    lim_y = table.half_h - r_a

    def clamped_rotated(ang: float) -> Vec2:
        rx, ry = _rotate2d(dx, dy, ang)
        px = max(-lim_x, min(lim_x, ax + rx))
        py = max(-lim_y, min(lim_y, ay + ry))
        return Vec2(px, py)

    p_plus = clamped_rotated(theta)
    if can_ball_reach_point(ball_a, p_plus, excl, all_balls, table, clearance_margin):
        return True

    p_minus = clamped_rotated(-theta)
    if can_ball_reach_point(ball_a, p_minus, excl, all_balls, table, clearance_margin):
        return True

    mid_plus = Vec2((bx + p_plus.x) * 0.5, (by + p_plus.y) * 0.5)
    if can_ball_reach_point(ball_a, mid_plus, excl, all_balls, table, clearance_margin):
        return True

    mid_minus = Vec2((bx + p_minus.x) * 0.5, (by + p_minus.y) * 0.5)
    return can_ball_reach_point(ball_a, mid_minus, excl, all_balls, table, clearance_margin)


def _intersect_circle_vertical(x_line: float, cx: float, cy: float, r: float, out: List[Vec2]) -> None:
    """Mirror `0x02d18ffc`: intersections of circle `(cx, cy, r)` with vertical line `x = x_line`."""
    dx = cx - x_line
    if abs(dx) >= r:
        return
    dy = math.sqrt(max(0.0, r * r - dx * dx))
    out.append(Vec2(x_line, cy + dy))
    out.append(Vec2(x_line, cy - dy))


def _intersect_circle_horizontal(y_line: float, cx: float, cy: float, r: float, out: List[Vec2]) -> None:
    """Mirror `0x02d19118`: intersections of circle `(cx, cy, r)` with horizontal line `y = y_line`."""
    dy = cy - y_line
    if abs(dy) >= r:
        return
    dx = math.sqrt(max(0.0, r * r - dy * dy))
    out.append(Vec2(cx + dx, y_line))
    out.append(Vec2(cx - dx, y_line))


def find_best_fit(
    desired: Vec2,
    obey_respot_bounds: bool,
    all_balls: Sequence[Ball],
    table: TableSpec,
    excluded_numbers: Iterable[int] = (),
    check_in_play: bool = True,
    respot_bounds: Optional[Tuple[float, float, float, float]] = None,
    ball_radius: Optional[float] = None,
    force_native_candidates_only: bool = False,
) -> Vec2:
    """Mirror `Table->findBestFit:obeyRespotBounds:checkIfOtherBallsAreInPlay:` (RVA `0x036bf014`).

    Uses the exact geometric candidate generator from `libgame_dump.so`:
    1. Clamped `desired` point if outside `[x_min, x_max] x [y_min, y_max]`.
    2. Radial push outward from each active ball to distance `r_i + r_ball + 2*tol`.
    3. Circle-wall intersections (`0x02d18ffc` / `0x02d19118`) at radius `r_i + r_ball + tol`.
    4. Pairwise circle-circle intersections (`0x036bf3d8..0x036bf5c0`) for nearby ball clusters.
    Selects the candidate with minimum squared distance to `desired` passing `is_legal_spot`.

    When `force_native_candidates_only=False` (default), returns `desired` immediately if it
    is already a legal spot; set `True` to mirror calling `0x036bf014` unconditionally.
    """
    r_ball = table.ball_radius if ball_radius is None else ball_radius
    tol = table.best_fit_tolerance
    excluded = set(excluded_numbers)

    if not force_native_candidates_only:
        if is_legal_spot(
            desired,
            r_ball,
            all_balls,
            table,
            excluded_numbers=excluded,
            consider_table_bounds=True,
            consider_respot_bounds=obey_respot_bounds,
            respot_bounds=respot_bounds,
        ):
            return desired

    rx, ry, rw, rh = (
        (table.kitchen_respot_bounds if respot_bounds is None else respot_bounds)
        if obey_respot_bounds
        else table.table_bounds
    )
    margin = r_ball + tol
    x_min = rx + margin
    x_max = rx + rw - margin
    y_min = ry + margin
    y_max = ry + rh - margin

    candidates: List[Vec2] = []
    if desired.x < x_min or desired.x > x_max or desired.y < y_min or desired.y > y_max:
        cx = max(x_min, min(x_max, desired.x))
        cy = max(y_min, min(y_max, desired.y))
        candidates.append(Vec2(cx, cy))

    n = len(all_balls)
    for i in range(n):
        bi = all_balls[i]
        if bi.number in excluded or not bi.on_table:
            continue
        ri = bi.eff_radius(table)
        r_sum = ri + r_ball
        r_eff = r_sum + tol

        # Radial projection onto the clearance circle of ball_i (0x036bf2d0..0x036bf314)
        vx = bi.pos.x - desired.x
        vy = bi.pos.y - desired.y
        d = math.hypot(vx, vy)
        if d > 1e-15:
            scale = (d - (r_eff + tol)) / d
            candidates.append(Vec2(desired.x + vx * scale, desired.y + vy * scale))
        else:
            candidates.append(Vec2(bi.pos.x + r_eff + tol, bi.pos.y))

        # Circle-wall intersections (0x02d18ffc, 0x02d19118)
        _intersect_circle_vertical(x_min, bi.pos.x, bi.pos.y, r_eff, candidates)
        _intersect_circle_vertical(x_max, bi.pos.x, bi.pos.y, r_eff, candidates)
        _intersect_circle_horizontal(y_min, bi.pos.x, bi.pos.y, r_eff, candidates)
        _intersect_circle_horizontal(y_max, bi.pos.x, bi.pos.y, r_eff, candidates)

        # Pairwise circle-circle intersections (0x036bf3d8..0x036bf5c0)
        r1_sq_plus_tol = r_sum * r_sum + tol
        max_pair_dist_sq = (2.0 * r_sum) ** 2
        for j in range(i, n):
            bj = all_balls[j]
            if bj.number in excluded or bj.number == bi.number:
                continue
            if check_in_play and not bj.on_table:
                continue
            dx_ij = bj.pos.x - bi.pos.x
            dy_ij = bj.pos.y - bi.pos.y
            d_ij_sq = dx_ij * dx_ij + dy_ij * dy_ij
            if d_ij_sq <= 1e-15 or d_ij_sq > max_pair_dist_sq:
                continue
            d_ij = math.sqrt(d_ij_sq)
            r2 = bj.eff_radius(table) + r_ball
            a = (r1_sq_plus_tol + d_ij_sq - r2 * r2) / (2.0 * d_ij)
            h_sq = r1_sq_plus_tol - a * a
            if h_sq < 0.0:
                continue
            h = math.sqrt(h_sq) + tol
            inv_d = 1.0 / d_ij
            mx = bi.pos.x + dx_ij * a * inv_d
            my = bi.pos.y + dy_ij * a * inv_d
            rx_off = dy_ij * h * inv_d
            ry_off = dx_ij * h * inv_d
            candidates.append(Vec2(mx + rx_off, my - ry_off))
            candidates.append(Vec2(mx - rx_off, my + ry_off))

    best = desired
    best_dist_sq = float("inf")
    for cand in candidates:
        dx = desired.x - cand.x
        dy = desired.y - cand.y
        d_sq = dx * dx + dy * dy
        if d_sq >= best_dist_sq:
            continue
        if is_legal_spot(
            cand,
            r_ball,
            all_balls,
            table,
            excluded_numbers=excluded,
            consider_table_bounds=True,
            consider_respot_bounds=obey_respot_bounds,
            respot_bounds=respot_bounds,
        ):
            best_dist_sq = d_sq
            best = cand
    return best


def ball_ball_impulse(
    pos_a: Vec2,
    vel_a: Vec2,
    pos_b: Vec2,
    vel_b: Vec2,
    restitution: float = 1.0,
) -> Tuple[Vec2, Vec2]:
    """Mirror `BallBallImpulse` (RVA `0x02cbd058`, default `restitution=1.0`)."""
    dx = pos_a.x - pos_b.x
    dy = pos_a.y - pos_b.y
    dist = math.hypot(dx, dy)
    if dist < 1e-12:
        return vel_a, vel_b
    nx = dx / dist
    ny = dy / dist
    vn_a = nx * vel_a.x + ny * vel_a.y
    vn_b = nx * vel_b.x + ny * vel_b.y
    if restitution == 1.0:
        # Exact normal-velocity exchange matching 0x02cbd244..0x02cbd2c8
        dv = vn_b - vn_a
        return (
            Vec2(vel_a.x + nx * dv, vel_a.y + ny * dv),
            Vec2(vel_b.x - nx * dv, vel_b.y - ny * dv),
        )
    imp = 0.5 * (1.0 + restitution) * (vn_b - vn_a)
    return (
        Vec2(vel_a.x + nx * imp, vel_a.y + ny * imp),
        Vec2(vel_b.x - nx * imp, vel_b.y - ny * imp),
    )


def ball_cushion_impulse(
    vel: Vec2,
    spin_z: float,
    cushion_angle: float,
    ball_radius: float = 3.800475,
    restitution_cushion: float = 0.804,
    mu_slide: float = 0.2,
) -> Tuple[Vec2, float]:
    """Mirror `BallCushionImpulse` (RVA `0x02cbd304`) to machine precision (`< 1e-12`).

    `cushion_angle` is the rail tangent angle (0.0 = horizontal top/bottom rail, pi/2 = vertical left/right rail).
    """
    c = round(math.cos(cushion_angle) * 10000.0) / 10000.0
    s = round(math.sin(cushion_angle) * 10000.0) / 10000.0

    # Transform into cushion frame (vt along rail, vn normal to rail)
    vt = c * vel.x - s * vel.y
    vn = s * vel.x + c * vel.y

    slip = vt - ball_radius * spin_z
    imp_max = abs(slip) / 2.5
    imp_fric = 2.0 * mu_slide * abs(vn)
    sgn = 1.0 if slip <= 0.0 else -1.0
    imp = sgn * min(imp_max, imp_fric)

    vt_new = vt + imp / 2.5
    vn_new = -restitution_cushion * vn
    sz_new = spin_z - (2.5 * imp) / ball_radius

    vx_new = c * vt_new + s * vn_new
    vy_new = c * vn_new - s * vt_new
    return Vec2(vx_new, vy_new), sz_new


@dataclass
class SimResult:
    potted_balls: List[int]
    scratched: bool
    first_hit_ball: Optional[int]
    final_balls: List[Ball]
    cue_path: List[Vec2]
    target_path: List[Vec2]


def _apply_axis_cushion_impulse(
    vt: float, vn: float, sz: float, r: float, e_cush: float, mu_slide: float
) -> Tuple[float, float, float]:
    """Fast inline axis-aligned specialization of `BallCushionImpulse` (`0x02cbd304`)."""
    slip = vt - r * sz
    imp_max = abs(slip) * 0.4  # 1 / 2.5
    imp_fric = 2.0 * mu_slide * abs(vn)
    imp = imp_max if imp_max < imp_fric else imp_fric
    if slip > 0.0:
        imp = -imp
    return vt + imp * 0.4, -e_cush * vn, sz - (2.5 * imp) / r


def _step_ball_3d_spin(
    x: float,
    y: float,
    vx: float,
    vy: float,
    sx: float,
    sy: float,
    sz: float,
    h: float,
    r: float,
    fric: FrictionSpec,
) -> Tuple[float, float, float, float, float, float, float]:
    """Exact sliding-to-rolling + swerve + spin-z decay step using native `FrictionProperties` (`0x02e46a8c`).

    Contact-point slip velocity: `v_slip = (vx - r * sy, vy + r * sx)`.
    Equilibrium time: `t_eq = fric.time_of_equilibrium_factor * |v_slip| = (2/7) * |v_slip| / (mu_slide * g)`.
    """
    a_slide = fric.velocity_reduction_sliding
    a_roll = fric.velocity_reduction_rolling
    inv_r = 1.0 / r

    # 1. Sliding phase (topspin follow, backspin draw, elevated swerve)
    # Live-verified convention (dumps/live_frames.jsonl): pure roll is r*sx = +vy, r*sy = -vx
    slip_x = vx + r * sy
    slip_y = vy - r * sx
    slip_mag = math.hypot(slip_x, slip_y)
    rem_h = h

    if slip_mag > 0.25 and a_slide > 1e-9:
        t_eq = fric.time_of_equilibrium_factor * slip_mag
        dt_slide = rem_h if rem_h < t_eq else t_eq
        ux = slip_x / slip_mag
        uy = slip_y / slip_mag

        # Constant sliding acceleration (-a_slide * u) during dt_slide
        ax = -a_slide * ux
        ay = -a_slide * uy
        x += vx * dt_slide + 0.5 * ax * dt_slide * dt_slide
        y += vy * dt_slide + 0.5 * ay * dt_slide * dt_slide
        vx += ax * dt_slide
        vy += ay * dt_slide

        if dt_slide >= t_eq - 1e-12:
            # Reached exact pure rolling equilibrium
            sx = vy * inv_r
            sy = -vx * inv_r
        else:
            # Converges (sx, sy) toward (+vy/r, -vx/r)
            k_spin = (2.5 * inv_r) * dt_slide
            sx -= ay * k_spin
            sy += ax * k_spin
        rem_h -= dt_slide

    # 2. Pure rolling phase for any remaining time in the step
    if rem_h > 1e-12:
        spd = math.hypot(vx, vy)
        if spd > 1e-6:
            dv_roll = a_roll * rem_h
            if spd <= dv_roll:
                t_stop = spd / a_roll
                x += vx * 0.5 * t_stop
                y += vy * 0.5 * t_stop
                vx = 0.0
                vy = 0.0
                sx = 0.0
                sy = 0.0
            else:
                new_spd = spd - dv_roll
                avg_ratio = 0.5 * (spd + new_spd) / spd
                x += vx * avg_ratio * rem_h
                y += vy * avg_ratio * rem_h
                scale = new_spd / spd
                vx *= scale
                vy *= scale
                sx = vy * inv_r
                sy = -vx * inv_r
        else:
            vx = 0.0
            vy = 0.0
            sx = 0.0
            sy = 0.0

    # 3. Sidespin (spin_z) decay via native _deltaSpinFactor (0x02e46af4..0x02e46b00)
    if sz != 0.0:
        dsz = (fric.delta_spin_factor * inv_r) * h
        if abs(sz) <= dsz:
            sz = 0.0
        else:
            sz -= dsz if sz > 0.0 else -dsz

    return x, y, vx, vy, sx, sy, sz


def simulate_shot(
    balls: Sequence[Ball],
    angle_rad: float,
    power_norm: float,
    table: TableSpec,
    track_target_number: Optional[int] = None,
    max_speed: Optional[float] = None,
    dt: Optional[float] = None,
    max_time: float = 6.0,
    record_paths: bool = True,
    abort_on_foul_target: Optional[int] = None,
    spin_input: Optional[CueSpinInput] = None,
    use_3d_spin: bool = False,
    preserve_initial_vel: bool = False,
) -> SimResult:
    """Fast adaptive-step 2D/3D rigid-body simulation using calibrated native `libgame_dump.so` physics.

    Uses active-ball tracking (`moving` set) + exact constant-deceleration kinematics +
    clearance-based safe stepping. Automatically enables full 3D spin (topspin/backspin/swerve
    via `FrictionProperties` `0x02e46a8c`) and per-area `CustomPhysicsLoader` friction whenever
    `spin_input`, `use_3d_spin`, `table.physics_areas`, or non-zero `spin_x`/`spin_y` are present.
    """
    n = len(balls)
    nums = [b.number for b in balls]
    cls = [b.classification for b in balls]
    rads = [b.radius for b in balls]
    xs = [b.pos.x for b in balls]
    ys = [b.pos.y for b in balls]
    vxs = [b.vel.x for b in balls]
    vys = [b.vel.y for b in balls]
    szs = [b.spin_z for b in balls]
    alive = [b.on_table for b in balls]

    cue_idx = -1
    tgt_idx = -1
    for i in range(n):
        if nums[i] == 0 and alive[i]:
            cue_idx = i
        if track_target_number is not None and nums[i] == track_target_number and alive[i]:
            tgt_idx = i

    if cue_idx < 0:
        return SimResult([], False, None, [b.clone() for b in balls], [], [])

    if not preserve_initial_vel:
        hi_speed = table.max_speed if max_speed is None else max_speed
        lo_speed = table.min_speed if max_speed is None else 0.05 * hi_speed
        p = max(0.0, min(1.0, power_norm))
        speed = lo_speed + p * (hi_speed - lo_speed)
        vxs[cue_idx] = math.cos(angle_rad) * speed
        vys[cue_idx] = math.sin(angle_rad) * speed
    else:
        speed = math.hypot(vxs[cue_idx], vys[cue_idx])

    has_areas = len(table.physics_areas) > 0
    mode_3d = use_3d_spin or has_areas or (spin_input is not None)
    if not mode_3d:
        for b in balls:
            if b.spin_x != 0.0 or b.spin_y != 0.0:
                mode_3d = True
                break
    sxs = [b.spin_x for b in balls] if mode_3d else []
    sys_ = [b.spin_y for b in balls] if mode_3d else []
    if spin_input is not None:
        sx0, sy0, sz0 = apply_cue_spin_to_ball(speed, angle_rad, spin_input, table.ball_radius)
        sxs[cue_idx] = sx0
        sys_[cue_idx] = sy0
        szs[cue_idx] = sz0

    potted: List[int] = []
    scratched = False
    first_hit: Optional[int] = None
    cue_path: List[Vec2] = [Vec2(xs[cue_idx], ys[cue_idx])] if record_paths else []
    target_path: List[Vec2] = (
        [Vec2(xs[tgt_idx], ys[tgt_idx])] if (record_paths and tgt_idx >= 0) else []
    )

    pks = [(pk.x, pk.y) for pk in table.pockets]
    pr_sq = table.pocket_radius * table.pocket_radius
    r = table.ball_radius
    two_r = 2.0 * r
    two_r_sq = two_r * two_r
    max_x = table.half_w - r
    max_y = table.half_h - r
    corner_x_open = table.half_w - table.corner_jaw
    corner_y_open = table.half_h - table.corner_jaw
    side_x_open = table.side_jaw
    e_ball_half = 0.5 * (1.0 + table.restitution_ball)
    e_cush = table.restitution_cushion
    mu_slide = table.mu_slide
    a_roll = table.rolling_friction
    fine_dt = (1.0 / (2.0 * table.physics_hz)) if dt is None else dt
    max_jump_dt = 0.12 if not record_paths else 0.04
    _sqrt = math.sqrt
    _abs = abs

    if mode_3d:
        moving = [
            i for i in range(n)
            if alive[i] and (vxs[i] != 0.0 or vys[i] != 0.0 or sxs[i] != 0.0 or sys_[i] != 0.0)
        ]
    else:
        moving = [i for i in range(n) if alive[i] and (vxs[i] != 0.0 or vys[i] != 0.0)]
    t_now = 0.0
    step_count = 0

    while moving and t_now < max_time:
        step_count += 1
        max_spd_sq = 0.0
        if mode_3d:
            max_spin_sq = 0.0
            for i in moving:
                s2 = vxs[i] * vxs[i] + vys[i] * vys[i]
                if s2 > max_spd_sq:
                    max_spd_sq = s2
                w2 = (r * sxs[i]) ** 2 + (r * sys_[i]) ** 2
                if w2 > max_spin_sq:
                    max_spin_sq = w2
            if max_spd_sq <= 0.04 and max_spin_sq <= 0.04:
                break
            max_spd = _sqrt(max_spd_sq if max_spd_sq >= max_spin_sq else max_spin_sq)
            if max_spd < 1.0:
                max_spd = 1.0
        else:
            for i in moving:
                s2 = vxs[i] * vxs[i] + vys[i] * vys[i]
                if s2 > max_spd_sq:
                    max_spd_sq = s2
            if max_spd_sq <= 0.04:
                break
            max_spd = _sqrt(max_spd_sq)

        # Compute minimum safe clearance for all moving balls to walls and other alive balls
        min_clear = 1e9
        for i in moving:
            xi = xs[i]
            yi = ys[i]
            cx = max_x - _abs(xi)
            cy = max_y - _abs(yi)
            if cx < min_clear:
                min_clear = cx
            if cy < min_clear:
                min_clear = cy
            if min_clear <= 0.6:
                break
            for j in range(n):
                if j == i or not alive[j]:
                    continue
                dx = _abs(xs[j] - xi)
                if dx >= two_r + min_clear:
                    continue
                dy = _abs(ys[j] - yi)
                if dy >= two_r + min_clear:
                    continue
                clr = _sqrt(dx * dx + dy * dy) - two_r
                if clr < min_clear:
                    min_clear = clr
                    if min_clear <= 0.6:
                        break
            if min_clear <= 0.6:
                break

        if min_clear > 0.6 and not mode_3d:
            # Safe analytic jump across free space (approaching pair closes at <= 2 * max_spd)
            h = (min_clear * 0.45) / max_spd
            if h > max_jump_dt:
                h = max_jump_dt
        elif min_clear > 0.6 and mode_3d:
            # Bounded step in 3D spin / area mode to track curves & area boundaries cleanly
            h = min(fine_dt * 2.0, (min_clear * 0.35) / max_spd)
        else:
            # Fine contact resolution (< 0.35 cm displacement)
            h = 0.35 / max_spd
            if h > fine_dt:
                h = fine_dt
        if t_now + h > max_time:
            h = max_time - t_now
        t_now += h
        dv_roll = a_roll * h

        # Advance only moving balls using exact constant-deceleration or 3D spin kinematics
        next_moving: List[int] = []
        foul_abort = False
        for i in moving:
            if not alive[i]:
                continue
            vx = vxs[i]
            vy = vys[i]
            if mode_3d:
                fric = table.friction_at(xs[i], ys[i]) if has_areas else table.default_friction
                nx_p, ny_p, vx, vy, sxs[i], sys_[i], szs[i] = _step_ball_3d_spin(
                    xs[i], ys[i], vx, vy, sxs[i], sys_[i], szs[i], h, r, fric
                )
            else:
                s2 = vx * vx + vy * vy
                if s2 <= 1e-6:
                    vxs[i] = 0.0
                    vys[i] = 0.0
                    continue
                spd = _sqrt(s2)
                if spd <= dv_roll:
                    # Stops during this interval: exact stopping distance = spd^2 / (2*a_roll)
                    t_stop = spd / a_roll
                    disp_scale = 0.5 * t_stop
                    nx_p = xs[i] + vx * disp_scale
                    ny_p = ys[i] + vy * disp_scale
                    vx = 0.0
                    vy = 0.0
                else:
                    new_spd = spd - dv_roll
                    avg_ratio = 0.5 * (spd + new_spd) / spd
                    nx_p = xs[i] + vx * avg_ratio * h
                    ny_p = ys[i] + vy * avg_ratio * h
                    scale = new_spd / spd
                    vx *= scale
                    vy *= scale

            # Pocket capture check (recessed native pockets)
            captured = False
            if _abs(nx_p) > corner_x_open or _abs(ny_p) > corner_y_open:
                for pkx, pky in pks:
                    pdx = nx_p - pkx
                    pdy = ny_p - pky
                    if pdx * pdx + pdy * pdy <= pr_sq:
                        alive[i] = False
                        vxs[i] = 0.0
                        vys[i] = 0.0
                        xs[i] = nx_p
                        ys[i] = ny_p
                        if nums[i] == 0:
                            scratched = True
                            if abort_on_foul_target is not None:
                                foul_abort = True
                        else:
                            potted.append(nums[i])
                            if abort_on_foul_target is not None and nums[i] == 8 and abort_on_foul_target != 8:
                                foul_abort = True
                        captured = True
                        break
            if captured:
                if foul_abort:
                    break
                continue

            # Cushion reflection with realistic corner & side pocket jaw openings
            # (uncaptured balls reaching outer jaw depth bounce back instead of escaping the table)
            if _abs(nx_p) > max_x or _abs(ny_p) > max_y:
                in_corner_jaw = _abs(nx_p) > corner_x_open and _abs(ny_p) > corner_y_open
                in_side_jaw = _abs(nx_p) < side_x_open
                jaw_y_lim = table.half_h + 2.0 if in_side_jaw else table.half_h
                hit_x_wall = (not in_corner_jaw) or (_abs(nx_p) > table.half_w)
                hit_y_wall = (not in_corner_jaw and not in_side_jaw) or (_abs(ny_p) > jaw_y_lim)
                if hit_x_wall:
                    if nx_p < -max_x and vx < 0.0:
                        nx_p = -table.half_w if in_corner_jaw else -max_x
                        vy, vx, szs[i] = _apply_axis_cushion_impulse(vy, vx, szs[i], r, e_cush, mu_slide)
                        if vx < 0.0:
                            vx = -vx
                    elif nx_p > max_x and vx > 0.0:
                        nx_p = table.half_w if in_corner_jaw else max_x
                        vt_new, vx, szs[i] = _apply_axis_cushion_impulse(-vy, vx, szs[i], r, e_cush, mu_slide)
                        vy = -vt_new
                        if vx > 0.0:
                            vx = -vx

                if hit_y_wall:
                    if ny_p < -max_y and vy < 0.0:
                        ny_p = -jaw_y_lim if (in_corner_jaw or in_side_jaw) else -max_y
                        vt_new, vn_new, szs[i] = _apply_axis_cushion_impulse(-vx, -vy, szs[i], r, e_cush, mu_slide)
                        vx = -vt_new
                        vy = -vn_new
                        if vy < 0.0:
                            vy = -vy
                    elif ny_p > max_y and vy > 0.0:
                        ny_p = jaw_y_lim if (in_corner_jaw or in_side_jaw) else max_y
                        vx, vy, szs[i] = _apply_axis_cushion_impulse(vx, vy, szs[i], r, e_cush, mu_slide)
                        if vy > 0.0:
                            vy = -vy

            xs[i] = nx_p
            ys[i] = ny_p
            vxs[i] = vx
            vys[i] = vy
            if vx != 0.0 or vy != 0.0 or (mode_3d and (sxs[i] != 0.0 or sys_[i] != 0.0)):
                next_moving.append(i)

        if foul_abort:
            break

        # Pairwise ball-ball collisions only involving currently moving balls
        moving_set = set(next_moving)
        newly_woken: List[int] = []
        for i in next_moving:
            if not alive[i]:
                continue
            xi = xs[i]
            yi = ys[i]
            vxi = vxs[i]
            vyi = vys[i]
            for j in range(n):
                if j == i or not alive[j]:
                    continue
                if j in moving_set and j < i:
                    continue
                dx = xs[j] - xi
                if dx >= two_r or dx <= -two_r:
                    continue
                dy = ys[j] - yi
                if dy >= two_r or dy <= -two_r:
                    continue
                d_sq = dx * dx + dy * dy
                if 1e-12 < d_sq < two_r_sq:
                    dist = _sqrt(d_sq)
                    inv_d = 1.0 / dist
                    nx = dx * inv_d
                    ny = dy * inv_d
                    half_ov = 0.5 * (two_r - dist)
                    xi -= nx * half_ov
                    yi -= ny * half_ov
                    xs[i] = xi
                    ys[i] = yi
                    xs[j] += nx * half_ov
                    ys[j] += ny * half_ov

                    vxj = vxs[j]
                    vyj = vys[j]
                    vn = (vxj - vxi) * nx + (vyj - vyi) * ny
                    if vn < 0.0:
                        if first_hit is None and (nums[i] == 0 or nums[j] == 0):
                            first_hit = nums[j] if nums[i] == 0 else nums[i]
                            if abort_on_foul_target is not None and first_hit != abort_on_foul_target:
                                foul_abort = True
                                break
                        imp = -e_ball_half * vn
                        vxi -= nx * imp
                        vyi -= ny * imp
                        vxs[i] = vxi
                        vys[i] = vyi
                        vxs[j] = vxj + nx * imp
                        vys[j] = vyj + ny * imp
                        if j not in moving_set:
                            moving_set.add(j)
                            newly_woken.append(j)
            if foul_abort:
                break

        if foul_abort:
            break

        if newly_woken:
            next_moving.extend(newly_woken)
        moving = next_moving

        if record_paths and (step_count & 1) == 0:
            if alive[cue_idx]:
                cue_path.append(Vec2(xs[cue_idx], ys[cue_idx]))
            if tgt_idx >= 0 and alive[tgt_idx]:
                target_path.append(Vec2(xs[tgt_idx], ys[tgt_idx]))

    if mode_3d:
        final_balls = [
            Ball(nums[i], Vec2(xs[i], ys[i]), Vec2(vxs[i], vys[i]), cls[i], alive[i], rads[i], szs[i], sxs[i], sys_[i])
            for i in range(n)
        ]
    else:
        final_balls = [
            Ball(nums[i], Vec2(xs[i], ys[i]), Vec2(vxs[i], vys[i]), cls[i], alive[i], rads[i], szs[i])
            for i in range(n)
        ]
    return SimResult(potted, scratched, first_hit, final_balls, cue_path, target_path)
