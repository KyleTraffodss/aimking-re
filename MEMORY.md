# AimKing Working Memory & Evidence Rules

## Permanent working agreement

- Work in `C:\Users\acera\Downloads\Projects\aim-aim`; do not damage unrelated files or applications. Migration from `C:\Users\acera\Downloads\Projects\aim` is user-requested, but must preserve live Git/worktree integrity and never overwrite divergent work blindly.
- Read `NOTES.md` and this file at session start. Update both after verified changes and after important evidence-backed discoveries. Keep the source and current task clear.
- Every change, discovery, or behavior claim requires inspectable evidence: a source citation, artifact/hash, exact command and exit code, binary mapping, or measured runtime observation. UNKNOWN must stay UNKNOWN. Never invent offsets, signatures, prototypes, runtime results, or detection guarantees.
- Internet and subagents may be used freely when useful. Parent must review delegated findings. Public downloads require hashes; no credentials or private data may be sent to third-party services. GitHub uploads are restricted to private repository `KyleTraffodss/aimking-re` as requested by the user.
- After relevant verification, commit and push to `origin/main`. Update corresponding release APKs with `--clobber` only after actual build verification. Always keep `NOTES.md` in the same changeset as the change it documents.
- Preserve all existing project hard invariants. No claim of zero ban risk, working anti-cheat bypass, full decryption, or in-game success without the actual matching evidence.

## Verified state — 2026-12-24

- Latest pushed checkpoint of the feature/baseline: `8ad5e95198e51797c8ee92090a40cff0f1862e43` (verified remotely). `02f67cf` remains the earlier physical-identity restoration commit. The cache, migration evidence, and NMM updates are next pending bookkeeping, not a clean-worktree claim.
- Current UNKNOWN/veto work: `SmartAutoQueueBrain` prevents UNKNOWN data from training conditional win/break models, invalidates break adjacency after UNKNOWN, persists a consecutive-observation chain, and requires four valid adjacent observations before posterior steering. Four is a local policy choice, not a game/server constant.
- `AqTuner` rejects blocked/no-valid-table decisions before table-index shifting. A table veto uses a bounded cooldown and `enabled:false`, without emitting a negative one-bit mask. Empty explicit masks and blocked SHIELD/EV fallbacks are rejected. Match-count quarantine is not said to expire while paused.
- Latest completed regression run: `python tests/run_all_audits.py`, with **666/666 passing** (36 UNKNOWN/veto + 118 Fortress + 438 human + 25 v21 + 49 smart). Synthetic benchmark: 10,000 ticks in 55.91 ms. Synthetic 20×100-match simulation: 19/20 profitable, 0/20 ruined for Smart Brain. These are offline results, not in-game or ban-safety guarantees.
- `build_v23.py` was repaired to package all generated classes into `classes3.jar` before D8, avoiding Windows command-line length limits. Base APK/tool inputs were copied (without overwriting) into the current project's ignored `releases/` and `tools/` trees. `python build_v23.py` completed with **exit 0**: cached primary `168fa772eb023b5b` matches all input hashes, and current `releases/AimKing-free-v23-apex-signed.apk` (**27,445,991 bytes**, SHA-256 `917e745c7d5818db73e4209b294f72cb86be06e84c3257017bf1d20bc7eebb38`) passed zipalign and v1/v2/v3 verification. Independent `apksigner verify` also returned 0. `tests/build_cache_audit.py` passed **5/5**, including input-mismatch and corruption rejection.

## Reference-APK evidence and limits

