# Native conditional destinations after the chosen Boolean input

## Proven destination calculation

This bounded experiment extends the separately chosen model Boolean 0 and 1
through the original native constant and conditional instructions. It proves
**two different VM code-pointer computations**, not a real application condition
or a reconstructed Java conditional statement.

Both cases start at stream pointer `0xad0f4` after original handler `0x1286d4`
actually stores `const/4 v1,#2`. The next raw payload is `0x006c`; its native
handler `0x1290e0` loads r0 and executes `cbz w8,#0x128fc8`.

### Chosen model value 0 — relative branch

- At `0x128fc8`, native executes **`ldrsh x8,[x27,#2]`**.
- At `0x128fcc`, it updates **`x27 = x27 + (x8 << 1)`**.
- The actual little-endian signed operand is `0x0012 = +18` (16-bit signed).
- The native stream pointer therefore becomes
  `0xad0f4 + 18*2 = **0xad118`**.
- Native reads payload **`0x1007`** at that new pointer, finds normalized
  dispatch index `0x07`, and loads handler **`0x1286d4`**.
- Execution stops before **`br x8` at `0x128fdc`**. The handler has not been
  entered in this phase. That payload can be statically decoded with the
  previously checked four-bit formats as **candidate `const/4 v0,#1`**, not an
  already executed instruction or an application Boolean outcome.

The resulting trace has **317 original ARM64 instructions**.

### Chosen model value 1 — sequential advance

- CBZ is not taken for the chosen nonzero model value.
- At `0x1290ec`, native executes **`ldrh w23,[x27,#4]!`**.
- This advances **four bytes / two 16-bit units**, from `0xad0f4` to
  **`0xad0f8`**, passing over the relative operand at `oldPointer+2`.
- The next payload is **`0x00b1`**, with dispatch target **`0x1286fc`**.
- The relative-jump operand is not used for a jump on this route.
- Execution stops before **`br x8` at `0x1290f8`**, before that destination
  handler runs. Its operation semantics remain **UNKNOWN**, not a guessed const,
  Java `if`, SDK or game decision.

The resulting trace has **315 original ARM64 instructions**.

## What the evidence does and does not establish

Each trace contains the same 12 modeled/gated callback/cache events as the prior
conditional run. No actual class, field ID/value, object type, lifecycle or
`GetObjectField`/`GetBooleanField` invocation on Android is supplied. Input 0 or 1
is explicitly synthetic, and native helpers act on selected opaque placeholders
under guarded models. The actual flag and object contents remain UNKNOWN.

Relative/sequential addressing is proved from the original instructions and
actual emulated pointer/load state. The outgoing handler targets are visible but
deliberately not followed here. Even the known constant instruction format from
an earlier handler must not be mistaken for full original-DEX opcode recovery:
these are native structural observations in a protected virtual interpreter.

Neither case means King MC uses a corresponding game flag with that value, nor
establishes any SDK, networking, anti-ban, business or signing behavior. Complete
original Java/Dalvik recovery remains **0/1412**. These are overlapping
conditional prefixes, not additive original method totals.

## Artifacts and verification

- `probe_nested.py` gains an opt-in `--follow-branch-offset` mode, requiring
  the explicit Boolean and follow-control settings. Previous modes remain valid.
- `target-branch-0.json` and `target-branch-1.json` hold distinct traces and
  terminal state.
- `verify_branch_destinations.py` independently compares every trace instruction
  against the pinned original ELF, recomputes each stream destination from the
  signed/original instructions, checks model values/flags/events and guarantees
  the outgoing dispatch is not executed. It first re-runs the previous complete
  conditional suite.
- `branch-destination-validation.json` contains the resulting PASS evidence.

Relevant Python compilation and
`python -X utf8 research/vm-frame/verify_branch_destinations.py` exited **0**.
No original APK, production Java, native library or release artifact was
modified; no Android runtime/game was executed. Only research parsing,
conditional emulation and source/evidence documentation changed.
