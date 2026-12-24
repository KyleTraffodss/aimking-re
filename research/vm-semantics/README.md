[EPHS]
# Bounded VM semantics evidence

Read `REPORT.md` for the complete target-specific stream and opcode-semantic
proof, exact address spaces, reproducible commands, and unresolved paths.

## Key artifacts

| Artifact | Purpose |
|---|---|
| `REPORT.md` | Bounded analysis, evidence facts, tests, and remaining unknowns. |
| `verify_method_stream.py` | Read-only APK/ELF/DEX reconstruction and strict static assertions. |
| `result.json` | Exact method association, context, 256 handler locations, stream, and terminal semantics. |
| `target-method-stream.bin` | 56 bytes, 28 encoded little-endian 16-bit units, no inferred Java transform. |
| `target-wrapper-aarch64.txt` | Full target wrapper through the resolved `ret` and canary-failure tail. |
| `terminal-handler-aarch64.txt` | Target interpreter entry, terminal handler, and epilogue disassembly. |
| `emulate_terminal.py` | Isolated terminal-unit execution with explicitly modeled state. |
| `terminal-emulation.json` | Two 64-bit results and full bounded execution/memory traces. |
| `rerun_androguard_validation.py` | Runs the prior validator unchanged while redirecting its output here. |
| `independent-androguard-validation.json` | 1,412 original bodies still unrecovered; runtime tested is false. |
| `validation-record.json` | Final subprocess commands, stdout/stderr, versions, and exit codes. |
| `SHA256SUMS.txt` | Recalculated hashes of the bounded deliverables. |
| `nmmp-c750a945ade66f85550bb233a832fa000295ef6f.zip` | Pinned public reference archive, SHA-256 recorded in the report. |

The official APK was read only. No real game, Android process/linker, or ADB
was used. No commits or publications were made. Only this directory was
intentionally written by this subtask.
