package com.akfree;

import java.io.BufferedReader;
import java.io.File;
import java.io.FileOutputStream;
import java.io.FileReader;
import java.io.RandomAccessFile;
import java.lang.reflect.Field;
import java.lang.reflect.Method;
import java.util.ArrayList;
import java.util.List;

/**
 * In-process live memory inspector for 8 Ball Pool inside AimKing's virtual container.
 * Uses sun.misc.Unsafe direct reads guarded by /proc/self/maps readable-range checks
 * (bypasses Android 16 /proc/self/mem EACCES on non-root devices, no Frida Java.perform).
 */
public final class LiveStateInspector {
    private static final String OUT_DIR = "/sdcard/Android/data/com.xxxx.seconding/files";
    private static volatile boolean started = false;

    private static Object unsafeObj;
    private static Method mGetByte;
    private static Method mGetInt;
    private static Method mGetLong;

    private static long[] rStart = new long[0];
    private static long[] rEnd = new long[0];

    // 7 .bss global RVAs from BallOffsets (dumps/balloffsets_layout.md)
    private static final long[] BSS_RVAS = new long[] {
        0x04e9d258L, // +0x040
        0x04f479b8L, // +0x048
        0x04df5b78L, // +0x050 s_unique_identifier_ptr
        0x04f86408L, // +0x060
        0x04fb32f8L, // +0x0f0
        0x04fcc800L, // +0x0f8
        0x04f51d48L  // +0x1c8
    };
    private static final String[] BSS_LABELS = new String[] {
        "+0x040", "+0x048", "+0x050(s_unique_identifier_ptr)",
        "+0x060", "+0x0f0", "+0x0f8", "+0x1c8"
    };

    private LiveStateInspector() {}

    private static boolean initUnsafe() {
        if (unsafeObj != null) return true;
        try {
            Class<?> c = Class.forName("sun.misc.Unsafe");
            Field f = c.getDeclaredField("theUnsafe");
            f.setAccessible(true);
            unsafeObj = f.get(null);
            mGetByte = c.getMethod("getByte", long.class);
            mGetInt = c.getMethod("getInt", long.class);
            mGetLong = c.getMethod("getLong", long.class);
            return true;
        } catch (Throwable t) {
            logLine("unsafe_init_err=" + t);
            return false;
        }
    }

    private static void logLine(String s) {
        FileOutputStream o = null;
        try {
            new File(OUT_DIR).mkdirs();
            o = new FileOutputStream(new File(OUT_DIR, "live_inspector.log"), true);
            o.write((System.currentTimeMillis() + " " + s + "\n").getBytes("UTF-8"));
        } catch (Throwable ignored) {
        } finally {
            try { if (o != null) o.close(); } catch (Throwable ignored) {}
        }
    }

    public static void start() {
        if (started) return;
        synchronized (LiveStateInspector.class) {
            if (started) return;
            started = true;
        }
        Thread t = new Thread(new Runnable() {
            public void run() {
                try { new File(OUT_DIR).mkdirs(); } catch (Throwable ignored) {}
                String proc = readProcName();
                if (!proc.contains("gameplugin") && !proc.contains("eightballpool")) {
                    return;
                }
                logLine("start proc=" + proc);
                if (!initUnsafe()) return;

                long gameBase = 0;
                for (int tries = 0; tries < 240; tries++) {
                    refreshRanges();
                    gameBase = findLibGameBase();
                    if (gameBase != 0) break;
                    try { Thread.sleep(500); } catch (InterruptedException e) { return; }
                }
                if (gameBase == 0) {
                    logLine("no_libgame proc=" + proc);
                    return;
                }
                logLine("found_libgame proc=" + proc + " base=0x" + Long.toHexString(gameBase));
                dumpBssReport(proc, gameBase);

                int framesWritten = 0;
                for (int tick = 0; tick < 3000; tick++) {
                    try {
                        if (tick % 20 == 0) {
                            refreshRanges();
                            dumpBssReport(proc, gameBase);
                        }
                        if (captureLiveFrame(gameBase, tick)) {
                            framesWritten++;
                            if (framesWritten == 1) logLine("first_frame_captured tick=" + tick);
                            if (framesWritten >= 600) break;
                        }
                    } catch (Throwable e) {
                        if (tick < 5) logLine("tick_err=" + e);
                    }
                    try { Thread.sleep(200); } catch (InterruptedException e) { return; }
                }
            }
        }, "akfree-live");
        t.setDaemon(true);
        t.start();
    }

