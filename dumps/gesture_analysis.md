# AimKing 3.6.8 gesture interface

The only references to these names in both smali trees are declarations in
`v5work/smali1/com/aimline/pro/norecord/BallDataNative.smali`, lines 35 and 38.

| Static native method | Java argument types in order | Return type |
| --- | --- | --- |
| nativeRealGestureClaim | long, long | boolean |
| nativeRealGestureReport | long, long, int, float, float | void |

The declarations give no parameter names, clock source, time units or interpretation
of the boolean. The native state transitions, proposed field meanings, initializer
and default timeout remain unverified. No Java timeout setting is evident here.

For device comparison, use the same app build and repeat the same manual gesture
on each device. Record refresh rate, touch duration and time to visible response
from a screen recording with touch indicators enabled. Report the recording frame
rate alongside the results. Visible delay includes rendering and cannot establish
the native timeout.

## Compatibility test record

Record one row per trial. Use the same visible start and response events
across devices. Calculate delay in milliseconds as
`1000 * (response frame - start frame) / recording fps` for constant-rate
video. For variable-rate video, subtract the frame timestamps instead.
Mark missing responses separately so they do not count as zero delay.

| Device | Refresh Hz | Recording fps | Start frame | Response frame | Delay ms | Outcome |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| | | | | | | |

## Native analysis (verified by disassembly)

`nativeRealGestureClaim` (0x2a16fc) and `nativeRealGestureReport` (0x2a12a4)
operate on the singleton at 0x5fcbd0 (getter 0x2a03d8).

| Offset | Type | Meaning |
|---|---|---|
| +0x28 | u64 | gesture id (arg1) |
| +0x30 | u64 | gesture seq (arg2) |
| +0x38 | u32 | mode (4/7/8/-1) |
| +0x3c | u32 | state (must be 4 for claim) |
| +0x48 | u32 | busy flag (must be 0) |
| +0x4c/+0x50 | f32 | last x/y |
| +0x60..+0x64 | u8 | claim/report flags |
| +0x98 | f64 | **claim deadline** = now_seconds + 0.25 |
| +0xa0 | u8 | enabled flag |

Claim check (0x2a1770-0x2a17a0): `now = clock()/1e9`; if `now > [obj+0x98]`
return 0, else set `[obj+0x60]=1` and return 1.

Report (0x2a10b8-0x2a10f0): `[obj+0x98] = now + 0.25` (instruction at
0x2a10d4 is `fmov d1, #0.25`, word 0x1e6a1001).

Patch: `patch_gesture.py` replaces 0x2a10d4 with `fmov d1, #1.0`
(0x1e6e1001) or another window from the table. File offset = 0x2a10d4
(.text vaddr == file offset).
