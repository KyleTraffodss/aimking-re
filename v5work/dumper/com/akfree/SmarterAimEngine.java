package com.akfree;

import java.util.ArrayList;
import java.util.Collections;
import java.util.Comparator;
import java.util.List;

/**
 * Experimental / partial lightweight Java subset of smarter_aim (direct shots & 2D/3D ball sim).
 *
 * Scope note: unlike the PC research modules in smarter_aim/ (which also implement 1-cushion bank
 * shots, find_best_fit, and CustomPhysicsLoader areas), this Java class currently plans direct
 * pots only and is NOT active in the production AimKing aiming path unless opted in via
 * ShotOverlayController.
 *
 * Coordinate system: centered table space (origin 0,0; +x right, +y up).
 * Live-verified 3D spin convention: pure roll has r*spin_x = +vy, r*spin_y = -vx.
 */
public final class SmarterAimEngine {
    public static final double BALL_RADIUS = 3.800475;
    public static final double POCKET_RADIUS = 8.0;
    public static final double RESTITUTION_BALL = 1.0;
    public static final double RESTITUTION_CUSHION = 0.804;
    public static final double CUSHION_SPIN_RATIO = 0.54;
    public static final double GRAVITY = 980.0;
    public static final double MU_ROLL = 0.0111;
    public static final double MU_SLIDE = 0.2;
    public static final double MU_SPIN = 0.025;
    public static final double A_ROLL = GRAVITY * MU_ROLL;   // 10.878 cm/s^2
    public static final double A_SLIDE = GRAVITY * MU_SLIDE; // 196.0 cm/s^2
    public static final double MIN_SPEED = 35.0;
    public static final double MAX_SPEED = 685.0;
    public static final double PHYSICS_HZ = 120.0;
    private static final double SQRT2_HALF = Math.sin(Math.PI / 4.0);

    public static final class TableSpec {
        public final double halfW;
        public final double halfH;
        public final double cornerJaw;
        public final double sideJaw;
        public final double[] pocketX;
        public final double[] pocketY;
        public final double[] aimX;
        public final double[] aimY;

        public TableSpec(boolean narrow) {
            this.halfW = 127.0;
            this.halfH = narrow ? 62.0 : 63.5;
            this.cornerJaw = narrow ? 7.0 : 10.0;
            this.sideJaw = narrow ? 5.8 : 7.8;
            double pyC = narrow ? 65.8 : 67.3;
            double pyM = narrow ? 70.5 : 72.0;
            this.pocketX = new double[] { -130.8, 0.0, 130.8, 130.8, 0.0, -130.8 };
            this.pocketY = new double[] { -pyC, -pyM, -pyC, pyC, pyM, pyC };
            double dC = SQRT2_HALF * POCKET_RADIUS;
            double dS = POCKET_RADIUS;
            this.aimX = new double[] {
                pocketX[0] + dC, pocketX[1], pocketX[2] - dC,
                pocketX[3] - dC, pocketX[4], pocketX[5] + dC
            };
            this.aimY = new double[] {
                pocketY[0] + dC, pocketY[1] + dS, pocketY[2] + dC,
                pocketY[3] - dC, pocketY[4] - dS, pocketY[5] - dC
            };
        }

        public boolean inPlayableBounds(double x, double y) {
            return x >= -halfW + BALL_RADIUS && x <= halfW - BALL_RADIUS
                && y >= -halfH + BALL_RADIUS && y <= halfH - BALL_RADIUS;
        }

        public double powerFromSpeed(double speed) {
            double p = (speed - MIN_SPEED) / (MAX_SPEED - MIN_SPEED);
            return p < 0.0 ? 0.0 : (p > 1.0 ? 1.0 : p);
        }
    }

    public static final class BallState {
        public final int number;
        public final int classification; // 0=cue, 1=solid, 2=stripe, 3=8-ball
        public boolean onTable;
        public double x, y;
        public double vx, vy;
        public double sx, sy, sz;