    private static void refreshRanges() {
        BufferedReader br = null;
        try {
            br = new BufferedReader(new FileReader("/proc/self/maps"));
            List<Long> starts = new ArrayList<Long>(512);
            List<Long> ends = new ArrayList<Long>(512);
            String line;
            while ((line = br.readLine()) != null) {
                int sp = line.indexOf(' ');
                if (sp <= 0 || sp + 2 >= line.length()) continue;
                if (line.charAt(sp + 1) != 'r') continue;
                int dash = line.indexOf('-');
                if (dash <= 0 || dash >= sp) continue;
                long s = Long.parseLong(line.substring(0, dash), 16);
                long e = Long.parseLong(line.substring(dash + 1, sp), 16);
                starts.add(s);
                ends.add(e);
            }
            long[] sa = new long[starts.size()];
            long[] ea = new long[ends.size()];
            for (int i = 0; i < sa.length; i++) {
                sa[i] = starts.get(i);
                ea[i] = ends.get(i);
            }
            rStart = sa;
            rEnd = ea;
        } catch (Throwable ignored) {
        } finally {
            try { if (br != null) br.close(); } catch (Throwable ignored) {}
        }
    }

    private static long untag(long addr) {
        return addr & 0x00ffffffffffffffL;
    }

    private static boolean isReadable(long addr, int len) {
        addr = untag(addr);
        if (addr < 0x10000000L || addr > 0x00007fffffffffffL) return false;
        long end = addr + len;
        long[] sa = rStart;
        long[] ea = rEnd;
        int lo = 0, hi = sa.length - 1;
        while (lo <= hi) {
            int mid = (lo + hi) >>> 1;
            if (addr < sa[mid]) hi = mid - 1;
            else if (addr >= ea[mid]) lo = mid + 1;
            else return end <= ea[mid];
        }
        return false;
    }

    private static byte readU8(long addr) {
        long u = untag(addr);
        if (!isReadable(u, 1)) return 0;
        try { return ((Byte) mGetByte.invoke(unsafeObj, u)).byteValue(); } catch (Throwable t) { return 0; }
    }

    private static int readI32(long addr) {
        long u = untag(addr);
        if (!isReadable(u, 4)) return 0;
        try { return ((Integer) mGetInt.invoke(unsafeObj, u)).intValue(); } catch (Throwable t) { return 0; }
    }

    private static long readU64(long addr) {
        long u = untag(addr);
        if (!isReadable(u, 8)) return 0;
        try { return ((Long) mGetLong.invoke(unsafeObj, u)).longValue(); } catch (Throwable t) { return 0; }
    }

    private static double readF64(long addr) {
        return Double.longBitsToDouble(readU64(addr));
    }

    private static String readCString(long addr, int maxLen) {
        if (!isReadable(addr, 4)) return "";
        StringBuilder sb = new StringBuilder(maxLen);
        for (int i = 0; i < maxLen; i++) {
            if (!isReadable(addr + i, 1)) break;
            int c = readU8(addr + i) & 0xff;
            if (c == 0) break;
            if (c < 32 || c > 126) return "";
            sb.append((char) c);
        }
        return sb.length() >= 2 ? sb.toString() : "";
    }

    private static String inspectObjcClass(long objPtr) {
        if (!isReadable(objPtr, 8)) return "";
        long isa = readU64(objPtr);
        if (!isReadable(isa, 0x20)) return "";
        long[] offs = new long[] { 0x10L, 0x08L, 0x18L };
        for (long off : offs) {
            String s = readCString(readU64(isa + off), 64);
            if (s.length() >= 3 && Character.isLetter(s.charAt(0))) return s;
        }
        return "";
    }

