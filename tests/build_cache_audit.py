import hashlib
import importlib.util
import json
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load_builder():
    spec = importlib.util.spec_from_file_location("aimking_cache_audit", ROOT / "build_v24.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main() -> None:
    (ROOT / "_work").mkdir(parents=True, exist_ok=True)
    builder = load_builder()
    passed = 0
    with (ROOT / "releases").joinpath("AimKing-free-v22-human-signed.apk").open("rb") as stream:
        import zipfile
        with zipfile.ZipFile(stream) as base_zip:
            original = base_zip.read("classes.dex")
        with zipfile.ZipFile(ROOT / "releases" / "AimKing-free-v24-fortress-signed.apk") as output_zip:
            patched = output_zip.read("classes.dex")
    with tempfile.TemporaryDirectory(prefix="cache-audit-", dir=ROOT / "_work") as scratch:
        builder.ROOT = Path(scratch)
        builder._write_primary_dex_cache(original, patched)
        key, fields = builder._primary_dex_identity(original)
        cached_file = builder.ROOT / "tools" / "cache" / f"{key}.json"
        assert cached_file.is_file()
        stored = json.loads(cached_file.read_text(encoding="utf-8"))
        assert stored["inputs"] == fields
        passed += 1

        cached = builder._read_primary_dex_cached(original)
        assert cached == patched
        passed += 1

        different_input = bytearray(original)
        different_input[32] ^= 1
        assert builder._read_primary_dex_cached(bytes(different_input)) is None
        passed += 1

        stored["dex_sha256"] = "0" * 64
        cached_file.write_text(json.dumps(stored), encoding="utf-8")
        assert builder._read_primary_dex_cached(original) is None
        passed += 1

        key, _ = builder._primary_dex_identity(original)
        with (builder.ROOT / "tools" / "cache" / f"{key}.dex").open("ab") as dex_stream:
            dex_stream.write(b"\0")
        assert builder._read_primary_dex_cached(original) is None
        passed += 1
    print(f"BUILD_CACHE_AUDIT: {passed} passed, 0 failed")


if __name__ == "__main__":
    main()
