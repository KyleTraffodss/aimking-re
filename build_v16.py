#!/usr/bin/env python3
"""Compile v5work/dumper/com/akfree/*.java into classes3.dex and repack v15 -> v16 signed APK."""
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parent
JDK = Path("C:/Users/acera/tools/jdk/jdk-21.0.13+9/bin/javac.exe")
ANDROID_JAR = Path("C:/Users/acera/tools/android-sdk/platforms/android-35/android.jar")
BT = Path("C:/Users/acera/tools/android-sdk/build-tools/35.0.0")
D8 = BT / "d8.bat"
ZIPALIGN = BT / "zipalign.exe"
APKSIGNER = BT / "apksigner.bat"
KEYSTORE = ROOT / "aimking.keystore"

SRC_APK = ROOT / "AimKing-free-v16-live-signed.apk"
OUT_APK = ROOT / "AimKing-free-v17-custom-signed.apk"
DUMPER_DIR = ROOT / "v5work" / "dumper"


def run(cmd):
    print("+", " ".join(str(c) for c in cmd), flush=True)
    res = subprocess.run([str(c) for c in cmd], capture_output=True, text=True)
    if res.stdout.strip():
        print(res.stdout.strip())
    if res.stderr.strip():
        print(res.stderr.strip(), file=sys.stderr)
    if res.returncode != 0:
        raise SystemExit(res.returncode)


def main() -> int:
    out_cls = DUMPER_DIR / "out"
    if out_cls.exists():
        shutil.rmtree(out_cls)
    out_cls.mkdir(parents=True, exist_ok=True)

    javas = sorted((DUMPER_DIR / "com" / "akfree").glob("*.java"))
    run([JDK, "-source", "8", "-target", "8", "-bootclasspath", ANDROID_JAR, "-d", out_cls, *javas])

    classes = sorted((out_cls / "com" / "akfree").glob("*.class"))
    dex_dir = DUMPER_DIR / "dex_out"
    if dex_dir.exists():
        shutil.rmtree(dex_dir)
    dex_dir.mkdir(parents=True, exist_ok=True)
    run([D8, "--min-api", "26", "--lib", ANDROID_JAR, "--output", dex_dir, *classes])

    new_dex = (dex_dir / "classes.dex").read_bytes()
    unsigned_apk = ROOT / "AimKing-free-v16-live-unsigned.apk"
    aligned_apk = ROOT / "AimKing-free-v16-live-aligned.apk"

    with zipfile.ZipFile(SRC_APK, "r") as zin, zipfile.ZipFile(unsigned_apk, "w") as zout:
        replaced = False
        for item in zin.infolist():
            if item.filename.startswith("META-INF/") and (
                item.filename.endswith(".SF") or item.filename.endswith(".RSA") or item.filename.endswith(".MF")
            ):
                continue
            if item.filename == "classes3.dex":
                zout.writestr(item, new_dex)
                replaced = True
            else:
                zout.writestr(item, zin.read(item.filename))
        if not replaced:
            zout.writestr("classes3.dex", new_dex, compress_type=zipfile.ZIP_DEFLATED)

    run([ZIPALIGN, "-f", "4", unsigned_apk, aligned_apk])
    run([
        APKSIGNER, "sign",
        "--ks", KEYSTORE, "--ks-pass", "pass:android",
        "--ks-key-alias", "aimking", "--key-pass", "pass:android",
        "--out", OUT_APK, aligned_apk,
    ])
    unsigned_apk.unlink(missing_ok=True)
    aligned_apk.unlink(missing_ok=True)
    print(f"[OK] Built {OUT_APK} ({OUT_APK.stat().st_size / 1e6:.2f} MB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