- Unmodified APK reference: `C:\Users\acera\Downloads\king-mc-3.6.8.apk`, SHA-256 `e0826416ffbce2d4286dec9d50c61f44369db2df477c7f976d76d304ae0fe0bd`.
- Its original ARM64 `libcrashlytics.so` uses `SHT_NOBITS` for major implementation sections. Static reading alone cannot recover those bytes. Loaded equivalent-looking code in a modified APK is not a byte-for-byte substitute for the original.
- Independently verified packed-header bytes at file offset `0x14ede0` are literal `VMZ3LZM2` (`56 4d 5a 33 4c 5a 4d 32`). Loader recovery is ongoing in delegate threads. Do not call it `VMZ2`, claim complete decoding, or infer an encryption algorithm just from marker names.
- Actual installed device snapshot previously verified: `1ac58f3119facba6eb3c8acd54fddf28e70380854f549d574b1f42ccfdbc6ec5`, an older build before current edits. The offline-built APK SHA-256 is `917e745c7d5818db73e4209b294f72cb86be06e84c3257017bf1d20bc7eebb38`; no new APK is installed or verified in-game. The previous device snapshot remains the older `1ac58f3119facba6eb3c8acd54fddf28e70380854f549d574b1f42ccfdbc6ec5`.

## Validated NMM and migration findings — 2026-12-24

- `research/nmm-recovery/` preserves the bounded NMM report, full method/class maps, primary ordinary-JNI map, and validator. Parent re-ran `final_validate.py` with Androguard 4.1.4, exit **0**. It matches **1,412 unique declarations across 298 class registrations**, with zero DEX-versus-map differences. Of those registrations, **no original pre-transform Java/Dalvik method body has been recovered**. Subtracting 1,412 leaves no reconstructed body; the registration itself is not that body.
- Separate bodiless-native counts are **41 ordinary primary JNI declarations**, **3,787 mcore native declarations**, and the **1,412 NMM declarations**, totaling **5,240**. Do not use the outdated 2,910 number or imply that all 5,240 belong to NMM. `classes.dex` has 692 native/bearing class declarations; classes2 has 761. VM interpreter/registration layouts are established, while method-stream and opcode semantics remain unresolved.

## Completed release and migration checks

- Latest six-suite regression output is **671/671** (cache 5, UNKNOWN/veto 36, Fortress 118, human 438, v21 25, v20 49, plus static guards). A later full normalized `python build_v23.py` used validated cache `5901f2af43bd55db` and returned **0**. The final APK remains SHA-256 `917e745c7d5818db73e4209b294f72cb86be06e84c3257017bf1d20bc7eebb38`.
- `gh release upload ... v23-apex ... --clobber` succeeded: **exit 0** after one transient DNS failure and retry. GitHub asset digest is identical to the local SHA-256. The previous older device snapshot is still `1ac58f3…`; no new APK is declared installed or runtime-verified.
- `python -u research/migration/verify_migration.py --source C:\Users\acera\Downloads\Projects\aim` returned **0**. It validates **19,269/19,269 source hashes** and archives exactly **111 divergent originals**. `research/migration/verification.json` records `cleanupPerformed=false` and the explicit regenerated `idsig` after later signed builds. Source did not change since the manifest was generated.

### Bounded native-loader evidence and remaining original-code gap

- `research/native-loader/` preserves the independently checked constructor proof and section captures. Parent ran `finalize_results.py`, receiving **0 / `FINAL_RESULT_GATE=PASS`. Exactly **117 CRC** comparisons matched, with no invalid-CRC or unhandled-syscall events; **5,036,084 bytes** were recovered across four sections. The partial ELF is SHA256 `3eb3a4e154774683e67613e8196c7661ceea8331ed499dbeedb226da36dcdfc8`.
- This is an isolated Unicorn `DT_INIT` trace with modeled syscall/import behavior, **not Android linker, actual JNI, or game validation**. The literal `0x87e054` return was not executed; a nonzero indirect branch and thunk return reached the harness sentinel. Read `research/native-loader/README.md` for exact model boundaries and contents.
- Both bounded workers confirmed **the old `C:\Users\acera\Downloads\Projects\aim` directory is unnecessary**. Full original pre-transform Java decoding is still **0/1,412**; VM semantics remains separate open work. A new bounded phase `42857e35…` investigates that with exact artifact evidence. Never report full KingMC recovery or Miniclip anti-ban equivalence from this partial ELF.

### Migration cleanup (completed)

