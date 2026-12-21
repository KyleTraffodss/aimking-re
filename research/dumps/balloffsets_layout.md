# `BallOffsets` Structure Layout (`AimKing-3.6.8-r372`)

Verified statically against:
- `lib/libcrashlytics.so` (`0x87e100` bypass patch, `0x87f040..0x87f348` and `0x87f378..0x880852`)
- `lib/libgame_dump.so` (live memory dump at base `0x75a001d000`, `VA == file_offset`)
- `dumps/symbols.txt` (7,759 symbols)

## Top-Level `BallOffsets` Memory Map

| Struct Offset | Size | Source in `libcrashlytics.so` | Role |
|---|---:|---|---|
| `+0x040..+0x348` | `0x308` (776 B) | `0x87f040` | 92 non-zero `uint64_t` entries: global `.bss` pointers, ObjC ivar offsets, `.text` function RVAs, `.data` class/selector RVAs |
| `+0x348` | `0x10` | `0x87e148 -> [obj+0x17c0]` | String ptr `"SPECIAL_MODE"` |
| `+0x358` | `0x10` | `0x87e158 -> [obj+0x898]` | String ptr `"MainMenuButton_events_menu"` |
| `+0x368` | `0x10` | `0x87e164 -> [obj+0x918]` | String ptr `"show_event_tier_selector"` |
| `+0x378..+0x1852` | `0x14da` (5,338 B) | `0x87f378` | Extended offsets (155 non-zero runs), UI/menu RVAs, and embedded strings (`+0x082d` 64-hex hash `fc3469bf...180ae`) |
| `+0x1858` | `0x10` | `0x87e17c` (`s2` arg) | Raw `eball_nativedata` string passed as `s2` to `setUnuseData` |

---

## Part 1 (`+0x040..+0x348`) Detailed Mapping

### 1. Global Singletons & Constants (`+0x040..+0x070`, `+0x0f0..+0x0f8`, `+0x1c8`)
Values in `0x4df0000..0x4fcc800` lie in `libgame_dump.so`'s `.bss` (beyond `EOF 0x4dede00`), representing runtime singleton pointers (exact singleton identities require live runtime inspection unless matched in `dumps/symbols.txt`):

| `BallOffsets` | Value | `libgame_dump.so` Match / Status |
|---|---:|---|
| `+0x040` | `0x04e9d258` | **Live-verified (`P00`):** `MainManager*` (`0xb4000076962db710` at `gameBase=0x75a8e90000`) |
| `+0x048` | `0x04f479b8` | **Live-verified (`P00`):** `UserInfo*` (`0xb4000075e5dd5f90` at `gameBase=0x75a8e90000`) |
| `+0x050` | `0x04df5b78` | **Exact symbol:** `s_unique_identifier_ptr` (live value `0x0` in `P00`) |
| `+0x058` | `0x7d11efad07303cca` | 64-bit constant / magic / hash |
| `+0x060` | `0x04f86408` | **Live-verified (`P00`):** `AdsManager*` (`0xb4000076a8ecd490` at `gameBase=0x75a8e90000`) |
| `+0x068` | `0x03a4fa00` | `.text` RVA (near `EAM_openApp+0x510`, unverified ObjC wrapper) |
| `+0x070` | `0x03a510ec` | `.text` RVA (near `method_exchangeImplementations+0x630`, ObjC runtime helper) |
| `+0x0f0` | `0x04fb32f8` | Live value `0x100000000` (non-pointer flag/counter in `P00`) |
| `+0x0f8` | `0x04fcc800` | Live value `0x0` in `P00` |
| `+0x1c8` | `0x04f51d48` | **Live-verified (`P00`):** `UserSettingsManager*` (`0xb400007712818fb0` at `gameBase=0x75a8e90000`) |

### 2. `GameManager` Ivar Offsets (`+0x078..+0x0c0`)
Verified directly against `GameManager`'s ObjC ivar table at `0x444f128..0x444fbf0` in `libgame_dump.so`:

