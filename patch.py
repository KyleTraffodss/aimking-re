#!/usr/bin/env python3
"""
AimKing free-patcher.

Re-runnable: point it at any AimKing/king-mc APK, it disassembles every dex,
applies the patch manifest, reassembles, repacks, zipaligns and signs.

On an update, obfuscated names can move. The patcher therefore reports, per
patch, whether its anchor was found. A patch that cannot find its anchor is
SKIPPED (never guessed) so a bad update yields a working-but-unpatched APK
instead of a broken one. Run with --report to see the table only.

Usage:
    python patch.py king-mc-3.6.8.apk
    python patch.py king-mc-3.6.8.apk --out AimKing-free.apk
    python patch.py king-mc-3.6.8.apk --report
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
SDK = "C:/Users/acera/tools/android-sdk"
BT = os.path.join(SDK, "build-tools/35.0.0")
SMALI_JAR = os.path.join(HERE, "tools/smali.jar")
BAKSMALI_JAR = os.path.join(HERE, "tools/baksmali.jar")
SMALI_MAIN = "com.android.tools.smali.smali.Main"
BAKSMALI_MAIN = "com.android.tools.smali.baksmali.Main"
KEYSTORE = os.path.join(HERE, "aimking.keystore")
KEY_ALIAS = "aimking"
KEY_PASS = "android"
HELPER_SRC = os.path.join(HERE, "tools/NoTelemetry.java")
HUMANIZER_SRC = os.path.join(HERE, "tools/Humanizer.java")
ANDROID_JAR = os.path.join(SDK, "platforms/android-35/android.jar")
JDK = "C:/Users/acera/tools/jdk/jdk-21.0.13+9/bin"


def run(cmd, **kw):
    return subprocess.run(cmd, shell=isinstance(cmd, str), check=True,
                          capture_output=True, text=True, **kw)


# ---------------------------------------------------------------- smali utils

def method_span(text, signature):
    """Return (start, end) offsets of the whole .method block whose header
    matches `signature` (the text after '.method '), or None."""
    for m in re.finditer(r"^\.method[ \t].*$", text, re.M):
        header = m.group(0)
        # normalise whitespace so callers can write a readable signature
        norm = re.sub(r"\s+", " ", header).strip()
        if norm.endswith(signature) or norm == ".method " + signature:
            end = text.find("\n.end method", m.start())
            if end == -1:
                return None
            return (m.start(), end + len("\n.end method"))
    return None


def replace_method(text, signature, new_method):
    span = method_span(text, signature)
    if span is None:
        return None
    return text[:span[0]] + new_method.strip("\n") + text[span[1]:]


def insert_static_init(text, prologue):
    """Inject `prologue` at the top of <clinit>, creating one if absent."""
    span = method_span(text, "static constructor <clinit>()V")
    if span is None:
        return text + "\n\n.method static constructor <clinit>()V\n    .registers 0\n" \
               + prologue.strip("\n") + "\n.end method\n"
    header_end = text.index("\n", span[0]) + 1
    body = text[header_end:span[1]]
    # keep .registers/.annotation directives that must precede code
    lines = body.split("\n")
    out, injected = [], False
    for ln in lines:
        if (not injected) and ln.strip() and not re.match(
                r"^\s*(\.registers|\.prologue|\.annotation|:)", ln):
            out.append(prologue.strip("\n"))
            injected = True
        out.append(ln)
    if not injected:
        out.insert(1, prologue.strip("\n"))
    return text[:header_end] + "\n".join(out)


# ------------------------------------------------------------------- manifest
# Each patch: id, note, dex, class, and one of
#   method: signature + body   -> replace whole method
#   clinit: smali              -> prepend to <clinit>
# Anchors are obfuscation-stable: they name real (unobfuscated) classes/methods.

PATCHES = [
    {
        "id": "vip-seed",
        "note": "Grant lifetime entitlement on startup (replaces the login gate). "
                "Calls WelcomeActivity.applyLocalVipAndOffsets with expiry year 2100.",
        "dex": "classes2.dex",
        "class": "Lcom/zaka/king/ZakaAuth;",
        "method": "public static bootstrap(Landroid/app/Activity;)V",
        "body": """.method public static bootstrap(Landroid/app/Activity;)V
    .registers 3

    const-string v0, "4102444800000"

    const-string v1, "pal_vip"

    invoke-static {p0, v0, v1}, Lcom/hj/assistpro/activity/WelcomeActivity;->applyLocalVipAndOffsets(Landroid/content/Context;Ljava/lang/String;Ljava/lang/String;)V

    invoke-static {}, Lcom/akfree/NoTelemetry;->disable()V

    invoke-virtual {p0}, Landroid/app/Activity;->getApplicationContext()Landroid/content/Context;

    move-result-object v0

    invoke-static {v0}, Lcom/akfree/Humanizer;->apply(Landroid/content/Context;)V

    invoke-static {p0}, Lcom/hj/assistpro/auth/PalAuthClient;->openMainActivity(Landroid/app/Activity;)V

    return-void