- The old checkout `C:\Users\acera\Downloads\Projects\aim` has been removed after the full **19,269/19,269** integrity check passed, both bounded workers explicitly cleared its dependencies, and both archive blobs were verified in Git. Actual result: `OLD_ROOT_PRESENT_AFTER=False`. Its measured inventory was **19,884 files / 892,823,498 bytes**, including 615 Git metadata files; this is raw content size, not an asserted precise disk-free delta.
- Current work remains exclusively in the independent `C:\Users\acera\Downloads\Projects\aim-aim` repository. Its usable working files, Git refs, private evidence archives, build cache, APK, and tools are present. `_work` and `.migration` staging created by this thread were deleted after preservation. `research/migration/verification.json` records `cleanupPerformed=true`, verifier exit 0, and archive/hash provenance.
- Complete original Java/Dalvik recovery is still **0/1,412**, so the broader King MC recovery request remains open. The bounded VM-stream/opcode phase `42857e35…` continues from the new checkout; it must not rely on source deletion or claim Android/game validation without actually observing it.

### New VM evidence and independent constructor reproduction

- `research/vm-semantics/` now contains an independently checked **56-byte (28-code-unit)** raw VM stream across `[0x91d1a,0x91d52)` and its 27 unresolved prior units `[0x91d1a,0x91d50)`. Its raw SHA-256 is `7a61a023876d6ee6ad2bf0ba9601c37b8bc911e9476f2121fe25ed03984c074c`. Terminal `0x03b3` dispatches to `0x12836c`; two bounded 40-instruction Unicorn tests return full `regs[3]` as `x0`. This proves only the sampled stream boundary and that terminal path, **not an original Dalvik body, generic opcode name, or full reachability**.
- Parent reran all four VM validation commands; actual exits are **0**, including Androguard and two isolated terminal cases. Read [VM evidence](research/vm-semantics/REPORT.md) for exact model setup and limits. The **0/1,412 original-bodies** census remains unchanged.
- The temporary original CRC buffer directory was not available by the time I tried to retain it. `research/native-loader/tools/reproduce_constructor.py` re-extracted the hash-checked official library and reproduced **117/117** identical buffer identities and matched control observations (exit 0). `research/native-loader/tools/verify_crc.py` then directly recomputed every CRC from the bytes: **117/117 valid**, both from the reproduced capture and from the newly retained canonical data in `research/native-loader/primary/crc-inputs/`. See `research/native-loader/reproduction/README.md` for the bounded, offline-only limit and commands.
- Original VM stream semantics are not finished merely because native CRC and bytes reconstruct. Entry-pointer advancement, operand lengths, resolver behavior, and `regs[3]` provenance are needed for a devirtualization claim. All identity-sensitive offsets remain provenance-qualified, and the record distinguishes file offset versus RVA.

## Active work / migration guardrails

- Native-loader and protected-Java recovery remain open delegated tracks; accept only measured results and retain unresolved cases explicitly.
- `C:\Users\acera\Downloads\Projects\aim-aim` is now the independent repository (`core.bare=false`, branch `acera/aim`, remote only `KyleTraffodss/aimking-re`). Its mirror contains all original refs (`main=012a41dd`, `acera/aim=02f67cf`), and `switch_workspace` confirmed the binding. The old `Projects\aim` is retained pending complete migration verification and the last native-loader worker's explicit old-path dependency clearance; user authorized cleanup after that, not unverified deletion.
- Migration measurement: **19,102 copied source-only files**, **56 identical at migration**, and **111 divergent originals kept in `research/migration/primary-conflicting-files.zip`** for **19,269 total source files**. This replaces the earlier 19,104/109 snapshot. Every source digest was compared; newly copied destinations matched at migration, and the archive has valid CRC. Old source is retained while the last loader worker has activity, and no duplicate `com.akfree.AqTuner` exists: direct DEX parsing resolved that only classes3 defines it.

- Temporary ADB/install snapshots and unrelated laptop/application data are not project sources to upload. Commit only relevant, classified project material. Do not commit ignored keystores unless the user specifically authorizes their contents separately.