| `BallOffsets` | Field Offset | `GameManager` Ivar | Type | Purpose |
|---|---:|---|---|---|
| `+0x078` | `0x430` | `mTable` | `Table*` | Active billiard table (balls, pockets, cushions, physics) |
| `+0x080` | `0x500` | `mVisualCue` | `VisualCue*` | Active cue controller (aim angle, power, guide) |
| `+0x088` | `0x510` | `mVisualEnglishControl` | `VisualEnglishControl*` | Cue ball spin / English control |
| `+0x090` | `0x550` | `mStateManager` | `StateManager*` | Match & turn state machine |
| `+0x098` | `0x624` | `mGameMode` | `int32` | Current game mode enum |
| `+0x0a0` | `0x798` | `mPocketNominationButtons` / `Table->_tablePockets` | `NSMutableArray*` | Pocket list / pocket nomination buttons |
| `+0x0a8` | `0x418` | `_stateManager` | `MCMenuStateManager*` | Menu state manager |
| `+0x0b0` | `0x528` | `mGameHUD` | `GameHUD*` | In-game HUD |
| `+0x0b8` | `0x558` | `mPlayer` | `PoolPlayer*` | Local player object (opponent is at `+0x560`) |
| `+0x0c0` | `0x428` | `_rules` | pointer | Verified from `GameManager` ivar table (`0x4458368`) |

### 3. `Table` & `VisualCue` Ivar Offsets (`+0x0d8..+0x198`)
Verified directly against `Table` (`0x4940ee0..0x4941438`) and `VisualCue` (`0x4ab0000..0x4ab0800`):

| `BallOffsets` | Field Offset | Verified Class & Ivar | Type | Purpose |
|---|---:|---|---|---|
| `+0x0d8` | `0x3e8` | `VisualCue->mVisualGuide` | `void*` | Visual aim guideline object |
| `+0x100`, `+0x168` | `0x3f8` | `Table->mTableProperties` | `<TableProperties>` | Table geometry, cushions, pocket coordinates |
| `+0x108` | `0x470` | `GameManager->_aimAngleBackup` / `VisualCue` slider | `MCNumber{double}` | Aim angle backup / slider rect |
| `+0x110` | `0x488` | `VisualCue->mPowerSliderInputCancelBottomLeft` | `CGPoint` | Power slider cancel bounds |
| `+0x118` | `0x3f0` | `VisualCue->mPower` | `MCNumber{double}` | Cue shot power |
| `+0x120` | `0x3ff` | `VisualCue->mEnabled` | `char` (bool) | Cue aiming enabled flag |
| `+0x150` | `0x498` | `Table->mBalls` | `NSArray*` | **Array of all `Ball*` objects on the table** |
| `+0x160` | `0x618` | `Table->mVisualTableOrigin` | `CGPoint{double x,y}` | Visual table origin in screen/world coordinates |
| `+0x180` | `0x4c0` | `VisualCue->mDistanceFromTip` | `MCNumber{double}` | Cue tip distance (also near `Table->mBallBallCollisionEvent +0x4d8`) |
| `+0x190` | `0x408` | `VisualCue->_filteredFirstInput` | `char` | Input filter state |

*(Additional `Table` ivars verified in `libgame_dump.so` for physics: `Table +0x400 mBallProperties`, `+0x4a0 mBallsPotted`, `+0x4d8 mBallBallCollisionEvent`, `+0x4e0 mBallCushionCollisionEvent`, `+0x798 _tablePockets`, `+0x7a0 _tableCushions`, `+0x7b8 _combinedBallRadiusSquared`.)*

### 4. `UserInfo` / Cue Stats (`+0x1b0..+0x1c0`)
Verified against `0x49c7d38`:
- `+0x1b0` -> `+0x2dc`: `mSelectedCueId` (`int32`)
- `+0x1b8` -> `+0x2f8`: `mLowSpinRatio` (`int32`)
- `+0x1c0` -> `+0x2fc`: `mHighSpinRatio` (`int32`)

### 5. `Ball` Ivar Offsets (`+0x1d0..+0x228`)
Verified directly against `Ball` (`0x417d7e0..0x417da60`):

