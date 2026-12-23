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
import re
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
FEES_8BALL = [p // 2 for p in PRIZES_8BALL]
LABELS_9BALL = [
    "9B-100", "9B-500", "9B-2.5K", "9B-10K", "9B-50K",
    "9B-100K", "9B-500K", "9B-2.5M", "9B-10M",
]
FEES_9BALL = [100, 500, 2_500, 10_000, 50_000, 100_000, 500_000, 2_500_000, 10_000_000]
MODES = {1: "STRIKE", 2: "SHIELD", 3: "PROBE"}
_TIME_RE = re.compile(r"\b(\d{2}):(\d{2}):(\d{2})\b")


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


def safe_int(d: dict[str, str], k: str, default: int = 0) -> int:
    raw = d.get(k, "")
    if raw == "":
        return default
    try:
        return int(raw)
    except ValueError:
        try:
            v = float(raw)
            return int(v) if math.isfinite(v) else default
        except ValueError:
            return default


def safe_float(d: dict[str, str], k: str, default: float = 0.0) -> float:
    raw = d.get(k, "")
    if raw == "":
        return default
    try:
        v = float(raw)
        return v if math.isfinite(v) else default
    except ValueError:
        return default


def parse_floats(csv: str, n: int, default: float = 0.0) -> list[float]:
    parts = [p.strip() for p in csv.split(",") if p.strip()]
    vals: list[float] = []
    for p in parts[:n]:
        try:
            v = float(p)
            vals.append(v if math.isfinite(v) else default)
        except ValueError:
            vals.append(default)
    while len(vals) < n:
        vals.append(default)
    return vals


def parse_ints(csv: str, n: int, default: int = 0) -> list[int]:
    parts = [p.strip() for p in csv.split(",") if p.strip()]
    vals: list[int] = []
    for p in parts[:n]:
        try:
            vals.append(int(p))
        except ValueError:
            vals.append(default)
    while len(vals) < n:
        vals.append(default)
    return vals


def fmt_risk_cap(risk: int) -> str:
    if risk == 0:
        return "OFF"
    if risk < 0:
        return f"Flat {-risk}%"
    return f"{risk}%"


def extract_clock_hms(dev_time: str) -> str:
    m = _TIME_RE.search(dev_time)
    return m.group(0) if m else dev_time


def extract_device_hour(dev_time: str) -> int:
    m = _TIME_RE.search(dev_time)
    if m:
        hr = int(m.group(1))
        if 0 <= hr < 24:
            return hr
    return datetime.now().hour


def fetch_snapshot(serial: str | None) -> tuple[str, int, dict[str, str], dict[str, str], dict[str, str]]:
    base_cmd = ["adb"]
    if serial:
        base_cmd += ["-s", serial]
    shell_cmd = (
        f"date '+%Y-%m-%d %H:%M:%S %Z'; "
        f"date '+%s'; "
        f"echo '===VAULT==='; cat {PKG_DIR}/humanizer_vault.properties 2>/dev/null || true; "
        f"SLOT=$(grep '^activeSlot=' {PKG_DIR}/humanizer_vault.properties 2>/dev/null | cut -d= -f2 | tr -d '\\r\\n '); "
        f"if [ -z \"$SLOT\" ]; then SLOT=1; fi; "
        f"echo '===CFG==='; (cat {PKG_DIR}/stealth_cfg_s${{SLOT}}.properties 2>/dev/null "
        f"|| ([ \"$SLOT\" = \"1\" ] && cat {PKG_DIR}/stealth_cfg.properties 2>/dev/null)) || true; "
        f"echo '===BRAIN==='; (cat {PKG_DIR}/aq_brain_s${{SLOT}}.properties 2>/dev/null "
        f"|| ([ \"$SLOT\" = \"1\" ] && cat {PKG_DIR}/aq_brain_v20.properties 2>/dev/null)) || true"
    )
    res = subprocess.run(
        base_cmd + ["shell", shell_cmd],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=10,
    )
    if res.returncode != 0:
        raise RuntimeError(res.stderr.strip() or f"adb exited with code {res.returncode}")
    raw = res.stdout
    parts = raw.split("===VAULT===")
    header_lines = [ln.strip() for ln in parts[0].splitlines() if ln.strip()]
    dev_time = header_lines[0] if header_lines else datetime.now().strftime("%H:%M:%S")
    dev_epoch_s = int(time.time())
    if len(header_lines) >= 2:
        try:
            dev_epoch_s = int(header_lines[1])
        except ValueError:
            pass
    rest = parts[1] if len(parts) > 1 else ""
    v_txt, rest = (rest.split("===CFG===", 1) + [""])[:2]
    c_txt, b_txt = (rest.split("===BRAIN===", 1) + [""])[:2]
    return dev_time, dev_epoch_s, parse_kv(v_txt), parse_kv(c_txt), parse_kv(b_txt)


def render(
    dev_time: str,
    dev_epoch_s: int,
    vault: dict[str, str],
    cfg: dict[str, str],
    brain: dict[str, str],
    start_coins: int | None,
    start_ts: float,
    events: list[str],
) -> str:
    slot = vault.get("activeSlot", "1").strip() or "1"
    model = vault.get(f"slot{slot}_model", "?")
    brand = vault.get(f"slot{slot}_brand", "?")
    coins = safe_int(cfg, "lastCoins", 0)
    peak = safe_int(cfg, "sessionPeakCoins", 0)
    day_start = safe_int(cfg, "dayStartCoins", 0)
    wins = safe_int(cfg, "totalWins", 0)
    losses = safe_int(cfg, "totalLosses", 0)
    tot_wl = wins + losses
    wr_all = (100.0 * wins / tot_wl) if tot_wl > 0 else 0.0
    sess_m = safe_int(cfg, "sessionMatches", 0)
    day_m = safe_int(cfg, "dailyMatches", 0)
    risk = safe_int(cfg, "smartRiskPct", 12)
    pause_raw = cfg.get("pauseReason", "").strip()
    cd_until_ms = safe_int(cfg, "cooldownUntilMs", 0)
    now_ms = dev_epoch_s * 1000
    if pause_raw:
        if cd_until_ms > now_ms:
            rem_s = (cd_until_ms - now_ms + 999) // 1000
            pause = f"{pause_raw} ({rem_s // 60}m{rem_s % 60:02d}s)"
        elif cd_until_ms > 0:
            pause = f"{pause_raw} (expired)"
        else:
            pause = pause_raw
    else:
        pause = "READY"

    hud_gt = safe_int(brain, "hud.gt", 0)
    is_9ball = (hud_gt == 1)
    pfx = "g9." if is_9ball else "g8."
    labels = LABELS_9BALL if is_9ball else LABELS_8BALL
    fees = FEES_9BALL if is_9ball else FEES_8BALL
    num_tiers = len(labels)
    game_name = "9-Ball" if is_9ball else "8-Ball"

    hud_mode = MODES.get(safe_int(brain, "hud.mode", 3), "PROBE")
    hud_tier = safe_int(brain, "hud.tier", -1)
    hud_lbl = labels[hud_tier] if 0 <= hud_tier < num_tiers else "--"
    hud_bet = fmt_coins(fees[hud_tier]) if 0 <= hud_tier < num_tiers else "--"
    hud_pbrk = safe_float(brain, "hud.pBrk", 0.5) * 100.0
    hud_heat = safe_int(brain, "hud.heat", 0)
    hud_pool = safe_int(brain, "hud.pool", 0)
    hud_wr20 = safe_int(brain, "hud.wr20", -1)
    wr20_str = "N/A" if hud_wr20 < 0 else f"{hud_wr20}%"

    alt_my_a = safe_float(brain, f"{pfx}altMyA", 4.0)
    alt_my_b = safe_float(brain, f"{pfx}altMyB", 1.0)
    alt_op_a = safe_float(brain, f"{pfx}altOppA", 4.0)
    alt_op_b = safe_float(brain, f"{pfx}altOppB", 1.0)
    alt_my = 100.0 * alt_my_a / max(0.1, alt_my_a + alt_my_b)
    alt_op = 100.0 * alt_op_a / max(0.1, alt_op_a + alt_op_b)

    f_my_a = safe_float(brain, f"{pfx}fAltMyA", 0.0)
    f_my_b = safe_float(brain, f"{pfx}fAltMyB", 0.0)
    f_op_a = safe_float(brain, f"{pfx}fAltOppA", 0.0)
    f_op_b = safe_float(brain, f"{pfx}fAltOppB", 0.0)
    fast_str = ""
    if (f_my_a + f_my_b) > 0 and (f_op_a + f_op_b) > 0:
        f_my = 100.0 * f_my_a / (f_my_a + f_my_b)
        f_op = 100.0 * f_op_a / (f_op_a + f_op_b)
        fast_str = f" | Fast: {f_my:.0f}%/{f_op:.0f}%"

    has_brain = any(k.startswith(pfx) for k in brain)
    matches = safe_int(brain, f"{pfx}matches", 0)
    plays = parse_ints(brain.get(f"{pfx}plays", ""), num_tiers)
    quar = parse_ints(brain.get(f"{pfx}quar", ""), num_tiers)
    win_my_a = parse_floats(brain.get(f"{pfx}winMyA", ""), num_tiers)
    win_my_b = parse_floats(brain.get(f"{pfx}winMyB", ""), num_tiers)
    win_op_a = parse_floats(brain.get(f"{pfx}winOppA", ""), num_tiers)
    win_op_b = parse_floats(brain.get(f"{pfx}winOppB", ""), num_tiers)
    den_ema = parse_floats(brain.get(f"{pfx}denEma", ""), num_tiers)

    h_matches = parse_ints(cfg.get("hourMatches", ""), 24)
    h_cheats = parse_ints(cfg.get("hourCheats", ""), 24)
    cur_hr = extract_device_hour(dev_time)
    elapsed_min = max(0.01, (time.time() - start_ts) / 60.0)
    delta_coins = (coins - start_coins) if start_coins is not None else 0
    rate_hr = int(delta_coins / (elapsed_min / 60.0)) if elapsed_min >= 0.5 else 0

    err_cnt = safe_int(cfg, "errCount", 0)
    last_err = cfg.get("lastErr", "").strip()
    err_str = f"  |  Errs={err_cnt}" + (f" ({last_err[:34]})" if err_cnt > 0 and last_err else "")
    lines = [
        "=" * 78,
        f" AimKing Live Monitor  |  {dev_time}  |  Slot {slot} ({brand} {model})",
        "=" * 78,
        f" Coins   : {coins:,} ({fmt_coins(coins)})   |  Watch Delta: {delta_coins:+,} ({fmt_coins(rate_hr)}/hr)",
        f" Baseline: dayStart={fmt_coins(day_start)}  peak={fmt_coins(peak)}  |  RiskCap: {fmt_risk_cap(risk)}  |  Status: {pause}",
        f" Matches : {day_m} today / {sess_m} session  |  All-Time: {wins}W/{losses}L ({wr_all:.1f}%)  |  Hr {cur_hr:02d}: {h_matches[cur_hr]}m ({h_cheats[cur_hr]} toxic)",
        f" Brain   : {hud_mode} -> {hud_lbl} (Bet {hud_bet})  |  pBrk: {hud_pbrk:.1f}%  |  Alt: {alt_my:.1f}%/{alt_op:.1f}%{fast_str}",
        f" UEBA    : Heat={hud_heat}/100  |  Pool={hud_pool}%  |  20G WR={wr20_str}  |  WinStk={safe_int(cfg, 'curWinStreak', 0)}  LossStk={safe_int(cfg, 'curLossStreak', 0)}{err_str}",
        "-" * 78,
        f" Active / Affordable Tables ({game_name}):",
        f" {'Tier':<7} {'Bet':>7} {'Plays':>5} {'P(W|My)':>8} {'P(W|Opp)':>9} {'DenEMA':>7} {'ROI@pBrk':>9} {'Quar':>6}",
    ]
    if not has_brain:
        lines.append("   (no brain telemetry yet for this slot)")
    else:
        p_brk = hud_pbrk / 100.0
        for i in range(num_tiers):
            fee = fees[i]
            if plays[i] == 0 and fee > max(coins, 25_000):
                continue
            if plays[i] == 0 and labels[i].endswith("*"):
                continue
            if plays[i] == 0 and fee < coins // 80 and i > (1 if is_9ball else 3):
                continue
            my_den = win_my_a[i] + win_my_b[i]
            op_den = win_op_a[i] + win_op_b[i]
            p_my = (win_my_a[i] / my_den) if my_den > 1e-6 else 0.725
            p_op = (win_op_a[i] / op_den) if op_den > 1e-6 else 0.36
            p_w = p_brk * p_my + (1.0 - p_brk) * p_op
            roi = (2.0 * p_w - 1.0) - 0.35 * (1.0 - p_brk) * den_ema[i]
            q_rem = max(0, quar[i] - matches)
            q_str = f"-{q_rem}m" if q_rem > 0 else "OK"
            lines.append(
                f" {labels[i]:<7} {fmt_coins(fee):>7} {plays[i]:>5} "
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
    prev_slot: str | None = None
    prev_gt: int | None = None
    prev_matches: int | None = None
    prev_coins: int | None = None
    events: list[str] = []

    try:
        while True:
            try:
                dev_time, dev_epoch_s, vault, cfg, brain = fetch_snapshot(args.serial)
                slot = vault.get("activeSlot", "1").strip() or "1"
                hud_gt = safe_int(brain, "hud.gt", 0)
                is_9ball = (hud_gt == 1)
                pfx = "g9." if is_9ball else "g8."
                labels = LABELS_9BALL if is_9ball else LABELS_8BALL

                coins = safe_int(cfg, "lastCoins", 0)
                matches = safe_int(brain, f"{pfx}matches", 0)
                if prev_slot is not None and slot != prev_slot:
                    start_coins = coins
                    start_ts = time.time()
                    prev_matches = matches
                    prev_coins = coins
                    prev_gt = hud_gt
                    events.append(f"[{extract_clock_hms(dev_time)}] Switched to Slot {slot} ({fmt_coins(coins)})")
                else:
                    if start_coins is None:
                        start_coins = coins
                    if prev_gt is not None and hud_gt != prev_gt:
                        prev_matches = matches
                    if prev_matches is not None and matches > prev_matches:
                        lt = safe_int(brain, f"{pfx}lastTier", -1)
                        lbl = labels[lt] if 0 <= lt < len(labels) else f"T{lt}"
                        dc = (coins - prev_coins) if prev_coins is not None else 0
                        rw = safe_int(brain, f"{pfx}rWin", 0)
                        rd = safe_int(brain, f"{pfx}rDen", 0)
                        res_tag = "WIN" if (rw & 1) else ("DENIAL" if (rd & 1) else "LOSS")
                        events.append(
                            f"[{extract_clock_hms(dev_time)}] Match #{matches} @ {lbl}: {res_tag} ({dc:+,} coins)"
                        )
                prev_slot = slot
                prev_gt = hud_gt
                prev_matches = matches
                prev_coins = coins

                if not args.once:
                    os.system("cls" if os.name == "nt" else "clear")
                print(render(dev_time, dev_epoch_s, vault, cfg, brain, start_coins, start_ts, events), flush=True)
                if args.once:
                    return 0
            except Exception as exc:
                if args.once:
                    print(f"[ERROR] {exc}", file=sys.stderr)
                    return 1
                print(f"[WARN {datetime.now().strftime('%H:%M:%S')}] Poll failed ({exc}); retrying...", file=sys.stderr, flush=True)
            time.sleep(max(1.0, args.interval))
    except KeyboardInterrupt:
        print("\n[Stopped live monitor]")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