        public BallState(int number, int classification, boolean onTable,
                         double x, double y, double vx, double vy,
                         double sx, double sy, double sz) {
            this.number = number;
            this.classification = classification;
            this.onTable = onTable;
            this.x = x; this.y = y;
            this.vx = vx; this.vy = vy;
            this.sx = sx; this.sy = sy; this.sz = sz;
        }
    }

    public static final class ShotCandidate {
        public final int targetBall;
        public final int pocketIndex;
        public final boolean isBank;
        public final double aimAngleRad;
        public final double powerNorm;
        public final double cutAngleDeg;
        public final double score;
        public final float[] cuePathXY;
        public final float[] targetPathXY;

        public ShotCandidate(int targetBall, int pocketIndex, boolean isBank,
                             double aimAngleRad, double powerNorm, double cutAngleDeg,
                             double score, float[] cuePathXY, float[] targetPathXY) {
            this.targetBall = targetBall;
            this.pocketIndex = pocketIndex;
            this.isBank = isBank;
            this.aimAngleRad = aimAngleRad;
            this.powerNorm = powerNorm;
            this.cutAngleDeg = cutAngleDeg;
            this.score = score;
            this.cuePathXY = cuePathXY;
            this.targetPathXY = targetPathXY;
        }
    }

    private SmarterAimEngine() {}

    /** Mirror Table->canBallReachPoint:point:excludedBalls: (RVA 0x036bff3c) 1:1. */
    public static boolean canBallReachPoint(double bx, double by, double tx, double ty,
                                            int exclA, int exclB, BallState[] balls) {
        double dx = tx - bx;
        double dy = ty - by;
        double distSq = dx * dx + dy * dy;
        double theta = Math.atan2(dx, dy);
        double s = Math.sin(theta);
        double c = Math.cos(theta);
        double twoR = 2.0 * BALL_RADIUS;

        for (int i = 0; i < balls.length; i++) {
            BallState o = balls[i];
            if (!o.onTable || o.number == exclA || o.number == exclB) continue;
            double ox = o.x - bx;
            double oy = o.y - by;
            double perp = ox * c - oy * s;
            double along = ox * s + oy * c;
            if (Math.abs(perp) < twoR && along > 0.0 && (along * along) < distSq) {
                return false;
            }
        }
        return true;
    }

    private static double recommendPower(double cueDist, double objDist, double cosCut, boolean isBank) {
        double effObj = isBank ? (objDist / (RESTITUTION_CUSHION * RESTITUTION_CUSHION)) : objDist;
        double vObjReq = Math.sqrt(28.0 * 28.0 + 2.0 * A_ROLL * effObj);
        double vImpact = vObjReq / Math.max(0.22, cosCut * 0.5 * (1.0 + RESTITUTION_BALL));
        double vLaunch = Math.sqrt(vImpact * vImpact + 2.0 * A_ROLL * cueDist);
        double p = (vLaunch - MIN_SPEED) / (MAX_SPEED - MIN_SPEED);
        return Math.max(0.05, Math.min(0.96, p));
    }

    private static final class SimOut {
        boolean scratched = false;
        boolean earlyEight = false;
        int firstHit = -1;
        boolean targetPotted = false;
        int pottedCount = 0;
        double nextDist = 60.0;
        float[] cuePath;
        float[] targetPath;
    }

