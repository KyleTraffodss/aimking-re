# Nested native frame proof

## Scope and actual checks

`analyze_frame.py` reads the original APK and original `libcrashlytics-tranpoline.so`, verifies their hashes, disassembles the two wrappers, and emits `frame-evidence.json`.

The check completed with exit **0**. It does not run an Android application, JNI or game.

## Caller `IliL1.II()V`

The native `stp xzr,x1,[fp-0x18]` instruction proves:

- `regs[0]` separately initialized to zero;
- `regs[1]` initialized to zero as the first element of the paired store;
- `regs[2]` receives the incoming `x1` as the second element;
- initial reference flags are `0,0,1`.

An older synthetic model set `regs[1]=x1` and left `regs[2]` zero. That was an incorrect initialization of the model, not an observed null Java receiver. It has been corrected. A zero-receiver override is retained only as a clearly identified negative experiment.

## Private native method `IliL1.OoOOoOooo`

The wrapper takes care to preserve `x1` through `x4`. It writes pairs at register-relative offsets `0x30` and `0x40`. Relative to the pointer passed to the interpreter as the flags pointer, four `1` values are stored at offsets 6–9:

```
regs[6] = x1 ; regs[7] = x2 ; regs[8] = x3 ; regs[9] = x4
flags[6..9] = 1,1,1,1
```

These are native region/write relations determined by raw instructions. Actual Java instance identity, argument object life cycles and source-level semantics are unknown. The source flags remain a private native non-static declaration, with no ordinary Dalvik method body.

The next stream is explicitly built as RVA `0xacb68`, with 10 16-bit code units:

```
0704 0705 9d60 9d71 9d82 9d93 0619 039d 0000 0052
```

Other checked import identities are `vmInterpret`, `strlen`, and `__strncpy_chk`. No allocator or deallocator semantics were invented for those calls. The stream's instructions are not assigned unverified Java meanings by these frame checks.

## Reproduction

```powershell
python -m py_compile research/vm-frame/analyze_frame.py
python -X utf8 research/vm-frame/analyze_frame.py
```

The bounded proof uses `PT_LOAD` mappings and actual relocation/import tables, not guessed constant offsets. `python -X utf8 research/string-vm/verify_third.py` also reruns this check plus original two-operation and receiver-boundary checks.

Original full Java/Dalvik body count remains **0/1412**. Production APK and native binaries were not changed. **Not verified in-game.**
