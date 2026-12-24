"""Reproduce the bounded original DT_INIT trace from the exact official APK input."""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import time
import zipfile
from collections import Counter
from pathlib import Path


APK_HASH = "e0826416ffbce2d4286dec9d50c61f44369db2df477c7f976d76d304ae0fe0bd"
LIB_HASH = "120fac9911afb143fbe3f3e6be76892a48d8e502c3b27891a356e28ad054ac82"
APK_MEMBER = "lib/arm64-v8a/libcrashlytics.so"


def inputs(events):
    return [
        (event["crc_input"]["context_rva"], event["crc_input"]["buffer_rva"],
         event["crc_input"]["length"], event["crc_data_sha256"])
        for event in events["events"] if event["kind"] == "crc_call"
    ]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--apk", type=Path, required=True)
    parser.add_argument("--limit", type=int, default=4_000_000_000)
    args = parser.parse_args()
    package = Path(__file__).resolve().parents[1]
    output = package / "reproduction"
    assert args.apk.is_file()
    assert hashlib.sha256(args.apk.read_bytes()).hexdigest() == APK_HASH
    with zipfile.ZipFile(args.apk) as archive:
        library = archive.read(APK_MEMBER)
    assert hashlib.sha256(library).hexdigest() == LIB_HASH
    output.mkdir(exist_ok=True)
    library_path = output / "libcrashlytics.so"
    if library_path.exists():
        assert library_path.read_bytes() == library
    else:
        library_path.write_bytes(library)
        assert library_path.read_bytes() == library
    helper = output / "final_verified_trace_return.py"
    source_helper = package / "tools" / "final_verified_trace_return.py"
    if helper.exists():
        assert helper.read_bytes() == source_helper.read_bytes()
    else:
        shutil.copy2(source_helper, helper)
    old_events = json.loads((package / "primary" / "events.json").read_text(encoding="utf-8"))
    started = time.perf_counter()
    result = subprocess.run(
        [sys.executable, "-u", str(helper), str(args.limit)],
        cwd=output, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, encoding="utf-8", errors="replace", check=False,
    )
    elapsed = time.perf_counter() - started
    (output / "trace.console.txt").write_text(result.stdout, encoding="utf-8")
    capture = output / "verified-return-run"
    trace_file = capture / "events.json"
    assert trace_file.is_file(), f"Trace did not create events; console saved: {result.stdout[-3000:]}"
    events = json.loads(trace_file.read_text(encoding="utf-8"))
    assert result.returncode == 0, result.stdout[-3000:]
    assert result.returncode == 0
    assert events["reason"] == "harness_return"
    assert events["pc"] == "0x1160000"
    assert not any(event["kind"] in ("invalid_crc", "unhandled syscall") for event in events["events"])
    calls = [event for event in events["events"] if event["kind"] == "crc_call"]
    checks = [event for event in events["events"] if event["kind"] == "crc_compared"]
    assert len(calls) == len(checks) == 117
    assert all(event.get("checksum_match") is True for event in checks)
    identical_inputs = inputs(old_events) == inputs(events)
    report = {
        "official_apk_sha256": APK_HASH,
        "official_library_sha256": LIB_HASH,
        "execution_exit_code": result.returncode,
        "elapsed_seconds": elapsed,
        "trace_model": "Isolated Unicorn DT_INIT trace with modeled syscalls/imports; not Android or in-game proof",
        "crc_call_count": len(calls),
        "crc_compare_count": len(checks),
        "all_observed_crc_match": True,
        "input_identity_matches_retained_original_trace": identical_inputs,
        "differences": [
            {"index": index, "retained": expected, "reproduced": observed}
            for index, (expected, observed) in enumerate(zip(inputs(old_events), inputs(events)))
            if expected != observed
        ],
        "event_counts": dict(Counter(event["kind"] for event in events["events"])),
        "console": "trace.console.txt",
        "capture": "verified-return-run",
        "source_helper_sha256": hashlib.sha256(source_helper.read_bytes()).hexdigest(),
        "source_library_sha256": hashlib.sha256(library_path.read_bytes()).hexdigest(),
    }
    assert identical_inputs, "Reproduced CRC inputs differ; inspect explicit differences before any validation"
    destination = output / "reproduction-result.json"
    temp = destination.with_suffix(".json.tmp")
    temp.write_text(json.dumps(report, indent=2), encoding="utf-8")
    temp.replace(destination)
    print(json.dumps(report, indent=2))
    print("BOUNDED_CONSTRUCTOR_REPRODUCTION=PASS")


if __name__ == "__main__":
    main()
