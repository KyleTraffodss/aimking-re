#!/usr/bin/env python3
"""Android 16 Frida Gadget native-only + JNIEnv vtable bridge (Java.perform SIGSEGV workaround).

Root cause of Java.perform SIGSEGV (fault 0x600100000011) on OPPO CPH2637 (Android 16 / API 36):
- frida-gadget 16.5.9 predates Android 16 ART ArtMethod / ClassLinker struct offsets;
  Java.perform walks ART internals and dereferences an invalid offset.
- Additionally, LBE MultiDroid (libkxqpplatform.so) and nmmedit Dex2C VM mutate ART entrypoints.

Workaround:
- Never call Java.perform. Use pure native Interceptor.attach + raw JNIEnv* function-table
  dispatch (captured from JNI_OnLoad / RegisterNatives / JNI entrypoints), plus direct ARM64
  memory reads of libgame .bss pointers and BallOffsets.
"""
import argparse
import json
import time
import frida

SCRIPT_SRC = r"""
'use strict';

function findModuleBase(part, minSize) {
    for (const r of Process.enumerateRanges({protection: 'r--', coalesce: false})) {
        if (r.size < (minSize || 0)) continue;
        if (part && (!r.file || !r.file.path || !r.file.path.includes(part))) continue;
        if (r.file && r.file.offset !== 0) continue;
        try {
            if (r.base.readU32() === 0x464c457f) return r.base;
        } catch (_) {}
    }
    return null;
}

// Standard Android JNIEnv* vtable offsets (arm64, 8 bytes per slot)
const JNI_FIND_CLASS       = 6 * 8;
const JNI_GET_STRING_UTF   = 169 * 8;
const JNI_REL_STRING_UTF   = 170 * 8;

function jstringToStr(envPtr, jstr) {
    if (envPtr.isNull() || jstr.isNull()) return null;
    const vtbl = envPtr.readPointer();
    const getUtf = new NativeFunction(vtbl.add(JNI_GET_STRING_UTF).readPointer(), 'pointer', ['pointer', 'pointer', 'pointer']);
    const relUtf = new NativeFunction(vtbl.add(JNI_REL_STRING_UTF).readPointer(), 'void', ['pointer', 'pointer', 'pointer']);
    const cstr = getUtf(envPtr, jstr, ptr(0));
    if (cstr.isNull()) return null;
    const s = cstr.readUtf8String();
    relUtf(envPtr, jstr, cstr);
    return s;
}

const crBase = findModuleBase('libcrashlytics.so', 0x100000);
const tpBase = findModuleBase('libcrashlytics-tranpoline.so', 0x100000);
const gameBase = findModuleBase(null, 0x3000000);

send({
    type: 'init',
    crashlytics: crBase ? crBase.toString() : null,
    tranpoline: tpBase ? tpBase.toString() : null,
    libgame: gameBase ? gameBase.toString() : null,
});

// Hook nativeAutoQueueTick (0x165d0c) via pure native JNIEnv* without Java.perform
if (crBase) {
    Interceptor.attach(crBase.add(0x165d0c), {
        onEnter(args) {
            try {
                const cfg = jstringToStr(args[0], args[2]);
                send({type: 'autoqueue_tick', cfg: cfg});
            } catch (e) {
                send({type: 'err', where: 'autoqueue_tick', msg: '' + e});
            }
        }
    });
}

// Inspect the 7 .bss global pointers if libgame is mapped in this process
if (gameBase) {
    const bss = [0x04e9d258, 0x04f479b8, 0x04df5b78, 0x04f86408, 0x04fb32f8, 0x04fcc800, 0x04f51d48];
    const out = {};
    for (const rva of bss) {
        try {
            const p = gameBase.add(rva).readPointer();
            let cls = '';
            if (!p.isNull()) {
                try {
                    const isa = p.readPointer();
                    const namePtr = isa.add(0x10).readPointer();
                    cls = namePtr.readCString(64) || '';
                } catch (_) {}
            }
            out['0x' + rva.toString(16)] = {ptr: p.toString(), cls: cls};
        } catch (e) {
            out['0x' + rva.toString(16)] = {err: '' + e};
        }
    }
    send({type: 'bss_dump', data: out});
}
"""


def main() -> int:
    ap = argparse.ArgumentParser(description="Native-only JNIEnv Frida gadget bridge (Android 16 safe).")
    ap.add_argument("--host", default="127.0.0.1:27042")
    ap.add_argument("--duration", type=int, default=30)
    args = ap.parse_args()

    dev = frida.get_device_manager().add_remote_device(args.host)
    sess = dev.attach("Gadget")
    script = sess.create_script(SCRIPT_SRC)
    script.on("message", lambda m, d: print(json.dumps(m.get("payload", m)), flush=True))
    script.load()
    time.sleep(args.duration)
    sess.detach()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
