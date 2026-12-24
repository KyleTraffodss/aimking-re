# Next field metadata and primitive JNI helper — static proof

## Scope and result

The target stream's next raw payload is `0x0028` with following pool operand
`0x019b (411)`. It is **not** a literal constant. The real handler normalization
and raw DEX/native resolver contents identify another field operation. This report
is based on file-backed bytes, not on fabricating a field-result object.

## Native and DEX facts

- The normalized stream unit selects handler `0x129a68`, whose bit extraction and
  load use **r0** as source. The original code reads the next code unit `0x019b`
  and calls the same field-resolver family used in the prior handler. Additional
  instructions choose destination **r0** and the original descriptor entry at
  `0x153710`.
- Native metadata entry is **`0x86770 = 0x8542c + 411*12`**. Raw bytes are
  `2a0100003900000079020000`. These selectors decay to owner
  `com/core/loadering/guest/Oo0OOo$IIi1i`, field name **`IIi1i`**, type **`Z`**.
- The root `classes.dex` field-ID table matches exactly one combination of that
  owner, name and type: **DEX field ID 35580**. Owning class-data independently
  stores its instance declaration in `encoded_group=instance` with access flags
  **`0x11` (public final)**. Native pool operand **411** does not equal DEX ID
  **35580**; they identify distinct native/VM metadata domains.
- Relocation `0x153710` points to native `0x12f784`. Its `ldr x3, [x8,#0x300]`
  and `br x3` prove the vtable slot's address. The official JNI interface
  declaration gives that slot as **`GetBooleanField +0x300`**.
- This corrects an initial wrong label in an unaccepted draft: JNI
  `GetByteField` is `+0x308`, not `+0x300`. The implemented checker asserts
  the two different slots instead of relying on remembered JNIABI. The official
  header is OpenJDK commit `2c90cf519f15c4e118f7f76c27f95e04032eaf49`, SHA256
  `42330664d1cccf2e4aa7b46e38674a1598f57a9822923aabdeb45649cb25842b`.

## Runtime qualifier

The previous object-field result r0 is still not recovered. Consequently this
new operation has **not been executed through a live JNI invocation**. No object
field or boolean value is returned or stored, no nullness/type claim is made for
the runtime object, and no business/game feature is inferred from the public
boolean field declaration. The original getter instructions identify a structure,
not observed Android state.

`next-field-evidence.json` hashes the original APK/ELF and header and records all
relevant selectors, DEX IDs, native addresses and explicit non-execution flags.
Full original Java/Dalvik bodies remain **0/1412**.

## Files and verification

Added `analyze_next_field.py` and `next-field-evidence.json`, with this report.
The script directly parses the bounded native selector, original DEX field table
and class-data, native helper relocation/instructions, and the public JNI header.
It caches a hash-verified header under `$TMPDIR`; this is an offline/static binary
analysis, not a game execution or APK rebuild.

`python -m py_compile research/vm-frame/analyze_next_field.py research/vm-frame/analyze_field_meta.py`
exit **0**. `python -X utf8 research/vm-frame/analyze_next_field.py` exit **0**.
The earlier single-entry decoder and all previously accepted conditional bytecode
paths remain valid; no original APK, production Java or release artifact was
changed.

Future symbolic execution that passes this point would require an explicitly
labeled hypothetical prior object-field result. Such a future value must not be
presented as recovered runtime state.
