# `smarter_aim` Prototype

Offline billiard trajectory planner and AutoQueue diversity scheduler grounded in
the verified `libgame_dump.so` physics methods and `libcrashlytics.so` `BallOffsets`
layout (`dumps/balloffsets_layout.md`).

## Native Physics Mapping (`libgame_dump.so`)
| Python Function (`physics.py`) | Native `Table` Method | IMP RVA |
|---|---|---:|
| `can_ball_hit_ball(...)` | `canBallHitBall:ballB:` | `0x036c0240` |
| `can_ball_reach_point(...)` | `canBallReachPoint:point:excludedBalls:` | `0x036bff3c` |
| `find_best_fit(...)` | `findBestFit:obeyRespotBounds:checkIfOtherBallsAreInPlay:` | `0x036bf014` |

## Modules
- **`physics.py`**: Calibrated 2D/3D billiard rigid-body simulator mirroring native
  `libgame_dump.so` constants (`ball_radius=3.800475`, `pocket_radius=8.0`,
  `restitution_ball=1.0`, `restitution_cushion=0.804`, `rolling_friction=10.878`,
  `min_speed=35.0`, `max_speed=685.0`, exact recessed pockets & jaws), 1:1 mirrors
  of `canBallReachPoint`, `canBallHitBall`, `findBestFit`, `BallBallImpulse`,
  `BallCushionImpulse`, and `FrictionProperties` (`0x02e46a8c`), plus `CueSpinInput`
  3D spin (topspin/backspin/swerve) and `CustomPhysicsLoader` (`RectangularPhysicsArea`
  / `CircularPhysicsArea`).
- **`planner.py`**: Low-latency (`~11–48 ms` on a 16-ball table) shot planner
  evaluating direct ghost-ball shots and physics-compensated 1-cushion bank shots
  across all 6 native pocket aim points, rejecting scratches and early 8-ball fouls.
- **`autoqueue_planner.py`**: Adaptive log-normal human delay scheduler (`35–120 s`)
  with per-tier online EMA cheater-rate learning, automatic tier quarantine,
  cheater-wave desync cooldowns, streak breathers, bankroll guards, and JSON persistence.
- **`verify_live_frame.py`**: Evaluates live on-device `live_frames.jsonl` captures
  against `plan_best_shots` and compares `simulate_shot` predictions to observed post-shot paths.
- **`calibrate.py`**: Unicorn ARM64 emulation verifier comparing native
  `libgame_dump.so` IMPs against `physics.py`, plus latency and AutoQueue checks.
- **`CALIBRATION.md`**: Full `constant -> value -> RVA/emulation source` table.
- **`demo.py`**: Runnable verification suite.

## Run
```bash
python smarter_aim/calibrate.py
python smarter_aim/demo.py
```
