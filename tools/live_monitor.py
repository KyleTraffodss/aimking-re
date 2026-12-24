#!/usr/bin/env python3
"""Read-only live ADB monitor (Terminal & Web UI) untuk AimKing v23+ di PC.

Membaca file state dari /sdcard/Android/data/com.xxxx.seconding/files/ lewat
`adb shell` secara read-only tanpa mengganggu match yang sedang berjalan.

Cara pakai:
  python tools/live_monitor.py --web              # Buka Web UI live di browser (http://127.0.0.1:8787)
  python tools/live_monitor.py --web --port 8787  # Pilih port custom
  python tools/live_monitor.py --interval 5       # Mode terminal live refresh tiap 5 detik
  python tools/live_monitor.py --once             # Cek 1 kali di terminal lalu keluar
"""
from __future__ import annotations

import argparse
from datetime import datetime
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import math
import os
import re
import subprocess
import sys
import threading
import time
import webbrowser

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
MODE_INFO = {
    1: ("SERANG", "STRIKE", "Break kita kuat — naik ke meja profit terbaik"),
    2: ("BUANG BREAK", "SHIELD", "Giliran break lawan — main di meja murah dulu"),
    3: ("CEK OMBAK", "PROBE", "Pola break belum tegas — main aman sambil baca ritme"),
}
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


def fmt_coins_signed(v: int) -> str:
    if v == 0:
        return "0"
    return ("+" if v > 0 else "") + fmt_coins(v)


def fmt_risk_cap(risk: int) -> str:
    if risk == 0:
        return "BEBAS (100%)"
    if risk < 0:
        return f"Flat {-risk}% (Anti All-In)"
    return f"{risk}% (Dinamis)"


def fmt_heat_label(heat: int) -> tuple[str, str]:
    if heat >= 68:
        return "Tinggi", "danger"
    if heat >= 42:
        return "Sedang", "warn"
    return "Aman", "healthy"


def fmt_pool_label(pool: int) -> tuple[str, str]:
    if pool >= 75:
        return "Shadow Pool!", "danger"
    if pool >= 45:
        return "Waspada", "warn"
    return "Bersih", "healthy"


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
        raise RuntimeError(res.stderr.strip() or f"ADB gagal (kode {res.returncode})")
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


