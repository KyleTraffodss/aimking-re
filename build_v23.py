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
import shutil
import struct
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parent
JDK_BIN = Path("C:/Users/acera/tools/jdk/jdk-21.0.13+9/bin")
JAVAC = JDK_BIN / "javac.exe"
JAVA = JDK_BIN / "java.exe"
ANDROID_JAR = Path("C:/Users/acera/tools/android-sdk/platforms/android-35/android.jar")
BT = Path("C:/Users/acera/tools/android-sdk/build-tools/35.0.0")
D8 = BT / "d8.bat"
ZIPALIGN = BT / "zipalign.exe"
APKSIGNER = BT / "apksigner.bat"
SMALI_JAR = ROOT / "tools" / "smali.jar"
BAKSMALI_JAR = ROOT / "tools" / "baksmali.jar"
SMALI_MAIN = "com.android.tools.smali.smali.Main"
BAKSMALI_MAIN = "com.android.tools.smali.baksmali.Main"
KEYSTORE = ROOT / "aimking.keystore"

SRC_V22 = ROOT / "AimKing-free-v22-human-signed.apk"
SRC_V21 = ROOT / "AimKing-free-v21-ultimate-signed.apk"
OUT_APK = ROOT / "AimKing-free-v23-apex-signed.apk"
DUMPER_DIR = ROOT / "v5work" / "dumper"
HUMANIZER_JAVA = ROOT / "tools" / "Humanizer.java"

GESTURE_OFF = 0x2A10D4
GESTURE_ORIG = 0x1E6A1001
GESTURE_PATCHED_1S = 0x1E6E1001


def run(cmd):
    print("+", " ".join(str(c) for c in cmd), flush=True)
    res = subprocess.run([str(c) for c in cmd], capture_output=True, text=True)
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


def patch_classes_dex(raw_dex: bytes, work: Path, hum_smali_dir: Path) -> bytes:
    in_dex = work / "orig_classes.dex"
    sm_dir = work / "smali1"
    out_dex = work / "new_classes.dex"
    in_dex.write_bytes(raw_dex)
    run([JAVA, "-cp", BAKSMALI_JAR, BAKSMALI_MAIN, "d", in_dex, "-o", sm_dir, "-j", "4"])
    target_dir = sm_dir / "com" / "akfree"
    target_dir.mkdir(parents=True, exist_ok=True)
    for old in target_dir.glob("Humanizer*.smali"):
        old.unlink()
    copied = 0
    for f in hum_smali_dir.glob("Humanizer*.smali"):
        shutil.copy2(f, target_dir / f.name)
        copied += 1
    assert copied >= 1, "No Humanizer*.smali copied"
    print(f"[PATCH] classes.dex: replaced {copied} Humanizer smali file(s)")
    run([JAVA, "-cp", SMALI_JAR, SMALI_MAIN, "a", sm_dir, "-o", out_dex])
    return out_dex.read_bytes()


def build_classes3_dex(work: Path) -> bytes:
    out_cls = DUMPER_DIR / "out"
    if out_cls.exists():
        shutil.rmtree(out_cls)
    out_cls.mkdir(parents=True, exist_ok=True)
    javas = sorted((DUMPER_DIR / "com" / "akfree").glob("*.java"))
    run([JAVAC, "-source", "8", "-target", "8", "-bootclasspath", ANDROID_JAR, "-d", out_cls, *javas])
    classes = sorted((out_cls / "com" / "akfree").glob("*.class"))
    dex_dir = work / "dex3"
    dex_dir.mkdir(parents=True, exist_ok=True)
    run([D8, "--min-api", "26", "--lib", ANDROID_JAR, "--output", dex_dir, *classes])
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

    work = Path(tempfile.mkdtemp(prefix="ak_v23_"))
    try:
        new_dex3 = build_classes3_dex(work)
        assert b"Lcom/akfree/AutoPlayHumanizer;" in new_dex3, "classes3.dex missing AutoPlayHumanizer"
        assert b"AutoSpin:" in new_dex3, "classes3.dex missing v23 AutoSpin UI toggle"
        assert b"APEX AI & HUMAN STEALTH" in new_dex3, "classes3.dex missing v23 UI header"
        assert b"OOOOOo00" in new_dex3 and b"i1LI1LI" in new_dex3, "classes3.dex missing native autopilot fields"

        with zipfile.ZipFile(src_apk, "r") as zin:
            raw_dex1 = zin.read("classes.dex")
            if not rebuild_dex1 and b"bindRealDevice" in raw_dex1:
                new_dex1 = raw_dex1
                print("[FAST] Reusing verified classes.dex (Humanizer with bindRealDevice)")
            else:
                hum_smali_dir = build_humanizer_smali(work)
                new_dex1 = patch_classes_dex(raw_dex1, work, hum_smali_dir)
                assert b"bindRealDevice" in new_dex1, "classes.dex missing bindRealDevice"

            new_dex2 = zin.read("classes2.dex")
            assert b"Lcom/akfree/InGameStealthUi;" in new_dex2, "classes2.dex missing InGameStealthUi hook"
            new_so = patch_gesture_so(zin.read("lib/arm64-v8a/libcrashlytics.so"))

            unsigned_apk = work / "unsigned.apk"
            aligned_apk = work / "aligned.apk"
            with zipfile.ZipFile(unsigned_apk, "w") as zout:
                has_dex3 = False
                for item in zin.infolist():
                    if item.filename.startswith("META-INF/") and (
                        item.filename.endswith(".SF")
                        or item.filename.endswith(".RSA")
                        or item.filename.endswith(".MF")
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

        run([ZIPALIGN, "-f", "-p", "4", unsigned_apk, aligned_apk])
        run([
            APKSIGNER, "sign",
            "--ks", KEYSTORE, "--ks-pass", "pass:android",
            "--ks-key-alias", "aimking", "--key-pass", "pass:android",
            "--out", OUT_APK, aligned_apk,
        ])
        run([ZIPALIGN, "-c", "-p", "4", OUT_APK])
        run([APKSIGNER, "verify", "--verbose", OUT_APK])
        print(f"[OK] Built & verified {OUT_APK} ({OUT_APK.stat().st_size / 1e6:.2f} MB)")
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
