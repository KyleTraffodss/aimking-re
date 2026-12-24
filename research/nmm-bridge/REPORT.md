# NMM bridge: bounded official-APK evidence

## Result and limits

The corrected candidate is `Lcom/core/loadering/guest/IliL1;->II()V`, native wrapper `0x115c08`, with a seven-unit stream at `0xad494`. The historical `co/rt/o->b68dv0epojwdtwt69md` identity is **not adopted**. The supplied `0x115c3c` is a mid-wrapper instruction (`stp xzr, x1, [x29, #-0x18]`), not a wrapper or stream entry.

No registered `co/ice` or `co/mmw` wrapper was identified. The verified 1,412-row map has no `Lco/`-prefixed class. Neither of the official **root** DEX members contains the queried literals. This does **not** exclude classes in encrypted, nested, or runtime-produced artifacts; those remain UNKNOWN. No Miniclip interception, network stream, or anti-ban behavior is inferred from generic SDK or guest-loader code.

## Exact evidence table

| Item | Direct evidence | Conclusion / boundary |
|---|---|---|
| Input | APK SHA-256 `e0826416ffbce2d4286dec9d50c61f44369db2df477c7f976d76d304ae0fe0bd` | Pinned original input, read-only static work. |
| ELF | `lib/arm64-v8a/libcrashlytics-tranpoline.so`, uncompressed SHA-256 `155d99f3d214b89c46eac32879d51fe25f2c70b3a385a80e90cc1e71f6eedfd0` | Native RVAs are converted via this ELF's `PT_LOAD` segments. No extracted `libreg` provenance is assumed. |
| Official root DEX hashes | `classes.dex`: `0117bf5fa49303c2f7ef763ca9a864d0c92934901112fc5627f69dcb29d27636`; `classes2.dex`: `d9f4de509fc6b47ce4595020df66d86110e2ea814f55585a91403f306d87172a` | Actual member hashes, not inherited tentative hashes. The embedded DEX SHA-1 and Adler-32 checks are recomputed independently in JSON. The APK-member SHA-256 values remain the input identity. |
| Candidate registration | CSV method ID `31178`, `classes.dex`, `IliL1.II()V`, wrapper `0x115c08` | Exact class/method/signature match in the verified map. No `co` name substitution. |
| Candidate record | Record RVA `0x1510e8`, file offset `0x1500e8`; direct R_AARCH64_RELATIVE at slot `0x1510f0` yields addend `0x115c08` | The wrapper binding is **record +0x8**, not +0x10. An exact match against the prior requested +0x10 expectation failed and was not forced. Current-prefix record `0x1502d8` likewise selects relocation `0x1502e0` at +0x8 with addend `0x10d47c`. This checks sparse bindings, not a reconstructed complete class-table layout. |
| Supplied point | RVA `0x115c3c` is mid-wrapper `stp xzr, x1, [x29, #-0x18]` | Not an NMM registration entry or stream address. |
| Wrapper call | At `0x115c68`, `bl 0x14c1e0`; PLT GOT `0x156f78` resolves through ELF import relocation to `vmInterpret` | `vmInterpret` is called with a wrapper-built structure at `x1=sp` and resolver-table argument `x2=0x152ec8`. No fixed 72-byte struct or unattested direct common-entry call is asserted. |
| Candidate stream | `adrp/add` builds `0xad000+0x494`; value stored at `[sp]`. Count `7` stored at `[sp+8]` | Seven little-endian units, 14 bytes: `3b00000007019a40900302115200`; units `003b,0000,0107,409a,0390,1102,0052`. Factual wrapper/body/handoff only. |
| Resolver | RELA `0x152ec8` -> `0x127bd8`. Exact instruction constants give bases `0x84a04`, `0x81088`, and `0x6c6f4` | For input operand `0`, retrieved index is `14`, second offset `0x6a`, resulting string at `0x6c75e` is `B`. This is an exact raw resolver result, **not** a reconstructed Java body or proof that a subsequent candidate handler consumes it. |
| Current prefix cross-check | Verified wrapper `0x10d47c`, stream `0x91d1a`, 28 units, same resolver `0x127bd8` | The current stream's third unit is `0x0285`. Resolver input `0x285` produces index `956`, offset `0x57f5`, string RVA `0x71ee9`, `[Ljava/lang/Object;`. Operands differ; a pointer indexed by a stream operand must not be confused with a table base. |
| Direct target call edge | The emitted `exact_direct_dex_callers` / `external_dex_callers_and_values.direct` arrays contain only the selected target owner's bounded DEX scan result | No prior smali `o0O00Oo` edge was accepted merely by name. Direct target-owner invocation-site query returned no `II()V` edge. This is not an exhaustive caller graph, and caller/runtime-parameter values remain UNKNOWN. No prior smali `o0O00Oo` edge is substituted. The full root-DEX caller graph outside the target owner is explicitly UNKNOWN, not asserted empty. |
| Component/version data | In adjacent `IliL1.LIlilLILiii1(...)`, DEX invokes `com.aimline.pro.client.core.liI1lll11.ooo0oOoo0OO(I,String,I):PackageInfo` and reads `PackageInfo.versionName` three times; the exact instruction block is in JSON | Component/package-version handling only. Its nearby direct method is `o0O00Oo()V`, not `II()V`. Runtime package/version values and any authentication are UNKNOWN. The later `JSONObject`/helper calls do not themselves establish a network request. |
| SDK/network relevance | No co/ice or co/mmw class was recovered from the root data or exact verified registrations. Candidate stream semantics and any HTTP caller were not recovered | Guest-loader, package, JSON, or reflection helpers are not by themselves Miniclip networking evidence. Do not interpret `B` as an SDK package descriptor. |

## Smallest next boundary

Prove the candidate's **unit 0** execution with its actual initial VM/stack state: unit `0x003b` at `0xad494`, its low-selector dispatch, and its effect before advancing PC. Only then determine whether and how operand `0` at unit 1 is supplied to resolver 0. The first handler address for the candidate is UNKNOWN here; no handler is transferred from the different current-prefix stream. Stop at UNKNOWN for any descriptor, original Java method body, return unit, or network behavior until that proof exists.

## Artifacts and reproducibility

- `analyze_bridge.py`: bounded collector. Reads only the official APK, the already verified map and related approved inputs; writes only this directory.
- `bridge-evidence.json`: exact native instructions, method-record relocations, DEX member/query results, component-version helper and direct-caller scan, plus explicit UNKNOWNs.
- `validate_bridge.py`: separate validator; it does not import the collector and does not use Androguard. It reopens the official bytes and checks sparse record bindings, stream and resolver arithmetic.
- `independent-validation.json`: the validator's separately generated checks and negative scope.
- `bridge-evidence.sha256.json` and `bridge-manifest.json`: hash inventory for preservation and comparison.

Commands from this repository root (PowerShell):

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'
python -X utf8 research/nmm-bridge/analyze_bridge.py
python -X utf8 research/nmm-bridge/validate_bridge.py
```

Actual final exit codes and evidence hash are recorded in `validation.txt`. Earlier intermediate failures (guessed identities, hash-base errors, parser-offset corrections and empty caller expectation) are not represented as successful tests. This is a static investigation, not an application build, ADB run, emulator verification, device test, or network capture. No repository documentation, source code, commits, or pushes outside `research/nmm-bridge/` were made.