class MonitorTracker:
    """Thread-safe tracker state untuk CLI maupun Web UI."""

    def __init__(self, serial: str | None = None):
        self.serial = serial
        self._lock = threading.Lock()
        self.start_coins: int | None = None
        self.start_ts = time.time()
        self.prev_slot: str | None = None
        self.prev_gt: int | None = None
        self.prev_matches: int | None = None
        self.prev_coins: int | None = None
        self.events: list[dict[str, object]] = []
        self.history: list[dict[str, object]] = []
        self.last_state: dict[str, object] | None = None

    def poll(self) -> dict[str, object]:
        try:
            dev_time, dev_epoch_s, vault, cfg, brain = fetch_snapshot(self.serial)
            with self._lock:
                state = self._build_state(dev_time, dev_epoch_s, vault, cfg, brain)
                self.last_state = state
                return state
        except Exception as exc:
            with self._lock:
                err_msg = str(exc)
                if self.last_state is not None:
                    stale = dict(self.last_state)
                    stale["connected"] = False
                    stale["errorMessage"] = err_msg
                    stale["polledAt"] = datetime.now().strftime("%H:%M:%S")
                    return stale
                return {
                    "connected": False,
                    "errorMessage": err_msg,
                    "polledAt": datetime.now().strftime("%H:%M:%S"),
                }

    def _build_state(
        self,
        dev_time: str,
        dev_epoch_s: int,
        vault: dict[str, str],
        cfg: dict[str, str],
        brain: dict[str, str],
    ) -> dict[str, object]:
        slot = vault.get("activeSlot", "1").strip() or "1"
        model = vault.get(f"slot{slot}_model", "?")
        brand = vault.get(f"slot{slot}_brand", "?")
        hud_gt = safe_int(brain, "hud.gt", 0)
        is_9ball = (hud_gt == 1)
        pfx = "g9." if is_9ball else "g8."
        labels = LABELS_9BALL if is_9ball else LABELS_8BALL
        fees = FEES_9BALL if is_9ball else FEES_8BALL
        num_tiers = len(labels)
        game_name = "9-Ball" if is_9ball else "8-Ball"

        coins = safe_int(cfg, "lastCoins", 0)
        peak = safe_int(cfg, "sessionPeakCoins", 0)
        day_start = safe_int(cfg, "dayStartCoins", 0)
        wins = safe_int(cfg, "totalWins", 0)
        losses = safe_int(cfg, "totalLosses", 0)
        tot_wl = wins + losses
        wr_all = round((100.0 * wins / tot_wl), 1) if tot_wl > 0 else 0.0
        sess_m = safe_int(cfg, "sessionMatches", 0)
        day_m = safe_int(cfg, "dailyMatches", 0)
        risk = safe_int(cfg, "smartRiskPct", 12)
        win_stk = safe_int(cfg, "curWinStreak", 0)
        loss_stk = safe_int(cfg, "curLossStreak", 0)
        err_cnt = safe_int(cfg, "errCount", 0)
        last_err = cfg.get("lastErr", "").strip()
        fortress_ab = cfg.get("fortressAb", "").strip() or "WAIT"
        fortress_id = cfg.get("fortressId", "").strip() or "WAIT"
        fortress_ov = cfg.get("fortressOv", "").strip() or "WAIT"
        aging_days = safe_int(cfg, "accountActiveDays", 1)
        aging_on = cfg.get("accountAgingEnabled", "true").strip().lower() != "false"

        pause_raw = cfg.get("pauseReason", "").strip()
        cd_until_ms = safe_int(cfg, "cooldownUntilMs", 0)
        now_ms = dev_epoch_s * 1000
        if pause_raw:
            if cd_until_ms > now_ms:
                rem_s = (cd_until_ms - now_ms + 999) // 1000
                pause_text = f"JEDA: {pause_raw} ({rem_s // 60}m {rem_s % 60:02d}d)"
                pause_tone = "warn"
            elif cd_until_ms > 0:
                pause_text = f"{pause_raw} (selesai)"
                pause_tone = "healthy"
            else:
                pause_text = f"JEDA: {pause_raw}"
                pause_tone = "warn"
        else:
            pause_text = "SIAP MAIN"
            pause_tone = "healthy"

        mode_id = safe_int(brain, "hud.mode", 3)
        mode_id_name, mode_code, mode_desc = MODE_INFO.get(mode_id, MODE_INFO[3])
        hud_tier = safe_int(brain, "hud.tier", -1)
        hud_lbl = labels[hud_tier] if 0 <= hud_tier < num_tiers else "--"
        hud_bet = fees[hud_tier] if 0 <= hud_tier < num_tiers else 0
        hud_pbrk = round(safe_float(brain, "hud.pBrk", 0.5) * 100.0, 1)
        hud_heat = safe_int(brain, "hud.heat", 0)
        hud_pool = safe_int(brain, "hud.pool", 0)
        hud_wr20 = safe_int(brain, "hud.wr20", -1)
        heat_lbl, heat_tone = fmt_heat_label(hud_heat)
        pool_lbl, pool_tone = fmt_pool_label(hud_pool)

        alt_my_a = safe_float(brain, f"{pfx}altMyA", 4.0)
        alt_my_b = safe_float(brain, f"{pfx}altMyB", 1.0)
        alt_op_a = safe_float(brain, f"{pfx}altOppA", 4.0)
        alt_op_b = safe_float(brain, f"{pfx}altOppB", 1.0)
        alt_my = round(100.0 * alt_my_a / max(0.1, alt_my_a + alt_my_b), 1)
        alt_op = round(100.0 * alt_op_a / max(0.1, alt_op_a + alt_op_b), 1)

        f_my_a = safe_float(brain, f"{pfx}fAltMyA", 0.0)
        f_my_b = safe_float(brain, f"{pfx}fAltMyB", 0.0)
        f_op_a = safe_float(brain, f"{pfx}fAltOppA", 0.0)
        f_op_b = safe_float(brain, f"{pfx}fAltOppB", 0.0)
        fast_alt_my = round(100.0 * f_my_a / (f_my_a + f_my_b), 0) if (f_my_a + f_my_b) > 0 else None
        fast_alt_op = round(100.0 * f_op_a / (f_op_a + f_op_b), 0) if (f_op_a + f_op_b) > 0 else None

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
        clock_hms = extract_clock_hms(dev_time)

        if self.prev_slot is not None and slot != self.prev_slot:
            self.start_coins = coins
            self.start_ts = time.time()
            self.prev_matches = matches
            self.prev_coins = coins
            self.prev_gt = hud_gt
            self.history.clear()
            self.events.append({
                "time": clock_hms,
                "kind": "INFO",
                "title": f"Pindah ke Slot {slot}",
                "detail": f"Saldo {fmt_coins(coins)}",
                "delta": 0,
            })
        else:
            if self.start_coins is None:
                self.start_coins = coins
            if self.prev_gt is not None and hud_gt != self.prev_gt:
                self.prev_matches = matches
            if self.prev_matches is not None and matches > self.prev_matches:
                lt = safe_int(brain, f"{pfx}lastTier", -1)
                lbl = labels[lt] if 0 <= lt < len(labels) else f"T{lt}"
                dc = (coins - self.prev_coins) if self.prev_coins is not None else 0
                rw = safe_int(brain, f"{pfx}rWin", 0)
                rd = safe_int(brain, f"{pfx}rDen", 0)
                if rw & 1:
                    kind, title = "WIN", f"Match #{matches} · Meja {lbl}"
                elif rd & 1:
                    kind, title = "DENIAL", f"Match #{matches} · Meja {lbl} (Kena Sapu Lawan)"
                else:
                    kind, title = "LOSS", f"Match #{matches} · Meja {lbl}"
                self.events.append({
                    "time": clock_hms,
                    "kind": kind,
                    "title": title,
                    "detail": fmt_coins_signed(dc),
                    "delta": dc,
                })
                if len(self.events) > 30:
                    self.events = self.events[-30:]

        self.prev_slot = slot
        self.prev_gt = hud_gt
        self.prev_matches = matches
        self.prev_coins = coins

        if not self.history or self.history[-1]["coins"] != coins or len(self.history) == 1:
            self.history.append({"time": clock_hms, "coins": coins})
            if len(self.history) > 120:
                self.history = self.history[-120:]

        elapsed_min = max(0.01, (time.time() - self.start_ts) / 60.0)
        delta_coins = coins - (self.start_coins if self.start_coins is not None else coins)
        rate_hr = int(delta_coins / (elapsed_min / 60.0)) if elapsed_min >= 0.5 else 0

        tables: list[dict[str, object]] = []
        if has_brain:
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
                tables.append({
                    "tier": i,
                    "label": labels[i],
                    "bet": fee,
                    "betShort": fmt_coins(fee),
                    "plays": plays[i],
                    "winMyPct": round(p_my * 100.0, 1),
                    "winOppPct": round(p_op * 100.0, 1),
                    "cheaterRiskPct": round(den_ema[i] * 100.0, 1),
                    "expectedRoiPct": round(roi * 100.0, 1),
                    "quarantineLeft": q_rem,
                    "isTarget": (i == hud_tier),
                    "affordable": (fee <= coins),
                })

        return {
            "connected": True,
            "errorMessage": "",
            "polledAt": datetime.now().strftime("%H:%M:%S"),
            "deviceTime": dev_time,
            "clockHms": clock_hms,
            "slot": slot,
            "deviceLabel": f"{brand} {model}",
            "gameName": game_name,
            "coins": coins,
            "coinsShort": fmt_coins(coins),
            "dayStart": day_start,
            "dayStartShort": fmt_coins(day_start),
            "peak": peak,
            "peakShort": fmt_coins(peak),
            "watchDelta": delta_coins,
            "watchDeltaShort": fmt_coins_signed(delta_coins),
            "ratePerHour": rate_hr,
            "ratePerHourShort": fmt_coins_signed(rate_hr) + "/jam",
            "riskCap": risk,
            "riskCapLabel": fmt_risk_cap(risk),
            "statusText": pause_text,
            "statusTone": pause_tone,
            "matchesToday": day_m,
            "matchesSession": sess_m,
            "totalWins": wins,
            "totalLosses": losses,
            "winRateAllPct": wr_all,
            "winStreak": win_stk,
            "lossStreak": loss_stk,
            "currentHour": cur_hr,
            "hourMatchesNow": h_matches[cur_hr],
            "hourCheatsNow": h_cheats[cur_hr],
            "hourMatches": h_matches,
            "hourCheats": h_cheats,
            "modeName": mode_id_name,
            "modeCode": mode_code,
            "modeDesc": mode_desc,
            "targetLabel": hud_lbl,
            "targetBet": hud_bet,
            "targetBetShort": fmt_coins(hud_bet) if hud_bet > 0 else "--",
            "pBreakPct": hud_pbrk,
            "altMyPct": alt_my,
            "altOppPct": alt_op,
            "fastAltMyPct": fast_alt_my,
            "fastAltOppPct": fast_alt_op,
            "heat": hud_heat,
            "heatLabel": heat_lbl,
            "heatTone": heat_tone,
            "pool": hud_pool,
            "poolLabel": pool_lbl,
            "poolTone": pool_tone,
            "wr20": hud_wr20,
            "errorCount": err_cnt,
            "lastError": last_err,
            "fortressAb": fortress_ab,
            "fortressId": fortress_id,
            "fortressOv": fortress_ov,
            "agingDays": aging_days,
            "agingEnabled": aging_on,
            "hasBrain": has_brain,
            "tables": tables,
            "events": list(reversed(self.events[-15:])),
            "history": list(self.history),
        }


