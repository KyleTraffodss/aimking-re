# Bounded original-loader reconstruction

## What is verified

The original `king-mc-3.6.8.apk` has SHA-256 `e0826416ffbce2d4286dec9d50c61f44369db2df477c7f976d76d304ae0fe0bd`. The local primary library source is independently bound to SHA-256 `120fac9911afb143fbe3f3e6be76892a48d8e502c3b27891a356e28ad054ac82`.

The worker's isolated Unicorn reconstructor executed a specific `DT_INIT` trace with explicitly modeled Linux syscalls and imports. The parent then executed `finalize_results.py`; it returned **exit 0** and `FINAL_RESULT_GATE=PASS`.

- **117/117** `crc_call`/`crc_compared` pairs were independently recomputed with standard CRC32. No observed CRC mismatch, invalid-CRC event, or unhandled syscall occurred. Inputs audited total **7,529,970 bytes**.
- Capture/projection bytes recovered exactly in their declared ranges: `.text` **4,308,860**, `.rodata` **721,356**, `.mytext` **1,516**, and `.plt` **4,352** bytes — **5,036,084 bytes total**. No padding or guessed byte reconstruction is used for these ranges.
- The packaged `libcrashlytics.decoded.sections.elf` is a **partial sectioned ELF**, not a complete regular relocated or equivalent original executable image. Its size is **13,405,464 bytes** and its SHA-256 is `3eb3a4e154774683e67613e8196c7661ceea8331ed499dbeedb226da36dcdfc8`.
- Two captures agree byte-for-byte on those four sections. A structural audit checked **15** ELF program headers and **30** section headers for this partial package.
- The actual return path returned through a thunk relative `0x17359c`, whose bytes are `c0035fd6` (`ret`), followed by the harness sentinel. The **literal `ret` at `0x87e054` was not executed**; `wrapper_return`, `constructor_branch_select`, `constructor_indirect_branch`, and subsequent thunk returns were observed.

See `primary/RESULT.json`, `primary/independent-audit.json`, `decoded-elf-audit.json`, and `decoded-elf-packaging.json` for the exact audited state. `manifest.json` names the retained copy paths and hashes. The original input was read-only.

## What is not proven or recovered

The emulator scope is explicitly not an Android linker test, a real JNI launch, a live-process observation, or game validation. Full VM opcode semantics, exact transform-dispatch semantics, every original VM method body, and relocation/application state outside the observed loader reconstruction remain unresolved or retained—not proven to match Android process behavior.

`primary/final-stream.bin` and the static `vmInterpret` symbol/export and 256-entry relative handler table describe recovered bytes and registration structures; they are **not semantic decoding of the VM's source instruction stream**. All **1,412 NMM-registered declarations** remain without their original pre-transform Java/Dalvik bodies; consult `../nmm-recovery/` for the separate, exact census. mcore and ordinary primary JNI capabilities also must not be assumed to be NMM behavior.

The worker confirmed remaining recovery does **not** require the former `C:\Users\acera\Downloads\Projects\aim` checkout. New discoveries must be tied to the input hashes and captured ranges below, not represented as Miniclip-specific anti-ban equivalence or complete original behavior.

## Original input identity (from the validated report)

- Official APK SHA-256: `e0826416ffbce2d4286dec9d50c61f44369db2df477c7f976d76d304ae0fe0bd`
- Official primary library SHA-256: `120fac9911afb143fbe3f3e6be76892a48d8e502c3b27891a356e28ad054ac82`
- Recovered total input bytes for CRC32 audit: **7,529,970**
- Primary constructor elapsed model time: **188.520 seconds**; diagnostic/model path: **234.679 seconds** (not device timings).
- `verify_precise.py`, `package_precise.py`, `audit_decoded_elf.py`, and `finalize_results.py` all returned **0** in the worker sequence. The parent independently reran the final gate: **0**.