.end method""",
    },
    {
        "id": "device-id-unique",
        "note": "device_id = SHA256(android_id + per-launch random seed + spoofed "
                "board/model): every app launch looks like a different phone, so "
                "the vendor cannot group launches and queue us against each other. "
                "No button, no reinstall: the seed lives only in process memory.",
        "dex": "classes2.dex",
        "class": "Lcom/hj/assistpro/auth/PalAuthClient;",
        "method": "public static getDeviceId(Landroid/content/Context;)Ljava/lang/String;",
        "body": """.method public static getDeviceId(Landroid/content/Context;)Ljava/lang/String;
    .registers 1

    invoke-static {p0}, Lcom/akfree/Humanizer;->deviceId(Landroid/content/Context;)Ljava/lang/String;

    move-result-object p0

    return-object p0
.end method""",
    },
    {
        "id": "guard-noop",
        "note": "Never kick to login on resume (no server heartbeat possible).",
        "dex": "classes2.dex",
        "class": "Lcom/zaka/king/ZakaAuth;",
        "method": "public static guard(Landroid/app/Activity;)V",
        "body": """.method public static guard(Landroid/app/Activity;)V
    .registers 1

    return-void
.end method""",
    },
    {
        "id": "heartbeat-noop",
        "note": "Heartbeat guard does nothing: no pal.ntfyz.xyz call, so an offline "
                "or blocked network cannot expire the session.",
        "dex": "classes2.dex",
        "class": "Lcom/hj/assistpro/auth/PalAuthClient$HeartbeatGuard;",
        "method": "public run()V",
        "body": """.method public run()V
    .registers 1

    return-void
.end method""",
    },
    {
        "id": "shield-start-noop",
        "note": "ZakaShield.start() is a no-op: no watchdog thread, so the repackaged "
                "APK's signature/dex pins can never mismatch and kill the process. "
                "Called only from ZakaAuth.bootstrap (already replaced).",
        "dex": "classes2.dex",
        "class": "Lcom/zaka/king/ZakaShield;",
        "method": "public static start(Landroid/content/Context;)V",
        "body": """.method public static start(Landroid/content/Context;)V
    .registers 1

    return-void
.end method""",
    },
    {
        "id": "shield-tick-noop",
        "note": "ZakaShield.tick() is a no-op: no remote kill-switch poll (Kx.url2 / "
                "PocketBase items) on resume. Called only from ZakaAuth.guard (already "
                "replaced) and from start() when already booted.",
        "dex": "classes2.dex",
        "class": "Lcom/zaka/king/ZakaShield;",
        "method": "public static tick(Landroid/content/Context;)V",
        "body": """.method public static tick(Landroid/content/Context;)V
    .registers 1

    return-void
.end method""",
    },
    {
        "id": "shield-localstate-ok",
        "note": "Defense in depth: localState() always returns 0 (OK) even if the "
                "watchdog is ever started again. The original returns 1 on any "
                "signature/APK/dex pin mismatch and 2 on exception.",
        "dex": "classes2.dex",
        "class": "Lcom/zaka/king/ZakaShield;",
        "method": "private static localState(Landroid/content/Context;)I",
        "body": """.method private static localState(Landroid/content/Context;)I
    .registers 1

    const/4 v0, 0x0

    return v0