def render_cli(state: dict[str, object]) -> str:
    if not state.get("connected"):
        return f"[TERPUTUS] Gagal membaca HP lewat ADB: {state.get('errorMessage', 'tidak diketahui')}"

    wr20 = int(state["wr20"])
    wr20_str = "Belum cukup data" if wr20 < 0 else f"{wr20}%"
    stk_w = int(state["winStreak"])
    stk_l = int(state["lossStreak"])
    stk_str = f"Menang {stk_w}x beruntun" if stk_w > 0 else (f"Kalah {stk_l}x beruntun" if stk_l > 0 else "Netral")
    err_cnt = int(state["errorCount"])
    err_str = "Normal (0)" if err_cnt == 0 else f"{err_cnt} ({str(state['lastError'])[:36]})"
    fast_my = state.get("fastAltMyPct")
    fast_op = state.get("fastAltOppPct")
    fast_part = f" | Pola cepat: {int(fast_my)}%/{int(fast_op)}%" if fast_my is not None and fast_op is not None else ""

    lines = [
        "=" * 82,
        f" MONITOR LIVE AIMKING  |  {state['deviceTime']}  |  Slot {state['slot']} ({state['deviceLabel']})",
        "=" * 82,
        f" Saldo Sekarang : {state['coins']:,} ({state['coinsShort']})   |  Selama Dipantau: {state['watchDeltaShort']} ({state['ratePerHourShort']})",
        f" Modal / Puncak : Awal hari {state['dayStartShort']} · Puncak sesi {state['peakShort']}   |  Status: {state['statusText']}",
        f" Batas Taruhan  : {state['riskCapLabel']}   |  Error Sistem: {err_str}",
        f" Fortress Shield: Anybrain={state['fortressAb']} · Overlay={state['fortressOv']} · P00 ID={state['fortressId']} · Aging={'Hari ' + str(state['agingDays']) if state['agingEnabled'] else 'OFF'}",
        f" Aktivitas Main : {state['matchesToday']} match hari ini ({state['matchesSession']} sesi) · Jam {int(state['currentHour']):02d}:00 = {state['hourMatchesNow']} match ({state['hourCheatsNow']} lawan curiga)",
        f" Rekor Menang   : {state['totalWins']} Menang / {state['totalLosses']} Kalah ({state['winRateAllPct']}%) · 20 Match Terakhir: {wr20_str} · {stk_str}",
        f" Strategi Otak  : {state['modeName']} ({state['modeCode']}) -> Meja {state['targetLabel']} (Taruhan {state['targetBetShort']})",
        f"                  {state['modeDesc']}",
        f" Peluang Break  : {state['pBreakPct']}% giliran kita  |  Selang-seling: {state['altMyPct']}%/{state['altOppPct']}%{fast_part}",
        f" Kesehatan Akun : Tingkat Panas {state['heat']}/100 ({state['heatLabel']})  |  Risiko Pool Cheater: {state['pool']}% ({state['poolLabel']})",
        "-" * 82,
        f" Kondisi Meja ({state['gameName']}):",
        f" {'Meja':<8} {'Taruhan':>8} {'Main':>5} {'Mng(Kita)':>10} {'Mng(Lwn)':>9} {'Cheater':>8} {'Est.Untung':>11} {'Status':>13}",
    ]
    tables = state.get("tables") or []
    if not tables:
        lines.append("   (Belum ada data meja untuk slot akun ini)")
    else:
        for row in tables:
            mark = ">" if row["isTarget"] else " "
            q = int(row["quarantineLeft"])
            st_lbl = f"Tahan -{q}m" if q > 0 else ("Target Aktif" if row["isTarget"] else "Aman")
            lines.append(
                f"{mark}{row['label']:<7} {row['betShort']:>8} {row['plays']:>5} "
                f"{row['winMyPct']:>9.1f}% {row['winOppPct']:>8.1f}% "
                f"{row['cheaterRiskPct']:>7.0f}% {row['expectedRoiPct']:>+10.1f}% {st_lbl:>13}"
            )

    events = state.get("events") or []
    if events:
        lines.append("-" * 82)
        lines.append(" Riwayat Match Live Terbaru:")
        for ev in events[:6]:
            lines.append(f"   [{ev['time']}] {ev['kind']:<6} {ev['title']} ({ev['detail']})")
    lines.append("=" * 82)
    return "\n".join(lines)


