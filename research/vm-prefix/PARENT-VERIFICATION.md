# Parent verification — bounded VM prefix

## Accepted result

Under the prior **synthetic non-null class and allocation model**, the
`0x0107` unit writes full 64-bit zero to `regs[1]`, clears its flag, and
advances the VM stream pointer by two bytes. Unit `0x109c` then consumes
`0x06c5` and `0x0003` as operands, rather than dispatching them as new units.
It calls resolver RVA `0x127eec`.

Execution stops before the cache load at PC `0x127f1c`. The eight-byte target
at RVA `0x17b530` is BSS: its file backing does not exist and its live value is
**UNKNOWN**. Neither the cache-hit nor cache-miss path is claimed. The class,
object-array and cleanup results are explicit emulator sentinels, not observed
Android/JNI returns. No original Java/Dalvik body was reconstructed.

## Independent parent rerun

The parent examined the analysis and emulator code, then ran:

```text
python research/vm-prefix/validate_evidence.py
# exit 0: 164 static and 371 emulated target-instruction records checked,
# three dispatch/resolver slots, three PT_LOAD mappings, and 21 UNKNOWN suffix
# records checked against the hash-pinned original APK/ELF.

python research/vm-prefix/verify_parent.py
# exit 0: separately invoked both underlying analysis scripts (both exit 0),
# independently matched instruction bytes and PT_LOAD offsets, recomputed
# RELA addends and target mappings, checked boundaries, and rejected guessing
# cache state or synthetic results as actual Android/JNI values.
```

Machine-readable parent results are in `parent-validation.json`. The two
rerun console transcripts are `parent-analyze_prefix.log` and
`parent-emulate_prefix.log`. `parent-evidence-sha256.json` records the
static and emulated JSON hashes obtained after those runs.

`verify_parent.py` is separate from the child's validator. During its
development it failed with exit 1 while an expected child field was absent
from an intermediate version, when range count was incorrectly compared to
the instruction sum, and when the stop-before-execution cache load was treated
as an executed instruction. Those checks were corrected; the final two
commands above actually returned 0. No game/APK behavior test is represented
by those Python passes.

There is no ADB, Android-process, network, original-method execution, or
Miniclip anti-ban verification in this checkpoint. `0x115c3c` was initially
suggested as a wrapper candidate but is not accepted: a separate bridge
investigation is checking its exact containing wrapper and stream rather
than treating it as an entry symbol.

Parent thread: `3bf3cae1-c498-4e98-9ac7-c792b5b2ac81`.
Child result was accepted after these checks; child itself made no commit.
