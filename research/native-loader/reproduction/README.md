# Reproduced bounded constructor and retained CRC inputs

## Measured results

`python research/native-loader/tools/reproduce_constructor.py --apk C:\Users\acera\Downloads\king-mc-3.6.8.apk` completed with exit **0** from the exact original input, after checking both the APK hash and the original primary library hash. Emulated elapsed time was **118.8565740999984 seconds**, not a device or game timing.

It produced **117** CRC call/compare pairs, **0** mismatches, **0** invalid-CRC or unhandled-syscall events. The sequence of context values, lengths, and input buffer SHA-256 hashes is identical to the independently retained original trace. The output control flow reaches the harness sentinel, not a claimed execution of literal `ret` at `0x87e054`.

The temporary worker's capture directory later disappeared. Rather than synthetic replacement buffers, this wrapper re-extracted the exact official APK library and ran its retained reconstructor into this separate `reproduction/` directory. `reproduction-result.json` contains the concrete evidence and `trace.console.txt` contains its output. `../../primary/crc-verification.json` records a second, independent standard-library CRC32 verification of all input buffers **run by the parent**.

## Re-run each bounded proof

From the independent project root:

```powershell
# Reconstruct in the model and check all 117 buffer identities.
python research/native-loader/tools/reproduce_constructor.py --apk C:\Users\acera\Downloads\king-mc-3.6.8.apk

# Verify raw input bytes, lengths, hashes, and standard CRC32 values directly.
# No external temporary folder is needed after buffer retention:
python research/native-loader/tools/verify_crc.py
```

## Files and provenance

- `reproduction-result.json`: measured reproduction result and source hashes.
- `verified-return-run/events.json`: current trace and input-buffer identities.
- `../primary/crc-inputs/`: the only retained canonical set of the **117** independently checked raw buffers (one redundant comparison copy in the reproduction capture was removed **after equality checks**).
- `../primary/crc-verification.json`: parent-recomputed CRC32 verification.
- `libcrashlytics.so`: original input library, staged only for this authorized King MC analysis project. No APK input or production/game code was modified by the study.

The wrapper checks:

- APK SHA-256 `e0826416ffbce2d4286dec9d50c61f44369db2df477c7f976d76d304ae0fe0bd`.
- Original primary library SHA-256 `120fac9911afb143fbe3f3e6be76892a48d8e502c3b27891a356e28ad054ac82`.
- Input-buffer identity with the previously validated trace.
- Counts and known termination conditions, not just process exit status.

## Limits

This is a bounded **Unicorn** reconstruction with modeled Linux syscalls/import behavior—not an Android linker, real JNI launch, live-process inspection, or gameplay validation. The section/decoder package is partial, and full stream dispatch/opcode semantics or pre-transform Java/Dalvik methods remain unresolved. The companion VM study derives one raw stream and one terminal handler path; that is not semantic reconstruction of 27 preceding code units or all other NMM methods.