WEB_HTML = """<!doctype html>
<html lang="id">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Monitor Live AimKing · Dashboard PC</title>
<style>
  :root {
    --bg: #0b0e14;
    --surface: #131822;
    --surface-2: #181f2c;
    --border: #252e3f;
    --border-strong: #39455c;
    --text: #eef2f8;
    --muted: #8f9bb0;
    --gold: #e2ba5b;
    --gold-dim: rgba(226, 186, 91, 0.14);
    --green: #34d399;
    --green-dim: rgba(52, 211, 153, 0.14);
    --amber: #f59e0b;
    --amber-dim: rgba(245, 158, 11, 0.15);
    --red: #f87171;
    --red-dim: rgba(248, 113, 113, 0.15);
  }
  * { box-sizing: border-box; }
  body {
    margin: 0;
    background: var(--bg);
    color: var(--text);
    font-family: "Segoe UI", system-ui, -apple-system, sans-serif;
    font-size: 14px;
    line-height: 1.45;
  }
  .num { font-variant-numeric: tabular-nums; font-feature-settings: "tnum"; }
  .wrap { max-width: 1240px; margin: 0 auto; padding: 20px 22px 36px; }
  header {
    display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between;
    gap: 12px; padding-bottom: 16px; border-bottom: 1px solid var(--border);
  }
  .brand { display: flex; align-items: center; gap: 12px; }
  .mark {
    width: 34px; height: 34px; border-radius: 8px;
    background: var(--gold-dim); border: 1px solid var(--gold);
    display: grid; place-items: center; color: var(--gold); font-weight: 800; font-size: 15px;
  }
  .brand h1 { margin: 0; font-size: 17px; font-weight: 700; letter-spacing: 0.01em; }
  .brand p { margin: 2px 0 0; color: var(--muted); font-size: 12.5px; }
  .controls { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
  .pill {
    display: inline-flex; align-items: center; gap: 7px;
    padding: 5px 11px; border-radius: 6px; font-size: 12px; font-weight: 600;
    border: 1px solid var(--border); background: var(--surface); color: var(--text);
  }
  .pill.healthy { border-color: rgba(52,211,153,0.45); background: var(--green-dim); color: var(--green); }
  .pill.warn { border-color: rgba(245,158,11,0.45); background: var(--amber-dim); color: var(--amber); }
  .pill.danger { border-color: rgba(248,113,113,0.45); background: var(--red-dim); color: var(--red); }
  .dot { width: 7px; height: 7px; border-radius: 50%; background: currentColor; }
  button.btn {
    cursor: pointer; padding: 6px 12px; border-radius: 6px; font-size: 12.5px; font-weight: 600;
    background: var(--surface-2); color: var(--text); border: 1px solid var(--border-strong);
  }
  button.btn:hover { border-color: var(--gold); color: var(--gold); }
  select.btn {
    padding: 6px 8px; border-radius: 6px; font-size: 12.5px;
    background: var(--surface-2); color: var(--text); border: 1px solid var(--border-strong);
  }
  .banner {
    margin-top: 14px; padding: 10px 14px; border-radius: 8px; display: none;
    border: 1px solid rgba(245,158,11,0.45); background: var(--amber-dim); color: var(--amber);
    font-size: 13px;
  }
  .banner.show { display: block; }

  /* Top Hero Band: Balance + Next Strategy */
  .hero {
    margin-top: 18px; display: grid; grid-template-columns: 1.15fr 1fr; gap: 14px;
  }
  .card {
    background: var(--surface); border: 1px solid var(--border); border-radius: 10px; padding: 16px 18px;
  }
  .card.focus { border-color: rgba(226,186,91,0.55); }
  .kicker { font-size: 11.5px; text-transform: uppercase; letter-spacing: 0.06em; color: var(--muted); font-weight: 600; }
  .hero-val { font-size: 32px; font-weight: 800; margin: 6px 0 4px; letter-spacing: -0.02em; }
  .hero-sub { display: flex; flex-wrap: wrap; gap: 14px; color: var(--muted); font-size: 13px; margin-top: 6px; }
  .hero-sub strong { color: var(--text); font-weight: 600; }
  .delta-pos { color: var(--green) !important; }
  .delta-neg { color: var(--red) !important; }

  .strategy-head { display: flex; align-items: baseline; justify-content: space-between; gap: 10px; margin-top: 6px; }
  .strategy-mode { font-size: 22px; font-weight: 800; color: var(--gold); }
  .strategy-table { font-size: 17px; font-weight: 700; color: var(--text); }
  .strategy-desc { color: var(--muted); font-size: 13px; margin: 6px 0 10px; }
  .meter-row { display: flex; align-items: center; gap: 10px; font-size: 12.5px; color: var(--muted); }
  .bar-track { flex: 1; height: 7px; border-radius: 4px; background: var(--surface-2); overflow: hidden; }
  .bar-fill { height: 100%; background: var(--gold); border-radius: 4px; transition: width 0.25s ease; }

  /* Compact Secondary Metrics Strip */
  .metrics {
    margin-top: 14px; display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px;
  }
  .m-item {
    background: var(--surface); border: 1px solid var(--border); border-radius: 8px; padding: 12px 14px;
  }
  .m-val { font-size: 20px; font-weight: 700; margin: 4px 0 2px; }
  .m-note { font-size: 12px; color: var(--muted); }
  .healthy-txt { color: var(--green); }
  .warn-txt { color: var(--amber); }
  .danger-txt { color: var(--red); }

  /* Main Asymmetric Workspace */
  .main-grid {
    margin-top: 16px; display: grid; grid-template-columns: 1.55fr 1fr; gap: 14px; align-items: start;
  }
  .section-hdr {
    display: flex; align-items: center; justify-content: space-between; margin-bottom: 12px;
  }
  .section-hdr h2 { margin: 0; font-size: 14.5px; font-weight: 700; }
  .section-hdr span { font-size: 12px; color: var(--muted); }

  table { width: 100%; border-collapse: collapse; font-size: 13px; }
  th {
    text-align: right; padding: 8px 8px; color: var(--muted); font-weight: 600; font-size: 11.5px;
    border-bottom: 1px solid var(--border); white-space: nowrap;
  }
  th:first-child, td:first-child { text-align: left; }
  td {
    text-align: right; padding: 9px 8px; border-bottom: 1px solid rgba(37,46,63,0.55); white-space: nowrap;
  }
  tr.target-row { background: var(--gold-dim); }
  tr.target-row td:first-child { color: var(--gold); font-weight: 700; }
  .tag {
    display: inline-block; padding: 2px 7px; border-radius: 4px; font-size: 11px; font-weight: 700;
  }
  .tag.ok { background: var(--green-dim); color: var(--green); }
  .tag.target { background: var(--gold-dim); color: var(--gold); border: 1px solid rgba(226,186,91,0.45); }
  .tag.quar { background: var(--red-dim); color: var(--red); }

  .chart-box { width: 100%; height: 155px; margin-top: 6px; }
  .hours-chart {
    display: grid; grid-template-columns: repeat(24, 1fr); gap: 3px;
    align-items: end; height: 96px; padding-top: 8px;
  }
  .hr-col { display: flex; flex-direction: column; align-items: center; gap: 3px; height: 100%; justify-content: flex-end; }
  .hr-bar-wrap { width: 100%; flex: 1; display: flex; flex-direction: column; justify-content: flex-end; align-items: center; }
  .hr-bar { width: 100%; min-height: 2px; background: #2c3850; border-radius: 2px 2px 0 0; position: relative; overflow: hidden; }
  .hr-bar.now { background: var(--gold); }
  .hr-cheat { position: absolute; left: 0; right: 0; bottom: 0; background: var(--red); opacity: 0.85; }
  .hr-lbl { font-size: 9.5px; color: var(--muted); }

  .feed { display: flex; flex-direction: column; gap: 8px; max-height: 310px; overflow-y: auto; }
  .ev {
    display: flex; align-items: center; justify-content: space-between; gap: 10px;
    padding: 9px 11px; border-radius: 7px; background: var(--surface-2); border: 1px solid var(--border);
  }
  .ev-left { display: flex; align-items: center; gap: 9px; min-width: 0; }
  .ev-title { font-weight: 600; font-size: 13px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .ev-time { font-size: 11.5px; color: var(--muted); }
  .ev-delta { font-weight: 700; font-size: 13px; }
  .empty { color: var(--muted); font-size: 13px; padding: 14px 4px; text-align: center; }

  @media (max-width: 960px) {
    .hero, .main-grid { grid-template-columns: 1fr; }
    .metrics { grid-template-columns: repeat(2, 1fr); }
  }
  @media (max-width: 560px) {
    .metrics { grid-template-columns: 1fr; }
    .wrap { padding: 14px; }
  }
</style>
</head>
<body>
<div class="wrap">
  <header>
    <div class="brand">
      <div class="mark">AK</div>
      <div>
        <h1>Monitor Live AimKing</h1>
        <p id="subInfo">Menghubungkan ke HP lewat ADB...</p>
      </div>
    </div>
    <div class="controls">
      <span id="connPill" class="pill warn"><span class="dot"></span>Menghubungkan</span>
      <span id="statusPill" class="pill"><span class="dot"></span>--</span>
      <select id="intervalSel" class="btn" title="Interval refresh">
        <option value="2000">Tiap 2 dtk</option>
        <option value="5000" selected>Tiap 5 dtk</option>
        <option value="10000">Tiap 10 dtk</option>
      </select>
      <button id="toggleBtn" class="btn">Jeda</button>
      <button id="refreshBtn" class="btn">Refresh</button>
    </div>
  </header>

  <div id="errBanner" class="banner"></div>

  <section class="hero">
    <div class="card focus">
      <div class="kicker">Saldo Koin Saat Ini</div>
      <div id="coinsVal" class="hero-val num">--</div>
      <div class="hero-sub">
        <span>Selama dipantau: <strong id="watchDelta" class="num">--</strong> (<span id="rateHr" class="num">--</span>)</span>
        <span>Awal hari: <strong id="dayStart" class="num">--</strong></span>
        <span>Puncak sesi: <strong id="peakCoins" class="num">--</strong></span>
      </div>
    </div>
    <div class="card">
      <div class="kicker">Strategi Otak Berikutnya</div>
      <div class="strategy-head">
        <span id="modeName" class="strategy-mode">--</span>
        <span id="targetTable" class="strategy-table num">--</span>
      </div>
      <div id="modeDesc" class="strategy-desc">Menunggu data dari HP...</div>
      <div class="meter-row">
        <span>Peluang Break Kita</span>
        <div class="bar-track"><div id="pBreakBar" class="bar-fill" style="width:50%"></div></div>
        <strong id="pBreakTxt" class="num" style="color:var(--text)">--%</strong>
      </div>
    </div>
  </section>

  <section class="metrics">
    <div class="m-item">
      <div class="kicker">Rekor &amp; Win Rate</div>
      <div id="wrVal" class="m-val num">--</div>
      <div id="wrNote" class="m-note">--</div>
    </div>
    <div class="m-item">
      <div class="kicker">Tingkat Panas (Heat)</div>
      <div id="heatVal" class="m-val num">--</div>
      <div id="heatNote" class="m-note">--</div>
    </div>
    <div class="m-item">
      <div class="kicker">Risiko Pool Cheater</div>
      <div id="poolVal" class="m-val num">--</div>
      <div id="poolNote" class="m-note">--</div>
    </div>
    <div class="m-item">
      <div class="kicker">Batas Taruhan &amp; Sistem</div>
      <div id="riskVal" class="m-val num" style="font-size:16px">--</div>
      <div id="sysNote" class="m-note">--</div>
    </div>
  </section>

  <section class="main-grid">
    <div style="display:flex; flex-direction:column; gap:14px;">
      <div class="card" style="overflow-x:auto;">
        <div class="section-hdr">
          <h2 id="tblTitle">Kondisi Setiap Meja</h2>
          <span id="altSummary" class="num">--</span>
        </div>
        <table>
          <thead>
            <tr>
              <th>Meja</th>
              <th>Taruhan</th>
              <th>Main</th>
              <th>Mng (Break Kita)</th>
              <th>Mng (Break Lawan)</th>
              <th>Risiko Cheater</th>
              <th>Estimasi Untung</th>
              <th>Status</th>
            </tr>
          </thead>
          <tbody id="tblBody">
            <tr><td colspan="8" class="empty">Memuat data meja...</td></tr>
          </tbody>
        </table>
      </div>

      <div class="card">
        <div class="section-hdr">
          <h2>Aktivitas Match Per Jam (Hari Ini)</h2>
          <span id="hrNowNote">--</span>
        </div>
        <div id="hoursChart" class="hours-chart"></div>
      </div>
    </div>

    <div style="display:flex; flex-direction:column; gap:14px;">
      <div class="card">
        <div class="section-hdr">
          <h2>Grafik Saldo Live</h2>
          <span id="histMeta" class="num">--</span>
        </div>
        <div id="sparkWrap" class="chart-box"></div>
      </div>

      <div class="card">
        <div class="section-hdr">
          <h2>Riwayat Match Terbaru</h2>
          <span>Otomatis tercatat saat match selesai</span>
        </div>
        <div id="feedBox" class="feed">
          <div class="empty">Belum ada match baru sejak monitor dinyalakan. Main saja seperti biasa, hasil match akan langsung muncul di sini.</div>
        </div>
      </div>
    </div>
  </section>
</div>

<script>
const $ = id => document.getElementById(id);
let paused = false;
let timer = null;

function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
}

function renderSparkline(hist) {
  const wrap = $("sparkWrap");
  if (!hist || hist.length < 2) {
    wrap.innerHTML = '<div class="empty" style="padding-top:52px">Grafik mulai tergambar otomatis setelah saldo berubah minimal 1 kali.</div>';
    $("histMeta").textContent = hist && hist.length === 1 ? ("1 titik (" + hist[0].time + ")") : "Menunggu data";
    return;
  }
  const w = 420, h = 148, padX = 8, padY = 14;
  const vals = hist.map(p => p.coins);
  const lo = Math.min(...vals), hi = Math.max(...vals);
  const span = Math.max(1, hi - lo);
  const pts = hist.map((p, idx) => {
    const x = padX + (idx / (hist.length - 1)) * (w - padX * 2);
    const y = h - padY - ((p.coins - lo) / span) * (h - padY * 2);
    return [x, y];
  });
  const line = pts.map((p, i) => (i === 0 ? "M" : "L") + p[0].toFixed(1) + "," + p[1].toFixed(1)).join(" ");
  const area = line + ` L${pts[pts.length-1][0].toFixed(1)},${h-padY} L${pts[0][0].toFixed(1)},${h-padY} Z`;
  const up = vals[vals.length - 1] >= vals[0];
  const stroke = up ? "#34d399" : "#f87171";
  const fill = up ? "rgba(52,211,153,0.14)" : "rgba(248,113,113,0.14)";
  const last = pts[pts.length - 1];
  wrap.innerHTML = `
    <svg viewBox="0 0 ${w} ${h}" width="100%" height="100%" preserveAspectRatio="none">
      <line x1="${padX}" y1="${padY}" x2="${w-padX}" y2="${padY}" stroke="#252e3f" stroke-dasharray="3,3"/>
      <line x1="${padX}" y1="${h-padY}" x2="${w-padX}" y2="${h-padY}" stroke="#252e3f"/>
      <path d="${area}" fill="${fill}"/>
      <path d="${line}" fill="none" stroke="${stroke}" stroke-width="2.2" stroke-linejoin="round"/>
      <circle cx="${last[0].toFixed(1)}" cy="${last[1].toFixed(1)}" r="4" fill="${stroke}"/>
    </svg>`;
  $("histMeta").textContent = `${hist.length} titik · Min ${lo.toLocaleString("id-ID")} · Max ${hi.toLocaleString("id-ID")}`;
}

function renderHours(hm, hc, curHr) {
  const maxM = Math.max(1, ...hm);
  let html = "";
  for (let h = 0; h < 24; h++) {
    const m = hm[h] || 0;
    const c = hc[h] || 0;
    const pct = m > 0 ? Math.max(8, Math.round((m / maxM) * 100)) : 2;
    const cPct = m > 0 ? Math.min(100, Math.round((c / m) * 100)) : 0;
    const cls = h === curHr ? "hr-bar now" : "hr-bar";
    const title = `Jam ${String(h).padStart(2,"0")}:00 — ${m} match (${c} lawan curiga)`;
    html += `<div class="hr-col" title="${title}">
      <div class="hr-bar-wrap">
        <div class="${cls}" style="height:${pct}%">${c > 0 ? `<div class="hr-cheat" style="height:${cPct}%"></div>` : ""}</div>
      </div>
      <div class="hr-lbl num">${h % 3 === 0 ? String(h).padStart(2,"0") : ""}</div>
    </div>`;
  }
  $("hoursChart").innerHTML = html;
}

function applyState(d) {
  const conn = $("connPill");
  if (d.connected) {
    conn.className = "pill healthy";
    conn.innerHTML = '<span class="dot"></span>HP Tersambung';
    $("errBanner").className = "banner";
  } else {
    conn.className = "pill danger";
    conn.innerHTML = '<span class="dot"></span>HP Terputus';
    $("errBanner").className = "banner show";
    $("errBanner").textContent = "Koneksi ADB terputus (" + (d.errorMessage || "HP tidak terdeteksi") + "). Mencoba menyambung ulang otomatis...";
    if (d.coins === undefined) return;
  }

  $("subInfo").textContent = `Slot ${d.slot} · ${d.deviceLabel} · ${d.gameName} · Waktu HP ${d.deviceTime} (refresh ${d.polledAt})`;
  const sp = $("statusPill");
  sp.className = "pill " + (d.statusTone || "healthy");
  sp.innerHTML = `<span class="dot"></span>${esc(d.statusText)}`;

  $("coinsVal").textContent = `${Number(d.coins).toLocaleString("id-ID")} (${d.coinsShort})`;
  const wd = $("watchDelta");
  wd.textContent = d.watchDeltaShort;
  wd.className = "num " + (d.watchDelta > 0 ? "delta-pos" : (d.watchDelta < 0 ? "delta-neg" : ""));
  $("rateHr").textContent = d.ratePerHourShort;
  $("dayStart").textContent = d.dayStartShort;
  $("peakCoins").textContent = d.peakShort;

  $("modeName").textContent = `${d.modeName} (${d.modeCode})`;
  $("targetTable").textContent = `Meja ${d.targetLabel} · Taruhan ${d.targetBetShort}`;
  $("modeDesc").textContent = d.modeDesc;
  $("pBreakBar").style.width = `${Math.max(0, Math.min(100, d.pBreakPct))}%`;
  $("pBreakTxt").textContent = `${d.pBreakPct}%`;

  const wr20Txt = d.wr20 < 0 ? "Belum cukup data" : `${d.wr20}%`;
  const stkTxt = d.winStreak > 0 ? `Menang ${d.winStreak}x beruntun` : (d.lossStreak > 0 ? `Kalah ${d.lossStreak}x beruntun` : "Streak netral");
  $("wrVal").textContent = `${d.winRateAllPct}% (${d.totalWins}M / ${d.totalLosses}K)`;
  $("wrNote").textContent = `20 match terakhir: ${wr20Txt} · ${stkTxt}`;

  const hv = $("heatVal");
  hv.textContent = `${d.heat} / 100 (${d.heatLabel})`;
  hv.className = "m-val num " + (d.heatTone === "danger" ? "danger-txt" : (d.heatTone === "warn" ? "warn-txt" : "healthy-txt"));
  $("heatNote").textContent = `${d.matchesToday} match hari ini · ${d.matchesSession} match sesi`;

  const pv = $("poolVal");
  pv.textContent = `${d.pool}% (${d.poolLabel})`;
  pv.className = "m-val num " + (d.poolTone === "danger" ? "danger-txt" : (d.poolTone === "warn" ? "warn-txt" : "healthy-txt"));
  $("poolNote").textContent = `Jam ${String(d.currentHour).padStart(2,"0")}:00 → ${d.hourMatchesNow} match (${d.hourCheatsNow} lawan curiga)`;

  $("riskVal").textContent = d.riskCapLabel;
  const fortTxt = `AB:${d.fortressAb || "WAIT"} · OV:${d.fortressOv || "WAIT"} · ID:${d.fortressId || "WAIT"} · ${d.agingEnabled ? ("Hari " + (d.agingDays || 1)) : "Aging OFF"}`;
  const errTxt = d.errorCount > 0 ? `${fortTxt} · Error: ${d.errorCount} (${d.lastError})` : `${fortTxt} · 0 error`;
  $("sysNote").textContent = errTxt;
  $("sysNote").className = "m-note " + (d.errorCount > 0 ? "danger-txt" : "");

  $("tblTitle").textContent = `Kondisi Setiap Meja (${d.gameName})`;
  let altTxt = `Selang-seling break: ${d.altMyPct}% / ${d.altOppPct}%`;
  if (d.fastAltMyPct !== null && d.fastAltOppPct !== null) {
    altTxt += ` · Cepat: ${d.fastAltMyPct}% / ${d.fastAltOppPct}%`;
  }
  $("altSummary").textContent = altTxt;

  const tb = $("tblBody");
  if (!d.tables || d.tables.length === 0) {
    tb.innerHTML = '<tr><td colspan="8" class="empty">Belum ada data meja untuk slot akun ini.</td></tr>';
  } else {
    tb.innerHTML = d.tables.map(r => {
      const cls = r.isTarget ? ' class="target-row"' : "";
      const roiCls = r.expectedRoiPct >= 0 ? "healthy-txt" : "danger-txt";
      const chCls = r.cheaterRiskPct >= 30 ? "danger-txt" : (r.cheaterRiskPct >= 15 ? "warn-txt" : "");
      let badge = '<span class="tag ok">Aman</span>';
      if (r.quarantineLeft > 0) badge = `<span class="tag quar">Istirahat -${r.quarantineLeft}m</span>`;
      else if (r.isTarget) badge = '<span class="tag target">Target Aktif</span>';
      return `<tr${cls}>
        <td class="num">${esc(r.label)}</td>
        <td class="num">${esc(r.betShort)}</td>
        <td class="num">${r.plays}</td>
        <td class="num">${r.winMyPct.toFixed(1)}%</td>
        <td class="num">${r.winOppPct.toFixed(1)}%</td>
        <td class="num ${chCls}">${r.cheaterRiskPct.toFixed(0)}%</td>
        <td class="num ${roiCls}">${r.expectedRoiPct >= 0 ? "+" : ""}${r.expectedRoiPct.toFixed(1)}%</td>
        <td>${badge}</td>
      </tr>`;
    }).join("");
  }

  $("hrNowNote").textContent = `Merah = lawan curiga/denial · Emas = jam sekarang (${String(d.currentHour).padStart(2,"0")}:00)`;
  renderHours(d.hourMatches || [], d.hourCheats || [], d.currentHour);
  renderSparkline(d.history || []);

  const fb = $("feedBox");
  if (!d.events || d.events.length === 0) {
    fb.innerHTML = '<div class="empty">Belum ada match baru sejak monitor dinyalakan. Hasil match akan langsung muncul otomatis di sini.</div>';
  } else {
    fb.innerHTML = d.events.map(ev => {
      let tagCls = "ok", tagTxt = ev.kind;
      if (ev.kind === "WIN") { tagCls = "ok"; tagTxt = "MENANG"; }
      else if (ev.kind === "DENIAL") { tagCls = "quar"; tagTxt = "DENIAL"; }
      else if (ev.kind === "LOSS") { tagCls = "quar"; tagTxt = "KALAH"; }
      else { tagCls = "target"; tagTxt = "INFO"; }
      const dCls = ev.delta > 0 ? "delta-pos" : (ev.delta < 0 ? "delta-neg" : "");
      return `<div class="ev">
        <div class="ev-left">
          <span class="tag ${tagCls}">${tagTxt}</span>
          <div style="min-width:0">
            <div class="ev-title">${esc(ev.title)}</div>
            <div class="ev-time num">${esc(ev.time)}</div>
          </div>
        </div>
        <div class="ev-delta num ${dCls}">${esc(ev.detail)}</div>
      </div>`;
    }).join("");
  }
}

async function pollNow() {
  try {
    const res = await fetch("/api/state", { cache: "no-store" });
    const data = await res.json();
    applyState(data);
  } catch (e) {
    applyState({ connected: false, errorMessage: "Server lokal berhenti atau tidak merespons." });
  }
}

function schedule() {
  if (timer) clearInterval(timer);
  if (!paused) {
    timer = setInterval(pollNow, Number($("intervalSel").value));
  }
}

$("toggleBtn").addEventListener("click", () => {
  paused = !paused;
  $("toggleBtn").textContent = paused ? "Lanjut" : "Jeda";
  schedule();
});
$("refreshBtn").addEventListener("click", pollNow);
$("intervalSel").addEventListener("change", schedule);

pollNow();
schedule();
</script>
</body>
</html>
"""