    private static long findLibGameBase() {
        BufferedReader br = null;
        try {
            br = new BufferedReader(new FileReader("/proc/self/maps"));
            long prevStart = 0, prevEnd = 0;
            String prevPerms = "";
            String line;
            while ((line = br.readLine()) != null) {
                int sp1 = line.indexOf(' ');
                if (sp1 <= 0 || sp1 + 5 >= line.length()) continue;
                int dash = line.indexOf('-');
                if (dash <= 0 || dash >= sp1) continue;
                long start = Long.parseLong(line.substring(0, dash), 16);
                long end = Long.parseLong(line.substring(dash + 1, sp1), 16);
                String perms = line.substring(sp1 + 1, sp1 + 5);
                long sz = end - start;

                // libgame's decoded .text/.rodata segment is ~64.6 MB inside gameplugins/com.miniclip.eightballpool
                if (perms.indexOf('r') >= 0 && perms.indexOf('x') >= 0 && sz >= 0x3000000L
                        && line.contains("gameplugins/com.miniclip.eightballpool")) {
                    long cand = start;
                    if (prevEnd == start && prevPerms.startsWith("r-") && (start - prevStart) <= 0x1000000L) {
                        cand = prevStart;
                    }
                    logLine("candidate_rx start=0x" + Long.toHexString(start) + " sz=0x" + Long.toHexString(sz)
                            + " cand=0x" + Long.toHexString(cand) + " line=" + line);
                    if (readI32(cand) == 0x464c457f) return cand;
                    if (cand != start && readI32(start) == 0x464c457f) return start;
                }
                prevStart = start;
                prevEnd = end;
                prevPerms = perms;
            }
        } catch (Throwable t) {
            logLine("find_err=" + t);
        } finally {
            try { if (br != null) br.close(); } catch (Throwable ignored) {}
        }
        return 0;
    }

    private static void dumpBssReport(String proc, long gameBase) {
        FileOutputStream out = null;
        try {
            StringBuilder sb = new StringBuilder(1024);
            sb.append("ts=").append(System.currentTimeMillis())
              .append(" proc=").append(proc)
              .append(" gameBase=0x").append(Long.toHexString(gameBase)).append('\n');
            for (int i = 0; i < BSS_RVAS.length; i++) {
                long va = gameBase + BSS_RVAS[i];
                boolean mapped = isReadable(va, 8);
                long val = mapped ? readU64(va) : 0;
                String cls = inspectObjcClass(val);
                String derefCls = "";
                long derefVal = 0;
                if (cls.isEmpty() && isReadable(val, 8)) {
                    derefVal = readU64(val);
                    derefCls = inspectObjcClass(derefVal);
                }
                String strPreview = isReadable(val, 8) ? readCString(val, 48) : "";
                sb.append(BSS_LABELS[i])
                  .append(" rva=0x").append(Long.toHexString(BSS_RVAS[i]))
                  .append(" mapped=").append(mapped)
                  .append(" val=0x").append(Long.toHexString(val));
                if (!cls.isEmpty()) sb.append(" class=").append(cls);
                if (!derefCls.isEmpty()) sb.append(" *val=0x").append(Long.toHexString(derefVal)).append(" *class=").append(derefCls);
                if (!strPreview.isEmpty()) sb.append(" cstr=\"").append(strPreview).append('"');
                sb.append('\n');
            }
            out = new FileOutputStream(new File(OUT_DIR, "bss_report.txt"), false);
            out.write(sb.toString().getBytes("UTF-8"));
        } catch (Throwable ignored) {
        } finally {
            try { if (out != null) out.close(); } catch (Throwable ignored) {}
        }
    }

    private static boolean loggedSceneDiag = false;
    private static boolean loggedBallsArrDiag = false;

