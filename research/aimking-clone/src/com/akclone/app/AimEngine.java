package com.akclone.app;

import android.graphics.Bitmap;

/**
 * No-root aim assist: reads the screen (MediaProjection), finds the blue table felt,
 * the white cue ball and the game's white aim guideline, then extends the line
 * with wall reflections. Coordinates returned are in full-screen pixels.
 */
public class AimEngine {
    private static final int SCALE = 4;

    public float[] process(Bitmap full) {
        int w = full.getWidth() / SCALE;
        int h = full.getHeight() / SCALE;
        if (w < 16 || h < 16) return null;
        Bitmap small = Bitmap.createScaledBitmap(full, w, h, false);
        int[] px = new int[w * h];
        small.getPixels(px, 0, w, 0, 0, w, h);
        small.recycle();

        // 1. blue felt mask -> largest connected component = table
        boolean[] felt = new boolean[w * h];
        for (int i = 0; i < w * h; i++) {
            int c = px[i];
            int r = (c >> 16) & 0xff, g = (c >> 8) & 0xff, b = c & 0xff;
            felt[i] = b > r + 40 && g > r + 20 && b > 100;
        }
        int[] box = largestComponentBox(felt, w, h);
        if (box == null) return null;
        int minX = box[0], minY = box[1], maxX = box[2], maxY = box[3];
        if (maxX - minX < 40 || maxY - minY < 40) return null;

        // 2. white mask inside table bbox
        boolean[] white = new boolean[w * h];
        for (int y = minY; y <= maxY; y++) {
            for (int x = minX; x <= maxX; x++) {
                int c = px[y * w + x];
                int r = (c >> 16) & 0xff, g = (c >> 8) & 0xff, b = c & 0xff;
                white[y * w + x] = r > 200 && g > 200 && b > 200;
            }
        }

        // 3. white blobs: cue ball = round blob, guideline = long thin blob
        boolean[] seen = new boolean[w * h];
        int[] qx = new int[w * h];
        int[] qy = new int[w * h];
        int cueCx = -1, cueCy = -1, cueArea = 0;
        int guideArea = 0, guideX1 = -1, guideY1 = -1, guideX2 = -1, guideY2 = -1;
        for (int y = minY; y <= maxY; y++) {
            for (int x = minX; x <= maxX; x++) {
                int idx = y * w + x;
                if (!white[idx] || seen[idx]) continue;
                int head = 0, tail = 0;
                qx[tail] = x; qy[tail] = y; tail++;
                seen[idx] = true;
                int area = 0, sx = 0, sy = 0;
                int bx0 = x, bx1 = x, by0 = y, by1 = y;
                while (head < tail) {
                    int cx = qx[head], cy = qy[head]; head++;
                    area++; sx += cx; sy += cy;
                    if (cx < bx0) bx0 = cx;
                    if (cx > bx1) bx1 = cx;
                    if (cy < by0) by0 = cy;
                    if (cy > by1) by1 = cy;
                    for (int d = 0; d < 4; d++) {
                        int nx = cx + (d == 0 ? 1 : d == 1 ? -1 : 0);
                        int ny = cy + (d == 2 ? 1 : d == 3 ? -1 : 0);
                        if (nx < minX || nx > maxX || ny < minY || ny > maxY) continue;
                        int ni = ny * w + nx;
                        if (white[ni] && !seen[ni]) {
                            seen[ni] = true;
                            qx[tail] = nx; qy[tail] = ny; tail++;
                        }
                    }
                }
                int bw = bx1 - bx0 + 1, bh = by1 - by0 + 1;
                double aspect = (double) Math.max(bw, bh) / Math.max(1, Math.min(bw, bh));
                if (aspect < 1.8 && area > 120 && area > cueArea) {
                    cueArea = area;
                    cueCx = sx / area;
                    cueCy = sy / area;
                } else if (aspect > 2.5 && area > guideArea) {
                    guideArea = area;
                    // endpoints: farthest pair along the blob's principal axis
                    guideX1 = bx0; guideY1 = (by0 + by1) / 2;
                    guideX2 = bx1; guideY2 = (by0 + by1) / 2;
                }
            }
        }
        if (cueCx < 0 || guideX1 < 0) return null;

        // 4. direction: from cue ball to the guideline end farther from the cue ball
        double d1 = Math.hypot(guideX1 - cueCx, guideY1 - cueCy);
        double d2 = Math.hypot(guideX2 - cueCx, guideY2 - cueCy);
        double ex = d1 > d2 ? guideX1 : guideX2;
        double ey = d1 > d2 ? guideY1 : guideY2;
        double dirX = ex - cueCx, dirY = ey - cueCy;
        double len = Math.hypot(dirX, dirY);
        if (len < 1) return null;
        dirX /= len;
        dirY /= len;

        // 5. raycast from cue ball to table edge with one reflection
        double[] p1 = rayToBox(cueCx, cueCy, dirX, dirY, minX, minY, maxX, maxY);
        if (p1 == null) return null;
        float[] out = new float[4];
        out[0] = (float) (cueCx * SCALE);
        out[1] = (float) (cueCy * SCALE);
        out[2] = (float) (p1[0] * SCALE);
        out[3] = (float) (p1[1] * SCALE);
        return out;
    }

    private static int[] largestComponentBox(boolean[] mask, int w, int h) {
        boolean[] seen = new boolean[w * h];
        int[] qx = new int[w * h];
        int[] qy = new int[w * h];
        int bestArea = 0;
        int[] best = null;
        for (int y = 0; y < h; y++) {
            for (int x = 0; x < w; x++) {
                int idx = y * w + x;
                if (!mask[idx] || seen[idx]) continue;
                int head = 0, tail = 0;
                qx[tail] = x; qy[tail] = y; tail++;
                seen[idx] = true;
                int area = 0, bx0 = x, bx1 = x, by0 = y, by1 = y;
                while (head < tail) {
                    int cx = qx[head], cy = qy[head]; head++;
                    area++;
                    if (cx < bx0) bx0 = cx;
                    if (cx > bx1) bx1 = cx;
                    if (cy < by0) by0 = cy;
                    if (cy > by1) by1 = cy;
                    for (int d = 0; d < 4; d++) {
                        int nx = cx + (d == 0 ? 1 : d == 1 ? -1 : 0);
                        int ny = cy + (d == 2 ? 1 : d == 3 ? -1 : 0);
                        if (nx < 0 || nx >= w || ny < 0 || ny >= h) continue;
                        int ni = ny * w + nx;
                        if (mask[ni] && !seen[ni]) {
                            seen[ni] = true;
                            qx[tail] = nx; qy[tail] = ny; tail++;
                        }
                    }
                }
                if (area > bestArea) {
                    bestArea = area;
                    best = new int[]{bx0, by0, bx1, by1};
                }
            }
        }
        return best;
    }

    private static double[] rayToBox(double x, double y, double dx, double dy,
                                     double minX, double minY, double maxX, double maxY) {
        double tMin = Double.MAX_VALUE;
        if (dx > 1e-6) tMin = Math.min(tMin, (maxX - x) / dx);
        if (dx < -1e-6) tMin = Math.min(tMin, (minX - x) / dx);
        if (dy > 1e-6) tMin = Math.min(tMin, (maxY - y) / dy);
        if (dy < -1e-6) tMin = Math.min(tMin, (minY - y) / dy);
        if (tMin == Double.MAX_VALUE || tMin < 0) return null;
        return new double[]{x + dx * tMin, y + dy * tMin};
    }
}