def run_web_server(tracker: MonitorTracker, host: str, port: int, open_browser: bool) -> int:
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *args) -> None:
            return

        def do_GET(self) -> None:
            path = self.path.split("?", 1)[0]
            if path == "/" or path == "/index.html":
                body = WEB_HTML.encode("utf-8")
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            elif path == "/api/state":
                state = tracker.poll()
                body = json.dumps(state, ensure_ascii=False).encode("utf-8")
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            else:
                self.send_error(HTTPStatus.NOT_FOUND)

    server = ThreadingHTTPServer((host, port), Handler)
    url = f"http://{host}:{port}"
    print(f"[OK] Web UI Monitor Live berjalan di {url}  (tekan Ctrl+C untuk berhenti)", flush=True)
    if open_browser:
        threading.Timer(0.4, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[Web UI Monitor berhenti]")
    finally:
        server.server_close()
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Monitor Live ADB (Terminal & Web UI) untuk AimKing")
    ap.add_argument("--once", action="store_true", help="Tampilkan 1 snapshot di terminal lalu keluar")
    ap.add_argument("--interval", type=float, default=5.0, help="Interval refresh terminal dalam detik (default 5)")
    ap.add_argument("--web", action="store_true", help="Jalankan Web UI live di browser (http://127.0.0.1:8787)")
    ap.add_argument("--port", type=int, default=8787, help="Port Web UI (default 8787)")
    ap.add_argument("--no-browser", action="store_true", help="Jangan buka browser otomatis saat mode --web")
    ap.add_argument("--serial", default=None, help="Serial perangkat ADB (opsional)")
    args = ap.parse_args()

    tracker = MonitorTracker(serial=args.serial)

    if args.web:
        return run_web_server(tracker, "127.0.0.1", args.port, not args.no_browser)

    try:
        while True:
            state = tracker.poll()
            if not args.once:
                os.system("cls" if os.name == "nt" else "clear")
            print(render_cli(state), flush=True)
            if args.once:
                return 0 if state.get("connected") else 1
            time.sleep(max(1.0, args.interval))
    except KeyboardInterrupt:
        print("\n[Monitor live berhenti]")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