    private static long searchCcNodeTreeForGameManager(long rootNode) {
        if (!isReadable(rootNode, 0x2e0)) return 0;
        long[] queue = new long[512];
        int head = 0, tail = 0;
        queue[tail++] = untag(rootNode);
        StringBuilder diag = loggedSceneDiag ? null : new StringBuilder(256);

        while (head < tail) {
            long node = queue[head++];
            String cls = inspectObjcClass(node);
            if (diag != null && !cls.isEmpty() && diag.length() < 220) {
                if (diag.length() > 0) diag.append(',');
                diag.append(cls);
            }
            if ("GameManager".equals(cls) || cls.endsWith("GameManager")) {
                if (!loggedSceneDiag) {
                    loggedSceneDiag = true;
                    logLine("found_GameManager_in_scene ptr=0x" + Long.toHexString(node) + " cls=" + cls);
                }
                return node;
            }
            // CCNode->_children @ +0x2d8 (CCArray*) -> +0x08 ccArray*{num @ +0, max @ +8, arr @ +0x10}
            long ccArr = readU64(node + 0x2d8L);
            if (!isReadable(ccArr, 0x10)) continue;
            long dataPtr = readU64(ccArr + 0x08L);
            if (!isReadable(dataPtr, 0x18)) continue;
            long num = readU64(dataPtr);
            long arrPtr = readU64(dataPtr + 0x10L);
            if (num <= 0 || num > 256 || !isReadable(arrPtr, (int) (num * 8))) continue;
            for (int i = 0; i < (int) num && tail < queue.length; i++) {
                long ch = untag(readU64(arrPtr + (long) i * 8L));
                if (isReadable(ch, 0x2e0)) {
                    boolean seen = false;
                    for (int k = 0; k < tail; k++) {
                        if (queue[k] == ch) { seen = true; break; }
                    }
                    if (!seen) queue[tail++] = ch;
                }
            }
        }
        if (diag != null && diag.length() > 0) {
            loggedSceneDiag = true;
            logLine("scene_nodes_sample=" + diag.toString());
        }
        return 0;
    }

    private static long findGameManagerPtr(long gameBase) {
        long mainMgr = 0;
        for (long rva : BSS_RVAS) {
            long p = readU64(gameBase + rva);
            if (!isReadable(p, 8)) continue;
            String c = inspectObjcClass(p);
            if ("GameManager".equals(c)) return p;
            if ("MainManager".equals(c)) mainMgr = p;
            long p2 = readU64(p);
            if (isReadable(p2, 8) && "GameManager".equals(inspectObjcClass(p2))) return p2;
        }
        if (mainMgr != 0 && isReadable(mainMgr, 0x468)) {
            // 1. Primary path: MainManager->mCurrentScene (+0x408) -> CCNode._children (+0x2d8)
            long scene = readU64(mainMgr + 0x408L);
            long gm = searchCcNodeTreeForGameManager(scene);
            if (gm != 0) return gm;
            // 2. Fallback: MainManager itself inherits from CCNode; walk its children
            gm = searchCcNodeTreeForGameManager(mainMgr);
            if (gm != 0) return gm;
        }
        return 0;
    }