| `BallOffsets` | Field Offset | `Ball` Ivar | Type | Purpose |
|---|---:|---|---|---|
| `+0x1d0..+0x1f8` | `0x1c, 0x20, 0x48, 0x20, 0x30, 0x40` | *(superclass physics fields)* | `double` / `MCNumber` | Ball position `(x, y)`, velocity `(vx, vy)`, spin, radius (superclass layout) |
| `+0x228` | `0xa0` | `_notClippingNode` | `CCNode*` | Ball scene node |
| `+0x200` | `0xa8` | `classification` | `int32` | Ball group (cue / solid / stripe / 8-ball) |
| `+0x208` | `0xac` | `state` | `int32` | Ball play state (on table / potted / pocketed) |
| `+0x210` | `0xb0` | `number` | `uint32` | Ball number (`0` = cue, `1..15` = object balls) |
| `+0x218` | `0xb8` | `modified` | `char` | Physics dirty flag |
| `+0x220` | `0xb9` | `movable` | `char` | Movable flag |

### 6. Game Function RVAs (`.text`, `+0x230..+0x2b8`)
Verified directly via ObjC method list xrefs in `libgame_dump.so`:

| `BallOffsets` | RVA | ObjC Selector | Type Encoding |
|---|---:|---|---|
| `+0x230` | `0x036be800` | `getBallByNumber:` | `@20@0:8I16` |
| `+0x238` | `0x037900d0` | `getCueStatsWithBonus:` | `{CueStatsWithBonus=IIII}20@0:8i16` |
| `+0x240` | `0x02f64d68` | `isInGame` | `c16@0:8` |
| `+0x248` | `0x03a43758` | `getCurrentStateId` | `I16@0:8` |
| `+0x250` | `0x02d89270` | `getTurnRemainingTimeForPlayer:` | `f24@0:8@16` |
| `+0x258` | `0x02dc6cfc` | `addPowerAimEventToQueue:` | `v24@0:8{MCNumber=d}16` |
| `+0x260` | `0x02dc6c80` | `addAngleAimEventToQueue:` | `v24@0:8{MCNumber=d}16` |
| `+0x268` | `0x0390eb4c` | `setAimAngle:` | `v24@0:8{MCNumber=d}16` |
| `+0x270` | `0x0390ebd0` | `setPower:` | `v24@0:8{MCNumber=d}16` |
| `+0x278` | `0x02df38fc` | `is9BallGame` | `B16@0:8` |
| `+0x280` | `0x02dfb364` | *(unmatched in ObjC method lists — C++ helper)* | — |
| `+0x2b0` | `0x030ad868` | `getMenuStateId` | `i16@0:8` |
| `+0x2b8` | `0x02db5c80` | `rules` | `@16@0:8` |

### 7. Native Physics Methods on `Table` (Not in `BallOffsets`, Verified in `libgame_dump.so`)
Located in the same `Table` method list as `getBallByNumber:` (`0x49406b0`):

| ObjC Selector | Reflection Entry | IMP RVA | Signature |
|---|---:|---:|---|
| `findBestFit:obeyRespotBounds:checkIfOtherBallsAreInPlay:` | `0x4940730` | `0x036bf014` | `{?={MCNumber=d}{MCNumber=d}}32@0:8@16c24c28` |
| `canBallReachPoint:point:excludedBalls:` | `0x49407a8` | `0x036bff3c` | `c48@0:8@16{?={MCNumber=d}{MCNumber=d}}24@40` |
| `canBallHitBall:ballB:` | `0x49407c0` | `0x036c0240` | `c32@0:8@16@24` |

### 8. `.data` Metadata & Part 2 (`+0x2c0..+0x340`, `+0x378..+0x1852`)
- `+0x2c0..+0x340` (`0x041f8250..0x04cbefa8`) point into ObjC class/protocol/method metadata in `.data` (e.g. `CCNodeEventHandling`, `GameHUDBallCounterProtocol`, `NSDecimalNumberBehaviors`, `enterWithGenericAnimation:`, `setAbsoluteRootNode:`).
- Part 2 (`0x87f378..0x880852`, 155 non-zero runs, 1,173 non-zero bytes out of 5,338) stores additional menu/UI RVAs (`0x0378742c`, `0x037873fc`, `0x0473dc58`, etc.), secondary ivar offsets (`0x0528`, `0x0630`, `0x0770`, `0x0788`, `0x0790`), and the 4 embedded strings (`fc3469bf...`, `MainMenuButton_events_menu`, `show_event_tier_selector`, `SPECIAL_MODE`).
