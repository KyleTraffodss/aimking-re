# AimKing Working Memory & Evidence Rules

## Permanent working agreement

- Work in `C:\Users\acera\Downloads\Projects\aim-aim`; do not damage unrelated files or applications. Migration from `C:\Users\acera\Downloads\Projects\aim` is user-requested, but must preserve live Git/worktree integrity and never overwrite divergent work blindly.
- Read `NOTES.md` and this file at session start. Update both after verified changes and after important evidence-backed discoveries. Keep the source and current task clear.
- Every change, discovery, or behavior claim requires inspectable evidence: a source citation, artifact/hash, exact command and exit code, binary mapping, or measured runtime observation. UNKNOWN must stay UNKNOWN. Never invent offsets, signatures, prototypes, runtime results, or detection guarantees.
- Internet and subagents may be used freely when useful. Parent must review delegated findings. Public downloads require hashes; no credentials or private data may be sent to third-party services. GitHub uploads are restricted to private repository `KyleTraffodss/aimking-re` as requested by the user.
- After relevant verification, commit and push to `origin/main`. Update corresponding release APKs with `--clobber` only after actual build verification. Always keep `NOTES.md` in the same changeset as the change it documents.
- Preserve all existing project hard invariants. No claim of zero ban risk, working anti-cheat bypass, full decryption, or in-game success without the actual matching evidence.

## Verified state — 2026-12-24

- Last completed and pushed commit before current open edits: `02f67cf2cfd6e253a14534c478a4d5b381c21af1`. It restores physical identity channels and validates those changes in offline checks.
- Current UNKNOWN/veto work: `SmartAutoQueueBrain` prevents UNKNOWN data from training conditional win/break models, invalidates break adjacency after UNKNOWN, persists a consecutive-observation chain, and requires four valid adjacent observations before posterior steering. Four is a local policy choice, not a game/server constant.
- `AqTuner` rejects blocked/no-valid-table decisions before table-index shifting. A table veto uses a bounded cooldown and `enabled:false`, without emitting a negative one-bit mask. Empty explicit masks and blocked SHIELD/EV fallbacks are rejected. Match-count quarantine is not said to expire while paused.
- Latest completed regression run: `python tests/run_all_audits.py`, with **666/666 passing** (36 UNKNOWN/veto + 118 Fortress + 438 human + 25 v21 + 49 smart). Synthetic benchmark: 10,000 ticks in 55.91 ms. Synthetic 20×100-match simulation: 19/20 profitable, 0/20 ruined for Smart Brain. These are offline results, not in-game or ban-safety guarantees.
- `build_v23.py` was repaired to package all generated classes into `classes3.jar` before D8, avoiding Windows command-line length limits. Base APK/tool inputs were copied (without overwriting) into the current project's ignored `releases/` and `tools/` trees. An APK signing run with a 600-second timeout is still outstanding; no current APK hash/release is certified in this memory file yet.

## Reference-APK evidence and limits

- Unmodified APK reference: `C:\Users\acera\Downloads\king-mc-3.6.8.apk`, SHA-256 `e0826416ffbce2d4286dec9d50c61f44369db2df477c7f976d76d304ae0fe0bd`.
- Its original ARM64 `libcrashlytics.so` uses `SHT_NOBITS` for major implementation sections. Static reading alone cannot recover those bytes. Loaded equivalent-looking code in a modified APK is not a byte-for-byte substitute for the original.
- Independently verified packed-header bytes at file offset `0x14ede0` are literal `VMZ3LZM2` (`56 4d 5a 33 4c 5a 4d 32`). Loader recovery is ongoing in delegate threads. Do not call it `VMZ2`, claim complete decoding, or infer an encryption algorithm just from marker names.
- Actual installed device snapshot previously verified: `1ac58f3119facba6eb3c8acd54fddf28e70380854f549d574b1f42ccfdbc6ec5`, an older build before current edits. No current build is installed or verified in-game by the ongoing work.

## Active work / migration guardrails

- Native-loader and protected-Java recovery remain open delegated tracks; accept only measured results and retain unresolved cases explicitly.
- `C:\Users\acera\Downloads\Projects\aim` is the primary checkout; current `aim-aim` is a linked worktree with branch `acera/aim`. Do not physically delete or overwrite the primary `.git` metadata or break this relationship during the requested migration.
- Source/destination inventory must classify same files, divergent files, source-only artifacts, ignored build inputs, and retained metadata before relocation. Preserve all existing local work; migrate or classify it explicitly rather than force-copying older versions.
- Temporary ADB/install snapshots and unrelated laptop/application data are not project sources to upload. Commit only relevant, classified project material. Do not commit ignored keystores unless the user specifically authorizes their contents separately.