    private static boolean captureLiveFrame(long gameBase, int tick) {
        FileOutputStream out = null;
        try {
            long gm = findGameManagerPtr(gameBase);
            if (gm == 0) return false;
            long table = readU64(gm + 0x430L);
            if (!isReadable(table, 0x640)) return false;

            long tProps = readU64(table + 0x3f8L);
            String tPropsClass = inspectObjcClass(tProps);
            long ballsArr = readU64(table + 0x498L);
            if (!isReadable(ballsArr, 0x30)) return false;

            double bx = readF64(table + 0x5d0L);
            double by = readF64(table + 0x5d8L);
            double bw = readF64(table + 0x5e0L);
            double bh = readF64(table + 0x5e8L);
            double ox = readF64(table + 0x618L);
            double oy = readF64(table + 0x620L);

            long itemsPtr = 0;
            int count = 0;
            // 1. Check NSArray / CFArray / std::vector / GSMutableArray layouts
            long[][] layouts = new long[][] {
                {0x08L, 0x10L}, {0x10L, 0x08L}, {0x10L, 0x18L},
                {0x18L, 0x10L}, {0x08L, 0x18L}, {0x18L, 0x20L}, {0x20L, 0x18L}
            };
            for (long[] lay : layouts) {
                long c = readU64(ballsArr + lay[0]);
                long arr = readU64(ballsArr + lay[1]);
                if (c >= 2 && c <= 22 && isReadable(arr, (int) (c * 8))) {
                    long b0 = readU64(arr);
                    if (inspectObjcClass(b0).contains("Ball")) {
                        count = (int) c;
                        itemsPtr = arr;
                        break;
                    }
                }
            }
            // 2. Check inline array (objects stored directly starting at +0x10 or +0x18)
            if (itemsPtr == 0) {
                for (long baseOff : new long[] {0x10L, 0x18L, 0x20L}) {
                    long c = readU64(ballsArr + 0x08L);
                    if (c >= 2 && c <= 22 && isReadable(ballsArr + baseOff, (int) (c * 8))) {
                        long b0 = readU64(ballsArr + baseOff);
                        if (inspectObjcClass(b0).contains("Ball")) {
                            count = (int) c;
                            itemsPtr = ballsArr + baseOff;
                            break;
                        }
                    }
                }
            }
            // 3. Check CCArray wrapper (+0x08 -> ccArray{num, max, arr})
            if (itemsPtr == 0) {
                long dp = readU64(ballsArr + 0x08L);
                if (isReadable(dp, 0x18)) {
                    long c = readU64(dp);
                    long arr = readU64(dp + 0x10L);
                    if (c >= 2 && c <= 22 && isReadable(arr, (int) (c * 8)) && inspectObjcClass(readU64(arr)).contains("Ball")) {
                        count = (int) c;
                        itemsPtr = arr;
                    }
                }
            }
            if (itemsPtr == 0 || count == 0) {
                if (!loggedBallsArrDiag) {
                    loggedBallsArrDiag = true;
                    StringBuilder db = new StringBuilder(160);
                    db.append("ballsArr_diag cls=").append(inspectObjcClass(ballsArr));
                    for (int k = 0; k < 6; k++) {
                        db.append(" +0x").append(Integer.toHexString(k * 8)).append("=0x")
                          .append(Long.toHexString(readU64(ballsArr + (long) k * 8L)));
                    }
                    logLine(db.toString());
                }
                return false;
            }

            StringBuilder sb = new StringBuilder(1024);
            sb.append("{\"ts\":").append(System.currentTimeMillis())
              .append(",\"tick\":").append(tick)
              .append(",\"tablePropsClass\":\"").append(tPropsClass).append('"')
              .append(",\"bounds\":[").append(bx).append(',').append(by).append(',').append(bw).append(',').append(bh).append(']')
              .append(",\"visualOrigin\":[").append(ox).append(',').append(oy).append(']')
              .append(",\"balls\":[");
            int validBalls = 0;
            for (int i = 0; i < count; i++) {
                long bp = readU64(itemsPtr + (long) i * 8L);
                if (!isReadable(bp, 0xc0)) continue;
                double px = readF64(bp + 0x20L);
                double py = readF64(bp + 0x28L);
                double vx = readF64(bp + 0x30L);
                double vy = readF64(bp + 0x38L);
                double rad = readF64(bp + 0x40L);
                double sx = readF64(bp + 0x48L);
                double sy = readF64(bp + 0x50L);
                double sz = readF64(bp + 0x58L);
                int cls = readI32(bp + 0xa8L);
                int state = readI32(bp + 0xacL);
                int num = readI32(bp + 0xb0L);
                if (Double.isNaN(px) || Double.isNaN(py) || Math.abs(px) > 500.0 || Math.abs(py) > 500.0) continue;
                if (validBalls > 0) sb.append(',');
                sb.append("{\"n\":").append(num)
                  .append(",\"cls\":").append(cls)
                  .append(",\"st\":").append(state)
                  .append(",\"x\":").append(px).append(",\"y\":").append(py)
                  .append(",\"vx\":").append(vx).append(",\"vy\":").append(vy)
                  .append(",\"r\":").append(rad)
                  .append(",\"spin\":[").append(sx).append(',').append(sy).append(',').append(sz).append("]}");
                validBalls++;
            }
            sb.append("]}\n");
            if (validBalls < 2) return false;

            out = new FileOutputStream(new File(OUT_DIR, "live_frames.jsonl"), true);
            out.write(sb.toString().getBytes("UTF-8"));
            return true;
        } catch (Throwable t) {
            return false;
        } finally {
            try { if (out != null) out.close(); } catch (Throwable ignored) {}
        }
    }

    private static String readProcName() {
        try {
            RandomAccessFile f = new RandomAccessFile("/proc/self/cmdline", "r");
            byte[] b = new byte[128];
            int n = f.read(b);
            f.close();
            if (n > 0) {
                int e = 0;
                while (e < n && b[e] != 0) e++;
                return new String(b, 0, e, "UTF-8");
            }
        } catch (Throwable ignored) {}
        return "?";
    }
}
