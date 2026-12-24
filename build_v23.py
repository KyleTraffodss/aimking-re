#!/usr/bin/env python3
"""Build AimKing-free-v23-apex-signed.apk from AimKing-free-v22-human-signed.apk (or v21).

Pipeline:
1. Reuse verified v21/v22 classes.dex (Humanizer with REAL_DEVICE bindRealDevice) or rebuild with --rebuild-dex1.
2. Preserve InGameStealthUi.attach hook in com/xyz/line/AutoQueueLayout.<init> (classes2.dex).
3. Compile v5work/dumper/com/akfree/*.java -> classes3.dex (v23 Apex Mastermind:
   Native AutoPlay Tactical Autopilot on verified LOO/lI1I1I1 fields [liI1lll11, OOOOOo00, i1LI1LI],
   Break-Preserving WR Governor + Smooth Dynamic Kelly, Live Bot Heatmap on Win,
   Auto-hiding superseded native AimKing UI controls & vendor links, live 1s Stealth cooldown ticker).
4. Ensure lib/arm64-v8a/libcrashlytics.so @ 0x2a10d4 stays native 0.25s (0x1e6a1001).
5. Repack, zipalign -f -p 4, sign with aimking.keystore, and apksigner verify --verbose.
"""
from pathlib import Path
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import zipfile
import hashlib
import json
import zlib

ROOT = Path(__file__).resolve().parent
JDK_BIN = Path("C:/Users/acera/tools/jdk/jdk-21.0.13+9/bin")
JAVAC = JDK_BIN / "javac.exe"
JAVA = JDK_BIN / "java.exe"
JAR = JDK_BIN / "jar.exe"
ANDROID_JAR = Path("C:/Users/acera/tools/android-sdk/platforms/android-35/android.jar")
BT = Path("C:/Users/acera/tools/android-sdk/build-tools/35.0.0")
D8 = BT / "d8.bat"
ZIPALIGN = BT / "zipalign.exe"
APKSIGNER = BT / "apksigner.bat"
SMALI_JAR = ROOT / "tools" / "smali.jar"
BAKSMALI_JAR = ROOT / "tools" / "baksmali.jar"
SMALI_MAIN = "com.android.tools.smali.smali.Main"
BAKSMALI_MAIN = "com.android.tools.smali.baksmali.Main"
KEYSTORE = ROOT / "tools" / "aimking.keystore"

RELEASES_DIR = ROOT / "releases"
SRC_V22 = RELEASES_DIR / "AimKing-free-v22-human-signed.apk"
SRC_V21 = RELEASES_DIR / "archive" / "AimKing-free-v21-ultimate-signed.apk"
OUT_APK = RELEASES_DIR / "AimKing-free-v23-apex-signed.apk"
DUMPER_DIR = ROOT / "v5work" / "dumper"
HUMANIZER_JAVA = ROOT / "tools" / "Humanizer.java"

GESTURE_OFF = 0x2A10D4
GESTURE_ORIG = 0x1E6A1001
GESTURE_PATCHED_1S = 0x1E6E1001


def _require(cond: bool, msg: str) -> None:
    if not cond:
        raise RuntimeError(msg)


