#!/usr/bin/env python3
"""Read-only live ADB telemetry dashboard for AimKing v23+ on PC.

Polls /sdcard/Android/data/com.xxxx.seconding/files/ via `adb shell` without
modifying device state or interrupting active matches.

Usage:
  python tools/live_monitor.py --once          # single snapshot
  python tools/live_monitor.py --interval 5    # live refresh every 5s
"""
from __future__ import annotations

import argparse
import math
import os
import subprocess
import sys
import time
from datetime import datetime

PKG_DIR = "/sdcard/Android/data/com.xxxx.seconding/files"
LABELS_8BALL = [
    "100", "200", "1K", "5K", "15K*", "20K",
    "100K", "150K*", "200K", "500K", "1M", "1.5M*",
    "2M", "5M", "8M", "10M", "15M*", "20M",
    "30M", "50M", "150M*", "200M*", "2B*",
]
PRIZES_8BALL = [
    100, 200, 1_000, 5_000, 15_000, 20_000,
    100_000, 150_000, 200_000, 500_000, 1_000_000, 1_500_000,
    2_000_000, 5_000_000, 8_000_000, 10_000_000, 15_000_000, 20_000_000,
    30_000_000, 50_000_000, 150_000_000, 200_000_000, 2_000_000_000,
]
MODES = {1: "STRIKE", 2: "SHIELD", 3: "PROBE"}


def fmt_coins(v: int) -> str:
    sign = "-" if v < 0 else ""
    a = abs(v)
    if a >= 1_000_000_000:
        return f"{sign}{a / 1e9:.2f}B"
    if a >= 1_000_000:
        return f"{sign}{a / 1e6:.2f}M"
    if a >= 1_000:
        return f"{sign}{a / 1e3:.1f}K"
    return f"{sign}{a:,}"


