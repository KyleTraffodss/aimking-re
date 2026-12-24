# Constant execution and two native control selections after modeled Boolean

## What is proved

Two explicitly separate model cases continue beyond the prior Boolean-store
boundary. They both reach **312 original native ARM64 instructions** and execute
the previously merely decoded **`const/4 v1,#2`** operation.

They then dispatch `0x006c` to native **`0x1290e0`**. Its raw code loads r0 and
uses **`cbz w8, #0x128fc8`** at `0x1290e8`. For the **chosen model Boolean 0**,
the execution stops before **`0x128fc8`**, the zero branch's target. For
**chosen model Boolean 1**, it stops before **`0x1290ec`**, the instruction after
CBZ because a nonzero value does not take that target.

Both paths therefore demonstrate different **native control-flow results for two
explicit model values**. Neither says which result occurs in the actual game nor
implies any functional purpose for that branch.

## Proven native operation

The `0x2107` payload selects handler `0x1286d4`:

- `ubfx x21,x23,#8,#4` selects VM destination slot 1;
- `sbfx w8,w23,#0xc,#4` yields literal **2**;
- `str x8,[x28,x21,lsl #3]` at `0x128470` stores it;
- `strb wzr,[x20,x21]` at `0x128474` clears its reference flag;
- `ldrh w23,[x27,#2]!` at `0x128478` advances one VM unit to `0x006c`.

The two output states preserve the chosen model Boolean in r0 (0 or 1), have
r1=2, and both source reference flags 0. The stream pointer reaches
`0xad0f4` and contains `0x006c` when the conditional handler evaluates it.
No unit subsequent to the branch test is executed in this transition.

This is a conditional `const/4 v1,#2` execution, plus a native CBZ selection.
It is **not** a source-level `if-eqz`, `if-nez` or original DEX opcode identification:
that would require further proven branch-family analysis. It is a precise
native observation under two selected inputs.

## Boundary of the synthetic conditions

The shared root-frame, first NewLocalRef alias, class sentinels, field-ID tokens,
hypothetical first object value and Boolean value remain model inputs, exactly as
in the earlier 276/290-record phases. No additional JNI method or object retrieval
is accepted after that synthetic Boolean input. Cleanup remains the verified
native `0x1537f0→0x12f8d4→DeleteLocalRef(+0xb8)` route with only the prescribed
object/class placeholders.

The model ledger still has the same **12 events** per case; no callback was
invented to force the constant or branch. The real branch's own ARM64 instructions
are checked against the original ELF. Actual classloader, object/type, field ID,
field value, exception status, JNI lifetime and Android behavior are UNKNOWN.

## Validation and limits

`verify_boolean_control.py` first reruns `verify_boolean_outcomes.py`, which
also reruns the earlier primitive/field/static checks and preserves old output
filenames. It then runs the two follow-control probes and independently compares
all **312** instruction bytes/disassemblies per trace. It verifies actual literal
store/clear, next payload/PC, event count, selected model Boolean, final CBZ, and
that the respective outgoing address has not been entered.

Artifacts: `target-follow-boolean-0.json`, `target-follow-boolean-1.json`,
`boolean-control-validation.json`, `verify_boolean_control.py`, this report, and
the updated source/checksum/notes. Prior 290-record traces remain separate and
unmodified in meaning. These shared prefixes are not additive original-method
or unique native-code recovery totals.

Full Java/Dalvik bodies remain **0/1412**. There is no app/APK release change,
ADB, in-game execution, network activity, actual Boolean observation or abstract
original method reconstruction claimed. SDK/Miniclip/anti-ban or other business
semantics do not follow from the raw native control test.