    private static SimOut simulateShot(BallState[] src, int cueIdx, int tgtIdx,
                                       double angleRad, double powerNorm, TableSpec table,
                                       boolean use3dSpin, boolean recordPaths) {
        int n = src.length;
        double[] xs = new double[n];
        double[] ys = new double[n];
        double[] vxs = new double[n];
        double[] vys = new double[n];
        double[] sxs = use3dSpin ? new double[n] : null;
        double[] sys = use3dSpin ? new double[n] : null;
        double[] szs = new double[n];
        boolean[] alive = new boolean[n];

        for (int i = 0; i < n; i++) {
            xs[i] = src[i].x; ys[i] = src[i].y;
            vxs[i] = src[i].vx; vys[i] = src[i].vy;
            szs[i] = src[i].sz; alive[i] = src[i].onTable;
            if (use3dSpin) { sxs[i] = src[i].sx; sys[i] = src[i].sy; }
        }

        double speed = MIN_SPEED + Math.max(0.0, Math.min(1.0, powerNorm)) * (MAX_SPEED - MIN_SPEED);
        vxs[cueIdx] = Math.cos(angleRad) * speed;
        vys[cueIdx] = Math.sin(angleRad) * speed;

        SimOut out = new SimOut();
        int tgtNum = src[tgtIdx].number;

        float[] cp = recordPaths ? new float[256] : null;
        float[] tp = recordPaths ? new float[256] : null;
        int cpLen = 0, tpLen = 0;
        if (recordPaths) {
            cp[cpLen++] = (float) xs[cueIdx]; cp[cpLen++] = (float) ys[cueIdx];
            tp[tpLen++] = (float) xs[tgtIdx]; tp[tpLen++] = (float) ys[tgtIdx];
        }

        double r = BALL_RADIUS;
        double twoR = 2.0 * r;
        double twoRSq = twoR * twoR;
        double prSq = POCKET_RADIUS * POCKET_RADIUS;
        double maxX = table.halfW - r;
        double maxY = table.halfH - r;
        double cornerXOpen = table.halfW - table.cornerJaw;
        double cornerYOpen = table.halfH - table.cornerJaw;
        double sideXOpen = table.sideJaw;
        double fineDt = 1.0 / (2.0 * PHYSICS_HZ);
        double maxJumpDt = recordPaths ? 0.04 : 0.10;
        double tEqFactor = (2.0 / 7.0) / A_SLIDE;
        double dszFactor = (GRAVITY * (MU_SPIN / 2.5)) / r;

        int[] moving = new int[n];
        int movCount = 0;
        for (int i = 0; i < n; i++) {
            if (alive[i] && (vxs[i] != 0.0 || vys[i] != 0.0)) moving[movCount++] = i;
        }

        double tNow = 0.0;
        int stepCount = 0;
        boolean[] inMov = new boolean[n];

        while (movCount > 0 && tNow < 6.0) {
            stepCount++;
            double maxSpdSq = 0.0;
            for (int k = 0; k < movCount; k++) {
                int i = moving[k];
                double s2 = vxs[i] * vxs[i] + vys[i] * vys[i];
                if (s2 > maxSpdSq) maxSpdSq = s2;
            }
            if (maxSpdSq <= 0.04) break;
            double maxSpd = Math.sqrt(maxSpdSq);

            double minClear = 1e9;
            for (int k = 0; k < movCount; k++) {
                int i = moving[k];
                double xi = xs[i], yi = ys[i];
                double cx = maxX - Math.abs(xi);
                double cy = maxY - Math.abs(yi);
                if (cx < minClear) minClear = cx;
                if (cy < minClear) minClear = cy;
                if (minClear <= 0.6) break;
                for (int j = 0; j < n; j++) {
                    if (j == i || !alive[j]) continue;
                    double dx = Math.abs(xs[j] - xi);
                    if (dx >= twoR + minClear) continue;
                    double dy = Math.abs(ys[j] - yi);
                    if (dy >= twoR + minClear) continue;
                    double clr = Math.sqrt(dx * dx + dy * dy) - twoR;
                    if (clr < minClear) {
                        minClear = clr;
                        if (minClear <= 0.6) break;
                    }
                }
                if (minClear <= 0.6) break;
            }

            double h = (minClear > 0.6 && !use3dSpin)
                    ? Math.min(maxJumpDt, (minClear * 0.45) / maxSpd)
                    : Math.min(fineDt, 0.35 / maxSpd);
            if (tNow + h > 6.0) h = 6.0 - tNow;
            tNow += h;
            double dvRoll = A_ROLL * h;

            int nextCount = 0;
            for (int i = 0; i < n; i++) inMov[i] = false;

            for (int k = 0; k < movCount; k++) {
                int i = moving[k];
                if (!alive[i]) continue;
                double vx = vxs[i], vy = vys[i];
                double nxp = xs[i], nyp = ys[i];

                if (use3dSpin) {
                    double sx = sxs[i], sy = sys[i], sz = szs[i];
                    double slipX = vx + r * sy;
                    double slipY = vy - r * sx;
                    double slipMag = Math.hypot(slipX, slipY);
                    double remH = h;
                    if (slipMag > 0.25) {
                        double tEq = tEqFactor * slipMag;
                        double dtS = Math.min(remH, tEq);
                        double ax = -A_SLIDE * (slipX / slipMag);
                        double ay = -A_SLIDE * (slipY / slipMag);
                        nxp += vx * dtS + 0.5 * ax * dtS * dtS;
                        nyp += vy * dtS + 0.5 * ay * dtS * dtS;
                        vx += ax * dtS; vy += ay * dtS;
                        if (dtS >= tEq - 1e-12) {
                            sx = vy / r; sy = -vx / r;
                        } else {
                            double ks = (2.5 / r) * dtS;
                            sx -= ay * ks; sy += ax * ks;
                        }
                        remH -= dtS;
                    }
                    if (remH > 1e-12) {
                        double spd = Math.hypot(vx, vy);
                        double dv = A_ROLL * remH;
                        if (spd <= dv) {
                            double ts = spd / A_ROLL;
                            nxp += vx * 0.5 * ts; nyp += vy * 0.5 * ts;
                            vx = 0.0; vy = 0.0; sx = 0.0; sy = 0.0;
                        } else {
                            double ns = spd - dv;
                            double avg = 0.5 * (spd + ns) / spd;
                            nxp += vx * avg * remH; nyp += vy * avg * remH;
                            double sc = ns / spd;
                            vx *= sc; vy *= sc;
                            sx = vy / r; sy = -vx / r;
                        }
                    }
                    if (sz != 0.0) {
                        double dsz = dszFactor * h;
                        sz = Math.abs(sz) <= dsz ? 0.0 : (sz - (sz > 0.0 ? dsz : -dsz));
                    }
                    sxs[i] = sx; sys[i] = sy; szs[i] = sz;
                } else {
                    double s2 = vx * vx + vy * vy;
                    if (s2 <= 1e-6) { vxs[i] = 0.0; vys[i] = 0.0; continue; }
                    double spd = Math.sqrt(s2);
                    if (spd <= dvRoll) {
                        double ts = spd / A_ROLL;
                        nxp += vx * 0.5 * ts; nyp += vy * 0.5 * ts;
                        vx = 0.0; vy = 0.0;
                    } else {
                        double ns = spd - dvRoll;
                        double avg = 0.5 * (spd + ns) / spd;
                        nxp += vx * avg * h; nyp += vy * avg * h;
                        double sc = ns / spd;
                        vx *= sc; vy *= sc;
                    }
                }

                // Pocket capture
                boolean captured = false;
                if (Math.abs(nxp) > cornerXOpen || Math.abs(nyp) > cornerYOpen) {
                    for (int p = 0; p < 6; p++) {
                        double pdx = nxp - table.pocketX[p];
                        double pdy = nyp - table.pocketY[p];
                        if (pdx * pdx + pdy * pdy <= prSq) {
                            alive[i] = false;
                            vxs[i] = 0.0; vys[i] = 0.0;
                            xs[i] = nxp; ys[i] = nyp;
                            if (src[i].number == 0) {
                                out.scratched = true;
                                return out;
                            }
                            out.pottedCount++;
                            if (src[i].number == tgtNum) out.targetPotted = true;
                            if (src[i].number == 8 && tgtNum != 8) {
                                out.earlyEight = true;
                                return out;
                            }
                            captured = true;
                            break;
                        }
                    }
                }
                if (captured) continue;

                // Cushion impulse (BallCushionImpulse 0x02cbd304)
                if (Math.abs(nxp) > maxX || Math.abs(nyp) > maxY) {
                    boolean inCorner = Math.abs(nxp) > cornerXOpen && Math.abs(nyp) > cornerYOpen;
                    boolean inSide = Math.abs(nxp) < sideXOpen;
                    if (!inCorner) {
                        if ((nxp < -maxX && vx < 0.0) || (nxp > maxX && vx > 0.0)) {
                            nxp = nxp < 0.0 ? -maxX : maxX;
                            double slip = vy - r * szs[i];
                            double imp = Math.min(Math.abs(slip) * 0.4, 2.0 * MU_SLIDE * Math.abs(vx));
                            if (slip > 0.0) imp = -imp;
                            vy += imp * 0.4;
                            vx = -RESTITUTION_CUSHION * vx;
                            szs[i] -= (2.5 * imp) / r;
                        }
                        if (!inSide && ((nyp < -maxY && vy < 0.0) || (nyp > maxY && vy > 0.0))) {
                            nyp = nyp < 0.0 ? -maxY : maxY;
                            double slip = vx - r * szs[i];
                            double imp = Math.min(Math.abs(slip) * 0.4, 2.0 * MU_SLIDE * Math.abs(vy));
                            if (slip > 0.0) imp = -imp;
                            vx += imp * 0.4;
                            vy = -RESTITUTION_CUSHION * vy;
                            szs[i] -= (2.5 * imp) / r;
                        }
                    }
                }

                xs[i] = nxp; ys[i] = nyp;
                vxs[i] = vx; vys[i] = vy;
                if (vx != 0.0 || vy != 0.0) {
                    moving[nextCount++] = i;
                    inMov[i] = true;
                }
            }

            // Ball-ball collisions
            int baseCount = nextCount;
            for (int k = 0; k < baseCount; k++) {
                int i = moving[k];
                if (!alive[i]) continue;
                double xi = xs[i], yi = ys[i], vxi = vxs[i], vyi = vys[i];
                for (int j = 0; j < n; j++) {
                    if (j == i || !alive[j]) continue;
                    if (inMov[j] && j < i) continue;
                    double dx = xs[j] - xi;
                    if (dx >= twoR || dx <= -twoR) continue;
                    double dy = ys[j] - yi;
                    if (dy >= twoR || dy <= -twoR) continue;
                    double dSq = dx * dx + dy * dy;
                    if (dSq > 1e-12 && dSq < twoRSq) {
                        double dist = Math.sqrt(dSq);
                        double nx = dx / dist, ny = dy / dist;
                        double halfOv = 0.5 * (twoR - dist);
                        xi -= nx * halfOv; yi -= ny * halfOv;
                        xs[i] = xi; ys[i] = yi;
                        xs[j] += nx * halfOv; ys[j] += ny * halfOv;
                        double vxj = vxs[j], vyj = vys[j];
                        double vn = (vxj - vxi) * nx + (vyj - vyi) * ny;
                        if (vn < 0.0) {
                            if (out.firstHit < 0 && (src[i].number == 0 || src[j].number == 0)) {
                                out.firstHit = (src[i].number == 0) ? src[j].number : src[i].number;
                                if (out.firstHit != tgtNum) return out;
                            }
                            double imp = -0.5 * (1.0 + RESTITUTION_BALL) * vn;
                            vxi -= nx * imp; vyi -= ny * imp;
                            vxs[i] = vxi; vys[i] = vyi;
                            vxs[j] = vxj + nx * imp; vys[j] = vyj + ny * imp;
                            if (!inMov[j]) {
                                inMov[j] = true;
                                moving[nextCount++] = j;
                            }
                        }
                    }
                }
            }
            movCount = nextCount;

            if (recordPaths && (stepCount & 1) == 0) {
                if (alive[cueIdx] && cpLen + 2 <= cp.length) {
                    cp[cpLen++] = (float) xs[cueIdx]; cp[cpLen++] = (float) ys[cueIdx];
                }
                if (alive[tgtIdx] && tpLen + 2 <= tp.length) {
                    tp[tpLen++] = (float) xs[tgtIdx]; tp[tpLen++] = (float) ys[tgtIdx];
                }
            }
        }

        if (alive[cueIdx]) {
            double minD = 1e9;
            for (int i = 0; i < n; i++) {
                if (!alive[i] || i == cueIdx || i == tgtIdx || src[i].number == 8) continue;
                double d = Math.hypot(xs[cueIdx] - xs[i], ys[cueIdx] - ys[i]);
                if (d < minD) minD = d;
            }
            if (minD < 1e8) out.nextDist = minD;
        }
        if (recordPaths) {
            out.cuePath = new float[cpLen];
            System.arraycopy(cp, 0, out.cuePath, 0, cpLen);
            out.targetPath = new float[tpLen];
            System.arraycopy(tp, 0, out.targetPath, 0, tpLen);
        }
        return out;
    }