.end method""",
    },
    {
        "id": "shield-instrumented-off",
        "note": "instrumented() always false: Frida/gum-js-loop/linjector detection in "
                "/proc/self/maps can never trigger a block.",
        "dex": "classes2.dex",
        "class": "Lcom/zaka/king/ZakaShield;",
        "method": "private static instrumented()Z",
        "body": """.method private static instrumented()Z
    .registers 1

    const/4 v0, 0x0

    return v0
.end method""",
    },
    {
        "id": "shield-block-noop",
        "note": "block() is a no-op: even a stray remote/watchdog block cannot show "
                "'Device blocked' or killProcess().",
        "dex": "classes2.dex",
        "class": "Lcom/zaka/king/ZakaShield;",
        "method": "private static block(Landroid/content/Context;Ljava/lang/String;)V",
        "body": """.method private static block(Landroid/content/Context;Ljava/lang/String;)V
    .registers 2

    return-void
.end method""",
    },
    {
        "id": "shield-remote-noop",
        "note": "remote() is a no-op: no PocketBase kill-switch thread is ever spawned.",
        "dex": "classes2.dex",
        "class": "Lcom/zaka/king/ZakaShield;",
        "method": "private static remote(Landroid/content/Context;)V",
        "body": """.method private static remote(Landroid/content/Context;)V
    .registers 1

    return-void
.end method""",
    },
    {
        "id": "shield-loop-noop",
        "note": "loop() is a no-op: the 60s Handler re-poll is never scheduled.",
        "dex": "classes2.dex",
        "class": "Lcom/zaka/king/ZakaShield;",
        "method": "private static loop()V",
        "body": """.method private static loop()V
    .registers 1

    return-void
