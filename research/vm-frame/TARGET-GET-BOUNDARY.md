# Target object-field: native prefix solved without inventing a field value

## Result in one sentence

Under explicitly opaque class/field-identifier inputs, original native code reaches the
branch **before** `GetObjectField`; neither that call nor a returned field value is modeled.

## Independent validation

`python -m py_compile research/vm-frame/probe_nested.py research/vm-frame/verify_target_get_boundary.py`
and `python -X utf8 research/vm-frame/verify_target_get_boundary.py` both exited **0**.
The latter re-runs the complete prior field/prefix validation and then checks all **162**
recorded ARM64 instructions against the pinned original trampoline ELF.

The emitted artifacts are `target-get-boundary.json` and
`target-get-boundary-validation.json`. They use the same verified stream and frame:
`0xad0e6`, 471 code units, with x1..x6 mapped to r20..r25. These overlapping
instruction counts are not additive code-coverage totals or source-body recovery.

## What is proven from the real native code

- Before this field operation, the native `NewLocalRef` handler copies r20 into
  **r12** and sets reference flag 12; that preceding unit uses the single conditional
  opaque-alias input already validated in the 59-record prefix.
- Field resolver operand is **0x0105 (261)**. The raw file-backed metadata entry at
  `0x86068` and the original root DEX establish owner
  `com/core/loadering/guest/IliL1`, name `liI1lll11`, and type
  `Lcom/core/loadering/guest/Oo0OOo$IIi1i;`.
- Root DEX declaration is a private **instance** field with ID **30712** and flags
  **0x2**. It is unrelated numerically to native resolver selector 261.
- The resolver selects **`GetFieldID (+0x2f0)`**, with static-field ID lookup
  `+0x480` unselected in this path. The synthetic continuation receives an opaque
  token `0x372100`, not a real `jfieldID`. `0x127d40` then invokes the class-local-
  reference deletion slot (`+0xb8`), which the model only no-ops for that exact
  class sentinel. No native object memory is released.
- The original resolver stores that token in its metadata field-ID cache slot,
  returns it, and the caller obtains the helper through descriptor slot
  `0x1537b8 → 0x12f880`.
- That helper loads **`GetObjectField (+0x2f8)`**. The probe stops before the
  indirect `br x3` at `0x12f888`, with receiver from r12 and the token in x2.
- The actual caller of the descriptor's `+0xc0` helper is **`0x129a54`**, not
  the neighboring code at `0x129aa8`. The earlier NewLocalRef callback uses
  `0x12fbb8`; its real continuation is `0x128550`. Validator expectations use
  these observed bytes instead of forbidding that real original dispatch.
- With no field read allowed, **r0 remains 0 and its reference flag remains 0**.
  This is not a recovered field value: it is deliberately unchanged initial model
  state and must not be presented as a successful null result or object instance.

## Conditional, non-Android inputs

The original ARM64 bytes are fetched from the pinned APK library and executed in
Unicorn. **No Android JNI function is called.** Four small, mode-specific conditions
allow this particular transition to be examined:

1. one `NewLocalRef` opaque alias from x1's measured frame slot;
2. one `FindClass` class sentinel only for the original metadata owner string;
3. one `GetFieldID` opaque token only for the exact owner/name/descriptor already
   independently checked in the pinned original DEX and ELF;
4. one `DeleteLocalRef` no-op for that class sentinel only.

The probe does **not** model Android class initialization, classloader behavior,
object identity, real JNI handles, cache contents from a device, reference lifetime,
the actual getter, an exception, or the later Java method's meaning. Class
sentinel, token, and other opaque addresses are labels internal to this model.

## Not completed

`GetObjectField` is unexecuted; no real `jfieldID` was obtained, and no object
field was fetched or assigned. Full original Java/Dalvik body reconstruction remains
**0/1412**. The target stream remains a 471-unit target, not a recovered complete
method. Nothing proves SDK, Miniclip, network, anti-ban, or game behavior.

No original APK, production Java, native library, signing, or release artifact has
changed. No ADB, Android, or game execution was performed.
