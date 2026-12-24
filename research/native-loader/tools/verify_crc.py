"""Independently recompute the 117 captured CRC32 calls; never execute target code."""
from __future__ import annotations

import argparse
import binascii
import hashlib
import json
import shutil
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--capture", type=Path, help="Original verified-return-run, for one-time buffer preservation")
    parser.add_argument("--copy-buffers", action="store_true")
    args = parser.parse_args()
    package = Path(__file__).resolve().parents[1]
    capture = args.capture.resolve() if args.capture else package / "primary"
    events = json.loads((capture / "events.json").read_text(encoding="utf-8"))
    assert events["source_sha256"] == "120fac9911afb143fbe3f3e6be76892a48d8e502c3b27891a356e28ad054ac82"
    assert events["reason"] == "harness_return" and events["pc"] == "0x1160000"
    calls = [event for event in events["events"] if event.get("kind") == "crc_call"]
    comparisons = [event for event in events["events"] if event.get("kind") == "crc_compared"]
    assert len(calls) == len(comparisons) == 117
    assert not any(event.get("kind") == "invalid_crc" for event in events["events"])
    assert not any(event.get("kind") == "unhandled syscall" for event in events["events"])

    if args.copy_buffers:
        assert args.capture is not None, "Preservation must explicitly name the original capture"
    records = []
    mismatches = []
    for index, (call, comparison) in enumerate(zip(calls, comparisons)):
        relative = call.get("crc_data_file")
        assert relative and call["crc_input"]["length"] > 0
        source = (capture / relative).resolve()
        assert source.is_relative_to(capture), f"Buffer escapes capture: {source}"
        data = source.read_bytes()
        info = call["crc_input"]
        assert len(data) == info["length"]
        assert hashlib.sha256(data).hexdigest() == call["crc_data_sha256"]
        actual = binascii.crc32(data) & 0xFFFFFFFF
        expected = int(comparison["expected_crc_sp_cc"], 16)
        observed = comparison["actual_crc_w0"]
        if actual != expected or observed != expected:
            mismatches.append(index)
        recorded = {
            "sequence": index,
            "buffer_rva": info["buffer_rva"],
            "context_rva": info["context_rva"],
            "length": len(data),
            "sha256": hashlib.sha256(data).hexdigest(),
            "computed_crc32": hex(actual),
            "observed_crc32": hex(observed),
            "expected_stack_crc32": hex(expected),
            "source_file": relative,
        }
        if source.is_relative_to(package):
            recorded["retained_file"] = source.relative_to(package).as_posix()
        if args.copy_buffers:
            target = package / "primary" / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.exists():
                assert target.read_bytes() == data
            else:
                shutil.copy2(source, target)
            assert target.read_bytes() == data
            recorded["retained_file"] = target.relative_to(package).as_posix()
        records.append(recorded)

    report = {
        "validator": "Direct binascii.crc32 recomputation of captured input bytes by parent",
        "call_count": len(calls),
        "compare_count": len(comparisons),
        "total_input_bytes": sum(record["length"] for record in records),
        "match_count": len(records) - len(mismatches),
        "mismatches": mismatches,
        "invalid_crc_events": 0,
        "unhandled_syscall_events": 0,
        "captured_termination": {"reason": events["reason"], "pc": events["pc"]},
        "buffers": records,
        "emulated_only": True,
        "not_original_java_recovery": True,
    }
    assert report["match_count"] == 117
    assert report["total_input_bytes"] == 7_529_970
    destination = package / "primary" / "crc-verification.json"
    temp = destination.with_suffix(".json.tmp")
    temp.write_text(json.dumps(report, indent=2), encoding="utf-8")
    temp.replace(destination)
    print(json.dumps({key: value for key, value in report.items() if key != "buffers"}, indent=2))
    print("INDEPENDENT_CRC_CHECK=PASS")


if __name__ == "__main__":
    main()