def parse_kv(text: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        out[k.strip()] = v.strip()
    return out


def parse_floats(csv: str, n: int) -> list[float]:
    parts = [p.strip() for p in csv.split(",") if p.strip()]
    vals = [float(p) for p in parts[:n]]
    while len(vals) < n:
        vals.append(0.0)
    return vals


def parse_ints(csv: str, n: int) -> list[int]:
    parts = [p.strip() for p in csv.split(",") if p.strip()]
    vals = [int(p) for p in parts[:n]]
    while len(vals) < n:
        vals.append(0)
    return vals


def fetch_snapshot(serial: str | None) -> tuple[str, dict[str, str], dict[str, str], dict[str, str]]:
    base_cmd = ["adb"]
    if serial:
        base_cmd += ["-s", serial]
    shell_cmd = (
        f"date '+%Y-%m-%d %H:%M:%S %Z'; "
        f"echo '===VAULT==='; cat {PKG_DIR}/humanizer_vault.properties 2>/dev/null; "
        f"SLOT=$(grep '^activeSlot=' {PKG_DIR}/humanizer_vault.properties 2>/dev/null | cut -d= -f2); "
        f"if [ -z \"$SLOT\" ]; then SLOT=1; fi; "
        f"echo '===CFG==='; cat {PKG_DIR}/stealth_cfg_s${{SLOT}}.properties 2>/dev/null; "
        f"echo '===BRAIN==='; cat {PKG_DIR}/aq_brain_s${{SLOT}}.properties 2>/dev/null"
    )
    res = subprocess.run(base_cmd + ["shell", shell_cmd], capture_output=True, text=True, timeout=10)
    if res.returncode != 0:
        raise RuntimeError(res.stderr.strip() or f"adb exited with code {res.returncode}")
    raw = res.stdout
    parts = raw.split("===VAULT===")
    dev_time = parts[0].strip().splitlines()[-1] if parts[0].strip() else datetime.now().strftime("%H:%M:%S")
    rest = parts[1] if len(parts) > 1 else ""
    v_txt, rest = (rest.split("===CFG===", 1) + [""])[:2]
    c_txt, b_txt = (rest.split("===BRAIN===", 1) + [""])[:2]
    return dev_time, parse_kv(v_txt), parse_kv(c_txt), parse_kv(b_txt)


def render(
    dev_time: str,
    vault: dict[str, str],
    cfg: dict[str, str],
    brain: dict[str, str],
    start_coins: int | None,
    start_ts: float,
    events: list[str],
) -> str:
    slot = vault.get("activeSlot", "1")
    model = vault.get(f"slot{slot}_model", "?")
    brand = vault.get(f"slot{slot}_brand", "?")
    coins = int(cfg.get("lastCoins", "0") or 0)
    peak = int(cfg.get("sessionPeakCoins", "0") or 0)
    day_start = int(cfg.get("dayStartCoins", "0") or 0)
    wins = int(cfg.get("totalWins", "0") or 0)
    losses = int(cfg.get("totalLosses", "0") or 0)
    tot_wl = wins + losses
    wr_all = (100.0 * wins / tot_wl) if tot_wl > 0 else 0.0
    sess_m = int(cfg.get("sessionMatches", "0") or 0)
    day_m = int(cfg.get("dailyMatches", "0") or 0)
    risk = int(cfg.get("smartRiskPct", "12") or 0)
    pause = cfg.get("pauseReason", "") or "READY"

    hud_mode = MODES.get(int(brain.get("hud.mode", "3") or 3), "PROBE")
    hud_tier = int(brain.get("hud.tier", "-1") or -1)
    hud_lbl = LABELS_8BALL[hud_tier] if 0 <= hud_tier < len(LABELS_8BALL) else "--"
    hud_bet = fmt_coins(PRIZES_8BALL[hud_tier] // 2) if 0 <= hud_tier < len(PRIZES_8BALL) else "--"
    hud_pbrk = float(brain.get("hud.pBrk", "0.5") or 0.5) * 100.0
    hud_heat = int(brain.get("hud.heat", "0") or 0)
    hud_pool = int(brain.get("hud.pool", "0") or 0)
    hud_wr20 = int(brain.get("hud.wr20", "-1") or -1)

    alt_my_a = float(brain.get("g8.altMyA", "4") or 4)
    alt_my_b = float(brain.get("g8.altMyB", "1") or 1)
    alt_op_a = float(brain.get("g8.altOppA", "4") or 4)
    alt_op_b = float(brain.get("g8.altOppB", "1") or 1)
    alt_my = 100.0 * alt_my_a / max(0.1, alt_my_a + alt_my_b)
    alt_op = 100.0 * alt_op_a / max(0.1, alt_op_a + alt_op_b)

    f_my_a = float(brain.get("g8.fAltMyA", "0") or 0)
    f_my_b = float(brain.get("g8.fAltMyB", "0") or 0)
    f_op_a = float(brain.get("g8.fAltOppA", "0") or 0)
    f_op_b = float(brain.get("g8.fAltOppB", "0") or 0)
    fast_str = ""
    if (f_my_a + f_my_b) > 0 and (f_op_a + f_op_b) > 0:
        f_my = 100.0 * f_my_a / (f_my_a + f_my_b)
        f_op = 100.0 * f_op_a / (f_op_a + f_op_b)
        fast_str = f" | Fast: {f_my:.0f}%/{f_op:.0f}%"

    matches = int(brain.get("g8.matches", "0") or 0)
    plays = parse_ints(brain.get("g8.plays", ""), 23)
    quar = parse_ints(brain.get("g8.quar", ""), 23)
    win_my_a = parse_floats(brain.get("g8.winMyA", ""), 23)
    win_my_b = parse_floats(brain.get("g8.winMyB", ""), 23)
    win_op_a = parse_floats(brain.get("g8.winOppA", ""), 23)
    win_op_b = parse_floats(brain.get("g8.winOppB", ""), 23)
    den_ema = parse_floats(brain.get("g8.denEma", ""), 23)

    h_matches = parse_ints(cfg.get("hourMatches", ""), 24)
    h_cheats = parse_ints(cfg.get("hourCheats", ""), 24)
    cur_hr = datetime.now().hour
    elapsed_min = max(0.01, (time.time() - start_ts) / 60.0)
    delta_coins = (coins - start_coins) if start_coins is not None else 0
    rate_hr = int(delta_coins / (elapsed_min / 60.0)) if elapsed_min >= 0.5 else 0

    lines = [
        "=" * 78,
        f" AimKing Live Monitor  |  {dev_time}  |  Slot {slot} ({brand} {model})",
        "=" * 78,
        f" Coins   : {coins:,} ({fmt_coins(coins)})   |  Watch Delta: {delta_coins:+,} ({fmt_coins(rate_hr)}/hr)",
        f" Baseline: dayStart={fmt_coins(day_start)}  peak={fmt_coins(peak)}  |  RiskCap: {'OFF' if risk <= 0 else f'{risk}%'}  |  Status: {pause}",
        f" Matches : {day_m} today / {sess_m} session  |  All-Time: {wins}W/{losses}L ({wr_all:.1f}%)  |  Hr {cur_hr:02d}: {h_matches[cur_hr]}m ({h_cheats[cur_hr]} toxic)",
        f" Brain   : {hud_mode} -> {hud_lbl} (Bet {hud_bet})  |  pBrk: {hud_pbrk:.1f}%  |  Alt: {alt_my:.1f}%/{alt_op:.1f}%{fast_str}",
        f" UEBA    : Heat={hud_heat}/100  |  Pool={hud_pool}%  |  20G WR={hud_wr20}%  |  WinStk={cfg.get('curWinStreak','0')}  LossStk={cfg.get('curLossStreak','0')}",
        "-" * 78,
        " Active / Affordable Tables (8-Ball):",
        f" {'Tier':<7} {'Bet':>7} {'Plays':>5} {'P(W|My)':>8} {'P(W|Opp)':>9} {'DenEMA':>7} {'ROI@pBrk':>9} {'Quar':>6}",
    ]
    p_brk = hud_pbrk / 100.0
    for i in range(23):
        fee = PRIZES_8BALL[i] // 2
        if plays[i] == 0 and fee > max(coins, 25_000):
            continue
        if plays[i] == 0 and LABELS_8BALL[i].endswith("*"):
            continue
        if plays[i] == 0 and fee < coins // 80 and i > 3:
            continue
        p_my = win_my_a[i] / max(0.1, win_my_a[i] + win_my_b[i])
        p_op = win_op_a[i] / max(0.1, win_op_a[i] + win_op_b[i])
        p_w = p_brk * p_my + (1.0 - p_brk) * p_op
        roi = (2.0 * p_w - 1.0) - 0.35 * (1.0 - p_brk) * den_ema[i]
        q_rem = max(0, quar[i] - matches)
        q_str = f"-{q_rem}m" if q_rem > 0 else "OK"
        lines.append(
            f" {LABELS_8BALL[i]:<7} {fmt_coins(fee):>7} {plays[i]:>5} "
            f"{p_my*100:>7.1f}% {p_op*100:>8.1f}% {den_ema[i]:>7.3f} {roi*100:>+8.1f}% {q_str:>6}"
        )

    if events:
        lines.append("-" * 78)
        lines.append(" Recent Live Events:")
        for ev in events[-6:]:
            lines.append(f"   {ev}")
    lines.append("=" * 78)
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(description="Read-only live ADB monitor for AimKing")
    ap.add_argument("--once", action="store_true", help="Print a single snapshot and exit")
    ap.add_argument("--interval", type=float, default=5.0, help="Refresh interval in seconds (default 5)")
    ap.add_argument("--serial", default=None, help="Optional ADB device serial")
    args = ap.parse_args()

    start_coins: int | None = None
    start_ts = time.time()
    prev_matches: int | None = None
    prev_coins: int | None = None
    events: list[str] = []

    try:
        while True:
            dev_time, vault, cfg, brain = fetch_snapshot(args.serial)
            coins = int(cfg.get("lastCoins", "0") or 0)
            matches = int(brain.get("g8.matches", "0") or 0)
            if start_coins is None:
                start_coins = coins
            if prev_matches is not None and matches > prev_matches:
                lt = int(brain.get("g8.lastTier", "-1") or -1)
                lbl = LABELS_8BALL[lt] if 0 <= lt < len(LABELS_8BALL) else f"T{lt}"
                dc = coins - (prev_coins or coins)
                rw = int(brain.get("g8.rWin", "0") or 0)
                rd = int(brain.get("g8.rDen", "0") or 0)
                res_tag = "WIN" if (rw & 1) else ("DENIAL" if (rd & 1) else "LOSS")
                events.append(f"[{dev_time.split()[-2] if ' ' in dev_time else dev_time}] Match #{matches} @ {lbl}: {res_tag} ({dc:+,} coins)")
            prev_matches = matches
            prev_coins = coins

            if not args.once:
                os.system("cls" if os.name == "nt" else "clear")
            print(render(dev_time, vault, cfg, brain, start_coins, start_ts, events), flush=True)
            if args.once:
                return 0
            time.sleep(max(1.0, args.interval))
    except KeyboardInterrupt:
        print("\n[Stopped live monitor]")
        return 0
    except Exception as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
