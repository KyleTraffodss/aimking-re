#!/usr/bin/env python3
"""Build AimKing-free-v19-stealth-signed.apk from AimKing-free-v18-stealth-signed.apk (or v16 base).

Pipeline:
1. Compile tools/Humanizer.java (v19 Coherent 3-Slot Account Vault) -> d8 -> baksmali -> replace
   com/akfree/Humanizer.smali inside classes.dex.
2. Verify/inject InGameStealthUi.attach(this) into com/xyz/line/AutoQueueLayout.<init> in classes2.dex
   (already present when building incrementally from v18).
3. Compile v5work/dumper/com/akfree/*.java -> classes3.dex (StealthConfig v19, AqTuner v19,
   dedicated Stealth tab InGameStealthUi v19, SmarterAimEngine, ShotOverlayRenderer/Controller).
4. Verify/patch lib/arm64-v8a/libcrashlytics.so @ 0x2a10d4: fmov d1, #0.25 -> #1.0 (0x1e6e1001).
5. Repack, zipalign -f -p 4, sign with aimking.keystore, and apksigner verify --verbose.

Flags:
  --fast-dex3   Reuse already-patched classes.dex, classes2.dex, and libcrashlytics.so from OUT_APK.
"""
from pathlib import Path
import re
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

SRC_V18 = ROOT / "AimKing-free-v18-stealth-signed.apk"
SRC_V16 = ROOT / "AimKing-free-v16-live-signed.apk"
OUT_APK = ROOT / "AimKing-free-v19-stealth-signed.apk"
DUMPER_DIR = ROOT / "v5work" / "dumper"
HUMANIZER_JAVA = ROOT / "tools" / "Humanizer.java"

GESTURE_OFF = 0x2A10D4
GESTURE_ORIG = 0x1E6A1001  # fmov d1, #0.25 (native responsive gesture window)
GESTURE_PATCHED_1S = 0x1E6E1001  # fmov d1, #1.0 (legacy 1.0s caused Random Spin post-spin stall)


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
    hum_smali = sm_dir / "com" / "akfree" / "Humanizer.smali"
    if not hum_smali.is_file():
        raise SystemExit("Failed to generate Humanizer.smali")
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
    print(f"[PATCH] classes.dex: replaced {copied} Humanizer v19 smali file(s)")

    run([JAVA, "-cp", SMALI_JAR, SMALI_MAIN, "a", sm_dir, "-o", out_dex])
    return out_dex.read_bytes()


def patch_classes2_dex(raw_dex: bytes, work: Path) -> bytes:
    if b"Lcom/akfree/InGameStealthUi;" in raw_dex:
        print("[FAST] classes2.dex already contains AutoQueueLayout -> InGameStealthUi.attach hook")
        return raw_dex
    in_dex = work / "orig_classes2.dex"
    sm_dir = work / "smali2"
    out_dex = work / "new_classes2.dex"
    in_dex.write_bytes(raw_dex)
    run([JAVA, "-cp", BAKSMALI_JAR, BAKSMALI_MAIN, "d", in_dex, "-o", sm_dir, "-j", "4"])

    aq_smali = sm_dir / "com" / "xyz" / "line" / "AutoQueueLayout.smali"
    if not aq_smali.is_file():
        raise SystemExit(f"Missing {aq_smali}")
    txt = aq_smali.read_text(encoding="utf-8")

    hook = "    invoke-static {p0}, Lcom/akfree/InGameStealthUi;->attach(Landroid/view/ViewGroup;)V"
    if hook not in txt:
        pattern = re.compile(
            r"(\.method public constructor <init>\(Landroid/content/Context;Landroid/util/AttributeSet;\)V.*?"
            r"invoke-direct \{p0, p1, p2\}, Landroid/widget/LinearLayout;-><init>\(Landroid/content/Context;Landroid/util/AttributeSet;\)V\s*\n)",
            re.S,
        )
        new_txt, n = pattern.subn(r"\1\n" + hook + "\n", txt, count=1)
        if n != 1:
            raise SystemExit("Failed to match AutoQueueLayout.<init> anchor in classes2.dex")
        aq_smali.write_text(new_txt, encoding="utf-8")
        print("[PATCH] classes2.dex: injected InGameStealthUi.attach into AutoQueueLayout.<init>")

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
    """Ensure libcrashlytics.so @ 0x2a10d4 uses native 0.25s (0x1e6a1001) so Random Spin never stalls."""
    buf = bytearray(raw_so)
    cur, = struct.unpack_from("<I", buf, GESTURE_OFF)
    if cur == GESTURE_ORIG:
        print(f"[PATCH] libcrashlytics.so @ {GESTURE_OFF:#x}: native 0.25s (0x1e6a1001) preserved")
        return bytes(buf)
    if cur == GESTURE_PATCHED_1S:
        struct.pack_into("<I", buf, GESTURE_OFF, GESTURE_ORIG)
        print(f"[PATCH] libcrashlytics.so @ {GESTURE_OFF:#x}: restored {GESTURE_PATCHED_1S:#010x} (1.0s) -> {GESTURE_ORIG:#010x} (0.25s)")
        return bytes(buf)
    raise SystemExit(f"Unexpected word at {GESTURE_OFF:#x}: {cur:#010x}")


def main() -> int:
    fast_dex3 = "--fast-dex3" in sys.argv
    if fast_dex3 and OUT_APK.is_file():
        src_apk = OUT_APK
    elif SRC_V18.is_file():
        src_apk = SRC_V18
    else:
        src_apk = SRC_V16
    if not src_apk.is_file():
        raise SystemExit(f"Missing base APK: {src_apk}")

    work = Path(tempfile.mkdtemp(prefix="ak_v19_"))
    try:
        new_dex3 = build_classes3_dex(work)

        with zipfile.ZipFile(src_apk, "r") as zin:
            if fast_dex3 and src_apk == OUT_APK:
                new_dex1 = zin.read("classes.dex")
                new_dex2 = zin.read("classes2.dex")
                new_so = patch_gesture_so(zin.read("lib/arm64-v8a/libcrashlytics.so"))
                print("[FAST] Reusing v19 classes.dex, classes2.dex, and libcrashlytics.so")
            else:
                hum_smali_dir = build_humanizer_smali(work)
                new_dex1 = patch_classes_dex(zin.read("classes.dex"), work, hum_smali_dir)
                new_dex2 = patch_classes2_dex(zin.read("classes2.dex"), work)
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
        run([APKSIGNER, "verify", "--verbose", OUT_APK])
        print(f"[OK] Built & verified {OUT_APK} ({OUT_APK.stat().st_size / 1e6:.2f} MB)")
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
