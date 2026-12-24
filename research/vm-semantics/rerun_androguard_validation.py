"""Run the existing Androguard validator unchanged; redirect only its output.

Its bytecode and input paths remain untouched. A schema-specific output guard
prevents it from changing its usual final_validation.json or any other file.
"""
from pathlib import Path
import hashlib
import json
import runpy

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT.parent / "nmm-recovery" / "final_validate.py"
EXPECTED_OUTPUT = (ROOT.parent / "nmm-recovery" / "final_validation.json").resolve()
OUTPUT = ROOT / "independent-androguard-validation.json"
assert ROOT.name == "vm-semantics" and ROOT.parent.name == "research"

original_write_text = Path.write_text

def scoped_write_text(self, data, *args, **kwargs):
    if self.resolve() != EXPECTED_OUTPUT:
        raise RuntimeError(f"Refused validator output outside vm-semantics: {self}")
    result = json.loads(data)
    assert result["all_assertions_passed"]
    assert result["nmm_mapped_original_java_bodies_recovered"] == 0
    assert result["runtime_tested"] is False
    # Path is ROOT here because the imported validator computed it from its
    # own source filename. Only the redirected destination is changed.
    return original_write_text(OUTPUT, data, *args, **kwargs)

print("VALIDATOR_SOURCE", SOURCE)
print("VALIDATOR_SOURCE_SHA256", hashlib.sha256(SOURCE.read_bytes()).hexdigest())
print("OUTPUT_REDIRECTION", EXPECTED_OUTPUT, "->", OUTPUT)
try:
    Path.write_text = scoped_write_text
    runpy.run_path(str(SOURCE), run_name="__main__")
finally:
    Path.write_text = original_write_text
assert OUTPUT.is_file()
print("UNCHANGED_VALIDATOR_ASSERTIONS_PASSED", True)
print("REDIRECTED_OUTPUT", OUTPUT)
