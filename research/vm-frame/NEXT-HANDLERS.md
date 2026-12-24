# Pending native VM handlers after conditional branch resolution

This bounded continuation executes the two handlers that were only reached as
pending dispatch targets in `BRANCH-DESTINATIONS.md`. It keeps the same explicit
model inputs: one chosen hypothetical Boolean result (`0` or `1`), opaque
argument aliases, class sentinels, and modeled field-ID tokens. No Android JNI
call or real game state is observed.

## Inputs and native dispatch

Both cases use the original signed conditional destination proof:

- Input `0` resolves to stream pointer `0xad118`, payload `0x1007`, and native
  handler `0x1286d4` through table entry `0x152ef8 + 0x07*8`.
- Input `1` resolves to stream pointer `0xad0f8`, payload `0x00b1`, and native
  handler `0x1286fc` through table entry `0x152ef8 + 0xb1*8`.

The new `--follow-next-handler` option lets the resolved `br x8` execute, runs
the selected handler, and stops before its pre-indexed next stream fetch. The
earlier branch-destination stop remains unchanged unless this option is given.

## Executed results

### Modeled input 0: `0x1007` -> `0x1286d4`

The trace contains **326** original ARM64 instruction records: the previous 317
branch-destination records followed by 9 executed records:

`0x128fdc br x8`, then handler instructions `0x1286d4` through `0x1286dc`,
`0x1286f0` through `0x1286f8`, and shared store/flag-clear instructions
`0x128470` and `0x128474`.

The handler extracts destination index `0` and signed 4-bit literal `1`, stores
`0x1` into modeled register `r0`, and clears reference flag `0`. Execution stops
before `0x128478 ldrh w23, [x27, #2]!`; the pointer is still `0xad118`, and the
raw next halfword at pointer + 2 is `0x0207`. The same handler was previously
executed for literal-2-to-`v1`; here it actually executes the statically noted
`const/4 v0,#1` candidate under the chosen input-0 model, not an observed app
Boolean.

### Modeled input 1: `0x00b1` -> `0x1286fc`

The trace contains **323** original ARM64 instruction records: the previous 315
branch-destination records followed by 8 executed records:

`0x1290f8 br x8`, then handler instructions `0x1286fc` through `0x128708`,
`0x12871c`, `0x128720`, and `0x128724`.

The handler computes register index `0`, reads the raw signed halfword at
stream pointer + 2 (`0x002f`), takes the zero-flag path, masks it, stores `0x2f`
into modeled `r0`, and clears reference flag `0`. Execution stops before
`0x128728 ldrh w23, [x27, #4]!`; the pointer is still `0xad0f8`, and the raw
next halfword at pointer + 4 is `0x0072`. The Java/Dalvik semantic label for
this handler remains **UNKNOWN**; only its measured native behavior for payload
`0x00b1` under this model is proven.

## Validation

`verify_next_handlers.py` first reruns `verify_branch_destinations.py` (which
preserves the complete older 74/198/226/276/290/312/317/315 lineage), then
reruns both new probes and independently checks:

- every recorded instruction's bytes and disassembly against the pinned
  original APK and ELF;
- that each new trace begins with the exact prior 317/315 branch trace;
- the newly executed handler paths, register/flag outcomes, terminal stop
  addresses, and raw next-stream halfwords;
- that the 12 model-only callback/cache events are unchanged and every
  `actual_android_jni_executed` value is false.

`python -X utf8 research/vm-frame/verify_next_handlers.py` exits **0** with
`python -m py_compile` passing for the modified probe and new verifier. The
results are in `target-handler-{0,1}.json` and
`handler-continuation-validation.json`.

Original protected Java/Dalvik bodies remain **0/1412**. The chosen inputs `0`
and `1` are still hypothetical model variables, never observed game state, and
no Android/game/network/anti-ban behavior is implied.