.end method""",
    },
]


# --------------------------------------------------------------------- driver

def disassemble(apk, workdir):
    """Disassemble each dex separately. baksmali's APK mode merges all dex
    into one flat tree, which loses the classes.dex/classes2.dex split."""
    out = os.path.join(workdir, "smali")
    zin = zipfile.ZipFile(apk, "r")
    for name in sorted(n for n in zin.namelist() if n.endswith(".dex")):
        dex_path = os.path.join(workdir, name)
        open(dex_path, "wb").write(zin.read(name))
        dest = os.path.join(out, name.replace(".dex", ""))
        run(["java", "-cp", BAKSMALI_JAR, BAKSMALI_MAIN, "d", dex_path, "-o", dest, "-j", "4"])
    zin.close()
    return out


def dex_dirs(smali_root):
    """disassemble() writes one dir per dex named after the entry stem
    (classes, classes2, ...); map back to the original zip entry name."""
    mapping = {}
    for entry in sorted(os.listdir(smali_root)):
        p = os.path.join(smali_root, entry)
        if os.path.isdir(p):
            mapping[entry + ".dex"] = p
    return mapping


def apply_patches(smali_root, only=None):
    results = []
    dirs = dex_dirs(smali_root)
    for patch in PATCHES:
        if only and patch["id"] not in only:
            continue
        rel = patch["class"][1:-1] + ".smali"
        dexdir = dirs.get(patch["dex"])
        path = os.path.join(dexdir, rel) if dexdir else None
        if not path or not os.path.isfile(path):
            results.append((patch["id"], "MISSING-CLASS", patch["note"]))
            continue
        text = open(path, encoding="utf-8").read()
        if "method" in patch:
            new = replace_method(text, patch["method"], patch["body"])
        elif "clinit" in patch:
            new = insert_static_init(text, patch["clinit"])
        else:
            new = None
        if new is None:
            results.append((patch["id"], "ANCHOR-MOVED", patch["note"]))
            continue
        open(path, "w", encoding="utf-8").write(new)
        results.append((patch["id"], "APPLIED", patch["note"]))
    # whole new classes (e.g. the telemetry killer) are written into their dex dir
    for patch in PATCHES:
        if only and patch["id"] not in only:
            continue
        if "new_class" not in patch:
            continue
        dexdir = dirs.get(patch["dex"])
        if not dexdir:
            results.append((patch["id"], "MISSING-DEX", patch["note"]))
            continue
        dest = os.path.join(dexdir, patch["new_class"][1:-1] + ".smali")
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        open(dest, "w", encoding="utf-8").write(patch["new_class_body"])
        results.append((patch["id"], "APPLIED", patch["note"]))
    return results


def compile_helper(tmp):
    """Compile tools/NoTelemetry.java + tools/Humanizer.java -> helper.dex
    (pure reflection, android.jar only)."""
    classes = os.path.join(tmp, "helper-classes")
    os.makedirs(classes, exist_ok=True)
    run([os.path.join(JDK, "javac.exe"), "-source", "8", "-target", "8",
         "-bootclasspath", ANDROID_JAR, "-d", classes, HELPER_SRC, HUMANIZER_SRC])
    # d8 writes classes.dex into --output dir, not helper.dex
    outdir = os.path.join(tmp, "helper-out")
    os.makedirs(outdir, exist_ok=True)
    run([os.path.join(BT, "d8.bat"), "--lib", ANDROID_JAR, "--output", outdir,
         os.path.join(classes, "com/akfree/NoTelemetry.class"),
         os.path.join(classes, "com/akfree/Humanizer.class")])
    return os.path.join(outdir, "classes.dex")


def repack(src_apk, out_apk, smali_root, helper_dex=None):
    tmp = tempfile.mkdtemp(dir=HERE)
    newdex = {}
    for entry_name, d in dex_dirs(smali_root).items():
        produced = os.path.join(tmp, entry_name)
        run(["java", "-cp", SMALI_JAR, SMALI_MAIN, "a", d, "-o", produced])
        newdex[entry_name] = produced
    if helper_dex and "classes.dex" in newdex:
        merge_dir = os.path.join(tmp, "merged")
        os.makedirs(merge_dir, exist_ok=True)
        run([os.path.join(BT, "d8.bat"), "--lib", ANDROID_JAR, "--output", merge_dir,
             newdex["classes.dex"], helper_dex])
        newdex["classes.dex"] = os.path.join(merge_dir, "classes.dex")
    zin = zipfile.ZipFile(src_apk, "r")
    zout = zipfile.ZipFile(out_apk, "w", zipfile.ZIP_DEFLATED)
    for item in zin.infolist():
        data = open(newdex[item.filename], "rb").read() if item.filename in newdex \
            else zin.read(item.filename)
        zout.writestr(item, data)
    zout.close()
    zin.close()
    shutil.rmtree(tmp, ignore_errors=True)


def sign(in_apk, out_apk):
    aligned = in_apk + ".aligned"
    run([os.path.join(BT, "zipalign.exe"), "-f", "4", in_apk, aligned])
    run([os.path.join(BT, "apksigner.bat"), "sign", "--ks", KEYSTORE,
         "--ks-pass", "pass:" + KEY_PASS, "--ks-key-alias", KEY_ALIAS,
         "--key-pass", "pass:" + KEY_PASS, "--out", out_apk, aligned])
    os.remove(aligned)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("apk")
    ap.add_argument("--out", default=None)
    ap.add_argument("--report", action="store_true", help="dry run, no output apk")
    ap.add_argument("--only", nargs="*", help="apply just these patch ids")
    a = ap.parse_args()

    src = os.path.abspath(a.apk)
    out = os.path.abspath(a.out or re.sub(r"\.apk$", "", src) + "-free.apk")
    work = tempfile.mkdtemp(dir=HERE)
    try:
        helper = compile_helper(work) if os.path.isfile(HELPER_SRC) else None
        smali_root = disassemble(src, work)
        results = apply_patches(smali_root, a.only)
        width = max(len(r[0]) for r in results)
        for pid, status, note in results:
            print(f"  {pid:<{width}}  {status:<13}  {note}")
        if a.report:
            return
        if not any(r[1] == "APPLIED" for r in results):
            print("nothing applied; refusing to emit an unpatched apk")
            return
        staged = out + ".unsigned"
        repack(src, staged, smali_root, helper)
        sign(staged, out)
        os.remove(staged)
        print(f"\nwrote {out}  ({os.path.getsize(out)/1e6:.1f} MB)")
        print("install: adb install -r", out, " (uninstall first if signature differs)")
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    main()