def run(cmd):
    print("+", " ".join(str(c) for c in cmd), flush=True)
    res = subprocess.run([str(c) for c in cmd], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if res.stdout.strip():
        print(res.stdout.strip())
    if res.stderr.strip():
        print(res.stderr.strip(), file=sys.stderr)
    if res.returncode != 0:
        raise SystemExit(res.returncode)


def build_humanizer_smali(work: Path) -> Path:
    cls_dir = work / "hum_cls"
    dex_dir = work / "hum_dex"
    sm_dir = work / "hum_smali"
    cls_dir.mkdir()
    dex_dir.mkdir()
    run([JAVAC, "-source", "8", "-target", "8", "-bootclasspath", ANDROID_JAR, "-d", cls_dir, HUMANIZER_JAVA])
    classes = sorted((cls_dir / "com" / "akfree").glob("*.class"))
    run([D8, "--min-api", "26", "--lib", ANDROID_JAR, "--output", dex_dir, *classes])
    run([JAVA, "-cp", BAKSMALI_JAR, BAKSMALI_MAIN, "d", dex_dir / "classes.dex", "-o", sm_dir])
    return sm_dir / "com" / "akfree"


def _primary_dex_identity(raw_dex: bytes) -> tuple[str, dict[str, str]]:
    fields = {
        "base_dex_sha256": hashlib.sha256(raw_dex).hexdigest(),
        "humanizer_sha256": hashlib.sha256(HUMANIZER_JAVA.read_bytes()).hexdigest(),
        "builder_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "smali_sha256": hashlib.sha256(SMALI_JAR.read_bytes()).hexdigest(),
        "baksmali_sha256": hashlib.sha256(BAKSMALI_JAR.read_bytes()).hexdigest(),
    }
    key = hashlib.sha256(json.dumps(fields, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()
    return key, fields


def _valid_dex(data: bytes) -> bool:
    return (len(data) >= 0x70
            and data[:8] in (b"dex\n035\x00", b"dex\n038\x00")
            and data[12:32] == hashlib.sha1(data[32:]).digest()
            and struct.unpack_from("<I", data, 8)[0] == (zlib.adler32(data[12:]) & 0xFFFFFFFF))


def _read_primary_dex_cached(raw_dex: bytes) -> bytes | None:
    key, fields = _primary_dex_identity(raw_dex)
    cache_dir = ROOT / "tools" / "cache"
    cached_file = cache_dir / f"{key}.dex"
    sidecar_file = cache_dir / f"{key}.json"
    if not cached_file.is_file() or not sidecar_file.is_file():
        return None
    try:
        sidecar = json.loads(sidecar_file.read_text(encoding="utf-8"))
        cached = cached_file.read_bytes()
    except (OSError, ValueError):
        return None
    if sidecar.get("inputs") != fields:
        return None
    if not _valid_dex(cached) or sidecar.get("dex_sha256") != hashlib.sha256(cached).hexdigest():
        return None
    print(f"[CACHE] Reusing verified primary DEX {key[:16]}")
    return cached


def _write_primary_dex_cache(raw_dex: bytes, patched_dex: bytes) -> None:
    _require(_valid_dex(patched_dex), "Invalid DEX cannot enter the build cache")
    key, fields = _primary_dex_identity(raw_dex)
    cache_dir = ROOT / "tools" / "cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    metadata = {"inputs": fields, "dex_sha256": hashlib.sha256(patched_dex).hexdigest()}
    sidecar_tmp = cache_dir / f"{key}.json.tmp"
    sidecar_tmp.write_text(json.dumps(metadata, indent=2, sort_keys=True), encoding="utf-8")
    os.replace(sidecar_tmp, cache_dir / f"{key}.json")
    dex_tmp = cache_dir / f"{key}.dex.tmp"
    dex_tmp.write_bytes(patched_dex)
    os.replace(dex_tmp, cache_dir / f"{key}.dex")
    print(f"[CACHE] Stored verified primary DEX {key[:16]}")


def patch_classes_dex(raw_dex: bytes, work: Path, hum_smali_dir: Path | None, use_cache: bool = True) -> bytes:
    if use_cache:
        cached = _read_primary_dex_cached(raw_dex)
        if cached is not None:
            return cached
    in_dex = work / "orig_classes.dex"
    sm_dir = work / "smali1"
    out_dex = work / "new_classes.dex"
    in_dex.write_bytes(raw_dex)
    run([JAVA, "-cp", BAKSMALI_JAR, BAKSMALI_MAIN, "d", in_dex, "-o", sm_dir, "-j", "4"])
    if hum_smali_dir is not None:
        target_dir = sm_dir / "com" / "akfree"
        target_dir.mkdir(parents=True, exist_ok=True)
        for old in target_dir.glob("Humanizer*.smali"):
            old.unlink()
        copied = 0
        for f in hum_smali_dir.glob("Humanizer*.smali"):
            shutil.copy2(f, target_dir / f.name)
            copied += 1
        _require(copied >= 1, "No Humanizer*.smali copied")
        print(f"[PATCH] classes.dex: replaced {copied} Humanizer smali file(s)")

    # Patch com/engine/e/OoOOoOooo.smali so nativeAutoQueueTick's configVersion (v2/v3 = p1)
    # tracks AqTuner.effectiveConfigVersion(J)J -> busts libcrashlytics.so @ 0x2298e0 cache on every table/pause change!
    oo_smali = sm_dir / "com" / "engine" / "e" / "OoOOoOooo.smali"
    _require(oo_smali.is_file(), f"Missing {oo_smali}")
    src = oo_smali.read_text(encoding="utf-8")
    if "AqTuner;->effectiveConfigVersion(J)J" not in src:
        needle = (
            "    invoke-static {v1}, Lcom/akfree/AqTuner;->tune(Ljava/lang/String;)Ljava/lang/String;\n\n"
            "    move-result-object v1\n\n"
            "    move-wide/from16 v2, p1\n"
        )
        # Support both LF and CRLF line endings from baksmali
        norm = src.replace("\r\n", "\n")
        _require(needle in norm, "Expected AqTuner.tune + move-wide/from16 v2, p1 pattern not found in OoOOoOooo.smali")
        repl = needle + (
            "\n    invoke-static {v2, v3}, Lcom/akfree/AqTuner;->effectiveConfigVersion(J)J\n\n"
            "    move-result-wide v2\n"
        )
        oo_smali.write_text(norm.replace(needle, repl, 1), encoding="utf-8")
        print("[PATCH] classes.dex: injected AqTuner.effectiveConfigVersion(J)J into OoOOoOooo.liIllLL")
    else:
        print("[PATCH] classes.dex: OoOOoOooo.liIllLL already has effectiveConfigVersion hook")

    run([JAVA, "-cp", SMALI_JAR, SMALI_MAIN, "a", "--api", "26", sm_dir, "-o", out_dex])
    patched_dex = out_dex.read_bytes()
    if use_cache:
        _write_primary_dex_cache(raw_dex, patched_dex)
    return patched_dex


def build_classes3_dex(work: Path) -> bytes:
    out_cls = work / "cls3"
    out_cls.mkdir(parents=True, exist_ok=True)
    javas = sorted((DUMPER_DIR / "com" / "akfree").glob("*.java"))
    run([JAVAC, "-source", "8", "-target", "8", "-bootclasspath", ANDROID_JAR, "-d", out_cls, *javas])
    classes_jar = work / "classes3.jar"
    run([JAR, "--create", "--file", classes_jar, "-C", out_cls, "."])
    dex_dir = work / "dex3"
    dex_dir.mkdir(parents=True, exist_ok=True)
    run([D8, "--min-api", "26", "--lib", ANDROID_JAR, "--output", dex_dir, classes_jar])
    return (dex_dir / "classes.dex").read_bytes()


def patch_gesture_so(raw_so: bytes) -> bytes:
    buf = bytearray(raw_so)
    cur, = struct.unpack_from("<I", buf, GESTURE_OFF)
    if cur == GESTURE_ORIG:
        print(f"[PATCH] libcrashlytics.so @ {GESTURE_OFF:#x}: native 0.25s (0x1e6a1001) preserved")
        return bytes(buf)
    if cur == GESTURE_PATCHED_1S:
        struct.pack_into("<I", buf, GESTURE_OFF, GESTURE_ORIG)
        print(f"[PATCH] libcrashlytics.so @ {GESTURE_OFF:#x}: restored 0.25s (0x1e6a1001)")
        return bytes(buf)
    raise SystemExit(f"Unexpected word at {GESTURE_OFF:#x}: {cur:#010x}")


def main() -> int:
    rebuild_dex1 = "--rebuild-dex1" in sys.argv
    src_apk = SRC_V22 if SRC_V22.is_file() else SRC_V21
    if not src_apk.is_file():
        raise SystemExit(f"Missing base APK: {src_apk}")

    RELEASES_DIR.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="ak_v23_"))
    try:
        new_dex3 = build_classes3_dex(work)
        _require(b"Lcom/akfree/AutoPlayHumanizer;" in new_dex3, "classes3.dex missing AutoPlayHumanizer")
        _require(b"Lcom/akfree/P00FortressShield;" in new_dex3, "classes3.dex missing P00FortressShield")
        _require(b"Anybrain:" in new_dex3, "classes3.dex missing v24 Fortress UI toggle")
        _require(b"AutoSpin:" in new_dex3, "classes3.dex missing v23 AutoSpin UI toggle")
        _require(b"APEX AI & HUMAN STEALTH" in new_dex3, "classes3.dex missing v23 UI header")
        _require(b"OOOOOo00" in new_dex3 and b"i1LI1LI" in new_dex3, "classes3.dex missing native autopilot fields")

        hum_newer = HUMANIZER_JAVA.is_file() and (HUMANIZER_JAVA.stat().st_mtime > src_apk.stat().st_mtime)
        with zipfile.ZipFile(src_apk, "r") as zin:
            raw_dex1 = zin.read("classes.dex")
            need_hum = rebuild_dex1 or hum_newer or (b"bindRealDevice" not in raw_dex1)
            need_cfg_ver = rebuild_dex1 or (b"effectiveConfigVersion" not in raw_dex1)
            if not need_hum and not need_cfg_ver:
                new_dex1 = raw_dex1
                print("[FAST] Reusing verified classes.dex (Humanizer + effectiveConfigVersion)")
            else:
                hum_smali_dir = build_humanizer_smali(work) if need_hum else None
                new_dex1 = patch_classes_dex(raw_dex1, work, hum_smali_dir, use_cache=not rebuild_dex1)
                _require(b"bindRealDevice" in new_dex1, "classes.dex missing bindRealDevice")
                _require(b"effectiveConfigVersion" in new_dex1, "classes.dex missing effectiveConfigVersion hook")

            new_dex2 = zin.read("classes2.dex")
            _require(b"Lcom/akfree/InGameStealthUi;" in new_dex2, "classes2.dex missing InGameStealthUi hook")
            new_so = patch_gesture_so(zin.read("lib/arm64-v8a/libcrashlytics.so"))

            unsigned_apk = work / "unsigned.apk"
            aligned_apk = work / "aligned.apk"
            with zipfile.ZipFile(unsigned_apk, "w") as zout:
                has_dex3 = False
                for item in zin.infolist():
                    if item.filename.startswith("META-INF/") and item.filename.endswith(
                        (".SF", ".RSA", ".DSA", ".EC", ".MF")
                    ):
                        continue
                    if item.filename == "classes.dex":
                        zout.writestr(item, new_dex1)
                    elif item.filename == "classes2.dex":
                        zout.writestr(item, new_dex2)
                    elif item.filename == "classes3.dex":
                        zout.writestr(item, new_dex3)
                        has_dex3 = True
                    elif item.filename == "lib/arm64-v8a/libcrashlytics.so":
                        zout.writestr(item, new_so)
                    else:
                        zout.writestr(item, zin.read(item.filename))
                if not has_dex3:
                    zout.writestr("classes3.dex", new_dex3, compress_type=zipfile.ZIP_DEFLATED)

        signed_apk = work / "signed.apk"
        run([ZIPALIGN, "-f", "-p", "4", unsigned_apk, aligned_apk])
        run([
            APKSIGNER, "sign",
            "--ks", KEYSTORE, "--ks-pass", "pass:android",
            "--ks-key-alias", "aimking", "--key-pass", "pass:android",
            "--out", signed_apk, aligned_apk,
        ])
        run([ZIPALIGN, "-c", "-p", "4", signed_apk])
        run([APKSIGNER, "verify", "--verbose", signed_apk])
        tmp_out = RELEASES_DIR / f".{OUT_APK.name}.tmp"
        shutil.copy2(signed_apk, tmp_out)
        os.replace(tmp_out, OUT_APK)
        signed_idsig = Path(f"{signed_apk}.idsig")
        if signed_idsig.is_file():
            tmp_idsig = RELEASES_DIR / f".{OUT_APK.name}.idsig.tmp"
            shutil.copy2(signed_idsig, tmp_idsig)
            os.replace(tmp_idsig, Path(f"{OUT_APK}.idsig"))
        print(f"[OK] Built & verified {OUT_APK} ({OUT_APK.stat().st_size / 1e6:.2f} MB)")
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