    public static List<ShotCandidate> planBestShots(BallState[] balls, int[] legalTargets,
                                                    TableSpec table, int topK, boolean recordPaths) {
        int cueIdx = -1;
        for (int i = 0; i < balls.length; i++) {
            if (balls[i].number == 0 && balls[i].onTable) { cueIdx = i; break; }
        }
        if (cueIdx < 0) return Collections.emptyList();
        BallState cue = balls[cueIdx];

        List<double[]> geos = new ArrayList<double[]>(32);
        for (int i = 0; i < balls.length; i++) {
            BallState b = balls[i];
            if (!b.onTable) continue;
            boolean legal = false;
            for (int lt : legalTargets) if (lt == b.number) { legal = true; break; }
            if (!legal) continue;

            for (int p = 0; p < 6; p++) {
                double ax = table.aimX[p], ay = table.aimY[p];
                double ox = ax - b.x, oy = ay - b.y;
                double oDist = Math.hypot(ox, oy);
                if (oDist < 1e-6) continue;
                double odx = ox / oDist, ody = oy / oDist;
                double gx = b.x - odx * (2.0 * BALL_RADIUS);
                double gy = b.y - ody * (2.0 * BALL_RADIUS);
                if (!table.inPlayableBounds(gx, gy)) continue;

                double cx = gx - cue.x, cy = gy - cue.y;
                double cDist = Math.hypot(cx, cy);
                if (cDist < 1e-6) continue;
                double cdx = cx / cDist, cdy = cy / cDist;
                double cosCut = cdx * odx + cdy * ody;
                if (cosCut <= 0.18) continue;

                if (!canBallReachPoint(cue.x, cue.y, gx, gy, 0, b.number, balls)) continue;
                if (!canBallReachPoint(b.x, b.y, ax, ay, 0, b.number, balls)) continue;

                double h = 60.0 * cosCut - 0.08 * (cDist + oDist);
                double pwr = recommendPower(cDist, oDist, cosCut, false);
                geos.add(new double[] { h, i, p, Math.atan2(cdy, cdx), pwr, cosCut, cDist, oDist });
            }
        }

        Collections.sort(geos, new Comparator<double[]>() {
            public int compare(double[] a, double[] b) {
                return Double.compare(b[0], a[0]);
            }
        });

        List<ShotCandidate> out = new ArrayList<ShotCandidate>(topK);
        int limit = Math.min(8, geos.size());
        for (int k = 0; k < limit; k++) {
            double[] g = geos.get(k);
            int tgtIdx = (int) g[1];
            int pIdx = (int) g[2];
            double ang = g[3];
            double pwr = g[4];
            double cosCut = g[5];
            double cDist = g[6];
            double oDist = g[7];

            SimOut sim = simulateShot(balls, cueIdx, tgtIdx, ang, pwr, table, false, recordPaths);
            if (!sim.targetPotted || sim.scratched || sim.earlyEight || sim.firstHit != balls[tgtIdx].number) {
                continue;
            }
            double leave = Math.max(0.0, 20.0 - 0.12 * sim.nextDist);
            double score = 60.0 * cosCut - 0.08 * (cDist + oDist) + leave + 5.0 * (sim.pottedCount - 1);
            double cutDeg = Math.toDegrees(Math.acos(Math.max(-1.0, Math.min(1.0, cosCut))));
            out.add(new ShotCandidate(
                    balls[tgtIdx].number, pIdx, false, ang, pwr, cutDeg, score,
                    sim.cuePath, sim.targetPath
            ));
            if (out.size() >= topK) break;
        }

        Collections.sort(out, new Comparator<ShotCandidate>() {
            public int compare(ShotCandidate a, ShotCandidate b) {
                return Double.compare(b.score, a.score);
            }
        });
        return out;
    }
}
