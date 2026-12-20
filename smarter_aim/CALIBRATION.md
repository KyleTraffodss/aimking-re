# Native Physics Calibration (`lib/libgame_dump.so`)

All physics constants and geometric rules in [physics.py](file:///C:/Users/acera/Downloads/Projects/aim/smarter_aim/physics.py) were extracted directly from `lib/libgame_dump.so` (unpacked ARM64 game library, 81.7 MB) via Capstone disassembly and verified by executing the genuine ARM64 machine code in Unicorn ([calibrate.py](file:///C:/Users/acera/Downloads/Projects/aim/smarter_aim/calibrate.py)).

## Calibrated Constants Table

| Constant | Calibrated Value | Prior Uncalibrated | Source (RVA / Emulation) |
| :--- | :--- | :--- | :--- |
| `ball_radius` | `3.800475` cm (`2.8575 * 1.33`) | `3.8004` | `BallProperties->ballRadius` RVA `0x0297b1c0`, init `0x0297ca30` (`0x4e01f60`, `0x4e01f68`); Table `.bss` `0x4f30ab8 * 0x4f30ac0` (Unicorn `0x036c6d40`) |
| `table_length` (`2 * half_w`) | `254.0` cm (`half_w = 127.0`) | `254.0` | `TenByFiveTableProperties->getLength` RVA `0x036de5ac` -> `0x4f33d90` (Unicorn `0x036de6f0`) |
| `table_width` (`2 * half_h`) | `127.0` cm (`half_h = 63.5`); narrow `124.0` (`62.0`) | `127.0` | `TenByFiveTableProperties->getWidth` RVA `0x036de5bc` -> `0x4f33d88` (Unicorn `0x036de6f0`); narrow `0x036df318` |
| `pocket_radius` | `8.0` cm | `7.6` | `TenByFiveTableProperties->getPocketRadius` RVA `0x036de59c` -> `0x4f33d98`, init `0x036de758` / `0x036dead4` (Unicorn `0x036de6f0`) |
| `pockets` (6 native centers) | `(-130.8, -67.3)`, `(0.0, -72.0)`, `(130.8, -67.3)`, `(130.8, 67.3)`, `(0.0, 72.0)`, `(-130.8, 67.3)` | `(±127.0, ±63.5)`, `(0, ±63.5)` | `TenByFiveTableProperties->init` RVA `0x036ddf98..0x036de12c` (`.rodata` `0x01f28d10`, `0x01f28480`, `0x01f287a0`, `0x01f28ae0`, `0x01f28e80`, `0x01f287b0`) |
| `pocket_aim_points` | Corners inset by `sin(pi/4) * 8.0 = 5.656854`; sides inset by `8.0` (`y = ±64.0`) | Same as pocket corners | `TenByFiveTableProperties->init` RVA `0x036de140..0x036de208` |
| `corner_jaw` / `side_jaw` | `10.0` cm / `7.8` cm (tight `7.0` / `5.8`) | Closed rectangular walls | `TenByFiveTableProperties->init` RVA `0x036dd714..0x036ddd0c` (`getPocketShapeCorner` / `getPocketShapeSide`) |
| `head_spot` / `foot_spot` | `(-63.5, 0.0)` / `(+63.5, 0.0)` | `(-63.5, 0.0)` | `TenByFiveTableProperties->getHeadSpot` / `getFootSpot` RVA `0x036de5cc`, `0x036de5ec` -> `0x4f33dc0`, `0x4f33de0` (Unicorn) |
| `restitution_ball` | `1.0` (exact equal-mass elastic exchange) | `0.94` | `BallBallImpulse` RVA `0x02cbd058` (`0x02cbd244..0x02cbd2c8`), verified 5/5 in Unicorn (`max err = 6.36e-14 cm/s`) |
| `restitution_cushion` | `0.804` | `0.80` | `BallCushionImpulse` RVA `0x02cbd304` -> `0x02e46c5c` -> `0x4e7fba0` / `0x4f30a58`, verified 6/6 in Unicorn (`max err = 0.00e+00`) |
| `cushion_spin_ratio` | `0.54` | *(absent)* | `BallCushionImpulse` RVA `0x02cbd428` -> `0x02e46c04` -> `0x4e7fbb0` / `0x4f30a68` (Unicorn `0x02e46d18`) |
| `gravity` | `980.0` cm/s² | *(implicit)* | `FrictionProperties` RVA `0x02e46ed4` / Table init `0x036c7014` -> `0x4f30a50` / `0x4e7fb98` (Unicorn) |
| `mu_roll` / `rolling_friction` | `0.0111` / **`10.878` cm/s²** (`980.0 * 0.0111`) | `28.0` | `FrictionProperties` defaults RVA `0x02e47188..0x02e471d0` -> `0x02e46a8c` (`Table .cxx_construct` `0x036c5a7c`) |
| `mu_slide` / `sliding_friction` | `0.2` / `196.0` cm/s² (`980.0 * 0.2`) | *(absent)* | `0x02e47188..0x02e471d0`, also used in `BallCushionImpulse` tangential slip (`2.0 * mu_slide * |vn|`, `5/2 = 2.5` at `0x4e59a98`) |
| `mu_spin` | `0.025` | *(absent)* | `0x02e47188..0x02e471d0` |
| `min_speed` / `max_speed` | `35.0` cm/s / **`685.0` cm/s** | `17.0` / `340.0` | `CUE_PROPERTIES_MAX_POWER` RVA `0x0336aa44..0x0336abbc`; Table `.bss` `0x4f30a60` / `0x4f30a70` (Unicorn `0x036c6d40`) |
| `best_fit_tolerance` | `1e-11` | `0.25` | `Table->getBestFitTolerance` RVA `0x036bf788` -> `0x4f30b00` (Unicorn `0x036c6d40`) |
| `clearance_margin` | `0.0` | `0.15` | `Table->canBallReachPoint:point:excludedBalls:` RVA `0x036bff3c` (`0x036c0188..0x036c01a4`), verified 18/18 in Unicorn |
| `physics_hz` | `120.0` Hz | `240.0` Hz | Table `.bss` `0x4f30af8` (Unicorn `0x036c6d40`) |

## Native Algorithmic Differences Recovered

1. **`canBallReachPoint:point:excludedBalls:` (`0x036bff3c`)**:
   - Rotates `(other.pos - ball.pos)` by `theta = atan2(dx, dy)` via `0x02d18b18` so `+y` lies along the shot ray, and blocks iff `|perp| < r_a + r_b` (zero extra margin) **and** `0 < along` **and** `along^2 < dist^2`.
   - Unlike rounded point-to-segment distance, balls behind `ball` (`along <= 0`) or slightly past `target` (`along >= dist`) do not block.
2. **`canBallHitBall:ballB:` (`0x036c0240`)**:
   - Does not stop at the center-to-center line. It tests up to 5 aim points: `ballB.pos`, two grazing edges rotated by `±(r_a + r_b) / dist` clamped to `[-(half_w - r_a), +(half_w - r_a)] × [-(half_h - r_a), +(half_h - r_a)]`, and both half-hit midpoints `0.5 * (ballB.pos + p_±)`.
3. **`findBestFit:obeyRespotBounds:checkIfOtherBallsAreInPlay:` (`0x036bf014`)**:
   - Exact geometric candidate generator (not a spiral grid): collects clamped desired point, radial pushes to `r_sum + 2*tol`, circle-wall intersections (`0x02d18ffc`, `0x02d19118`), and pairwise circle-circle intersections (`0x036bf3d8..0x036bf5c0`), then picks the nearest candidate passing `isLegalSpot:point:considerTableBounds:considerRespotBounds:` (`0x036bead0`).
4. **`BallCushionImpulse` (`0x02cbd304`)**:
   - Reflects normal velocity by `-0.804 * vn` and applies tangential sliding impulse `imp = ±min(|vt - r*sz| / 2.5, 2 * mu_slide * |vn|)`, updating `vt' = vt + imp / 2.5` and `sz' = sz - 2.5 * imp / r`. Steep zero-spin bank impacts therefore widen by `~0.84 / 0.804 ≈ 1.0448×`, which [planner.py](file:///C:/Users/acera/Downloads/Projects/aim/smarter_aim/planner.py) compensates for directly.

## Verification & Performance Summary

Run `python smarter_aim/calibrate.py` and `python smarter_aim/demo.py` to reproduce:
- **Unicorn ARM64 Differential Checks**:
  - Static `.bss` constants: `11/11` exact (`< 1e-12`)
  - `canBallReachPoint` (`0x036bff3c`): `18/18` exact matches (`0%` error)
  - `canBallHitBall` (`0x036c0240`): `12/12` exact matches (`0%` error)
  - `findBestFit` (`0x036bf014`): `10/10` exact matches (`max err = 1.46e-14 cm`)
  - `BallBallImpulse` (`0x02cbd058`): `5/5` exact matches (`max err = 6.36e-14 cm/s`)
  - `BallCushionImpulse` (`0x02cbd304`): `6/6` exact matches (`max err = 0.00e+00`)
  - `FrictionProperties` (`0x02e46a8c`, `.bss` `0x4e7fc50=2.5`, `0x4e7fc58=2/7`): `21/21` exact matches (`max err = 0.00e+00`)
  - **3D Spin & `CustomPhysicsLoader`**: Verified follow/stun/draw separation (`-21.0 < 18.3 < 39.1 cm`), elevated swerve lateral deflection (`+14.06 cm`), and rectangular/circular `PhysicsArea` friction overrides (`mud -41.5 < std 55.3 < ice 115.6 cm`).
- **Aim Advisor Latency**: Active-ball safe-step adaptive integration + early foul abort keeps full 16-ball planning around `~29 ms` median (well under the `50 ms` real-time budget), direct layouts around `~11 ms`, and forced 1-cushion bank searches around `~17 ms`.
- **AutoQueue Timings**: [autoqueue_planner.py](file:///C:/Users/acera/Downloads/Projects/aim/smarter_aim/autoqueue_planner.py) enforces human-like log-normal delays strictly inside `35–120 s` (200-match check: `min=35.0 s`, `median=67.9 s`, `mean=69.9 s`, `max=120.0 s`, rotating across all 4 configured table tiers).
