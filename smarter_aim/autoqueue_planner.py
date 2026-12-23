"""Adaptive AutoQueue table & delay scheduler for `nativeAutoQueueTick`.

Based on verified `nativeAutoQueueTick` parameters (`libcrashlytics.so` `0x165d0c` /
`HANDOFF.md`):
- Input config fields: `tables8BallMask`, `tables9BallMask`, `coinTargetMillions`,
  `maximumTable8Ball`, `tableSelection`.
- Output: 19 doubles (`out[3]` = native `Handler.postDelayed` tick interval in ms [20ms AutoPlay /
  50ms lobby scroll], `out[6]` = live coin balance, `out[12]` = tracked coins, `out[13]` = coin
  target, `out[14]` = internal signed int — never mutate `out[3]` or `out[14]`).
  Note: this Python module is an offline research/simulation scheduler; the active Android engine
  lives in `v5work/dumper/com/akfree/SmartAutoQueueBrain.java` + `AqTuner.java`.

Anti-cheater & humanization design:
- Human-like right-skewed log-normal inter-match delays kept strictly within `35–120 s`.
- Per-tier online learning (`TierStats` with EMA win-rate & suspected-cheater rate):
  automatically penalizes and temporarily quarantines tiers where opponents exhibit
  bot/cheat signatures (denial run-outs, sub-second shot cadence, explicit flags).
- Desynchronization cooldown after a suspected cheater match so the next queue tick
  avoids re-entering the same active bot wave.
- Win-streak MMR step-down + loss-streak bankroll protection + anti-repetition weighting.
- JSON persistence (`save_state` / `load_state`) for cross-session adaptation.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
import json
import math
from pathlib import Path
import random
from typing import Dict, List, Optional, Tuple


@dataclass
class AutoQueueProfile:
    tables_8ball_mask: int = 63  # bits 0..5 (low/mid tiers 0..5)
    max_table_8ball: int = 3
    coin_target_millions: float = 1.0
    base_delay_median_sec: float = 52.0
    delay_sigma: float = 0.24
    min_delay_sec: float = 35.0
    max_delay_sec: float = 120.0
    cheater_quarantine_threshold: float = 0.35
    cheater_quarantine_matches: int = 6
    ema_alpha: float = 0.25


@dataclass
class MatchOutcome:
    tier: int
    won: bool
    suspected_cheater: bool = False
    opponent_avg_shot_sec: Optional[float] = None
    opponent_runout_turns: Optional[int] = None

    def is_cheater_signal(self) -> bool:
        if self.suspected_cheater:
            return True
        # Fast inhuman cadence (< 1.4 s/shot) combined with a 1-turn denial runout
        if self.opponent_avg_shot_sec is not None and self.opponent_avg_shot_sec < 1.4:
            if not self.won or (self.opponent_runout_turns is not None and self.opponent_runout_turns <= 1):
                return True
        return False


@dataclass
class TierStats:
    matches: int = 0
    wins: int = 0
    cheaters: int = 0
    ema_win_rate: float = 0.55
    ema_cheater_rate: float = 0.05
    quarantine_until_match: int = 0


@dataclass
class MatchDecision:
    match_index: int
    selected_tier: int
    delay_sec: float
    tables_mask: int
    reason: str
    cheater_risk: float = 0.0


class DiverseAutoQueueScheduler:
    """Adaptive AutoQueue scheduler with per-tier cheater avoidance and human delay cadence."""

    def __init__(self, profile: AutoQueueProfile, seed: int | None = None):
        if (
            profile.min_delay_sec < 35.0
            or profile.max_delay_sec > 120.0
            or profile.min_delay_sec >= profile.max_delay_sec
        ):
            raise ValueError(
                f"delay bounds must satisfy 35.0 <= min < max <= 120.0, got [{profile.min_delay_sec}, {profile.max_delay_sec}]"
            )
        self.profile = profile
        self.rng = random.Random(seed)
        self.matches_played = 0
        self.win_streak = 0
        self.loss_streak = 0
        self.last_was_cheater = False
        self.recent_tiers: List[int] = []
        self.tier_stats: Dict[int, TierStats] = {}

    def _stats_for(self, tier: int) -> TierStats:
        st = self.tier_stats.get(tier)
        if st is None:
            st = TierStats()
            self.tier_stats[tier] = st
        return st

    def record_outcome(self, outcome: MatchOutcome) -> None:
        st = self._stats_for(outcome.tier)
        a = self.profile.ema_alpha
        cheater = outcome.is_cheater_signal()
        st.matches += 1
        if outcome.won:
            st.wins += 1
            self.win_streak += 1
            self.loss_streak = 0
        else:
            self.loss_streak += 1
            self.win_streak = 0
        if cheater:
            st.cheaters += 1
        self.last_was_cheater = cheater

        st.ema_win_rate = (1.0 - a) * st.ema_win_rate + a * (1.0 if outcome.won else 0.0)
        st.ema_cheater_rate = (1.0 - a) * st.ema_cheater_rate + a * (1.0 if cheater else 0.0)

        if st.ema_cheater_rate >= self.profile.cheater_quarantine_threshold:
            st.quarantine_until_match = max(
                st.quarantine_until_match,
                self.matches_played + self.profile.cheater_quarantine_matches,
            )

    def _allowed_tiers(self) -> List[int]:
        tiers = []
        for bit in range(self.profile.max_table_8ball + 1):
            if self.profile.tables_8ball_mask & (1 << bit):
                tiers.append(bit)
        return tiers or [0]

    def _sample_human_delay(self) -> Tuple[float, str]:
        fatigue = 1.0 + min(0.22, 0.01 * self.matches_played)
        raw = self.rng.lognormvariate(
            math.log(self.profile.base_delay_median_sec * fatigue),
            self.profile.delay_sigma,
        )

        reason = "normal_lognormal"
        if self.last_was_cheater:
            # Desync from active bot queue wave without exceeding 120s
            raw += self.rng.uniform(22.0, 42.0)
            reason = "cheater_wave_desync"
        elif self.loss_streak >= 3:
            raw += self.rng.uniform(12.0, 28.0)
            reason = "loss_streak_cooldown"
        elif self.win_streak >= 4 and self.rng.random() < 0.45:
            raw += self.rng.uniform(8.0, 20.0)
            reason = "win_streak_breather"
        elif self.matches_played > 0 and self.rng.random() < 0.08:
            raw += self.rng.uniform(12.0, 30.0)
            reason = "occasional_break"

        delay = max(self.profile.min_delay_sec, min(self.profile.max_delay_sec, raw))
        return round(delay, 2), reason

    def _select_tier(self, coin_balance_millions: float) -> Tuple[int, float]:
        all_tiers = self._allowed_tiers()
        tiers = list(all_tiers)

        # Bankroll guard: drop max tier if balance < 25% of target
        if coin_balance_millions < 0.25 * self.profile.coin_target_millions and len(tiers) > 1:
            tiers = tiers[:-1]

        # Exclude quarantined cheater-heavy tiers if at least one cleaner tier remains
        clean_tiers = [
            t for t in tiers
            if self._stats_for(t).quarantine_until_match <= self.matches_played
        ]
        if clean_tiers:
            tiers = clean_tiers

        weights = []
        top_tier = max(tiers)
        for t in tiers:
            st = self._stats_for(t)
            # Base safety weight strongly favors low cheater rate and healthy win rate
            safety = max(0.05, 1.0 - 2.2 * st.ema_cheater_rate)
            win_factor = 0.6 + 0.8 * st.ema_win_rate
            w = safety * win_factor

            # Anti-repetition penalty
            if self.recent_tiers and self.recent_tiers[-1] == t:
                w *= 0.45
            if len(self.recent_tiers) >= 2 and self.recent_tiers[-2:] == [t, t]:
                w *= 0.15

            # Step-down bias on loss streaks OR hot win streaks (avoids high-MMR bot pools)
            if len(tiers) > 1 and t == top_tier:
                if self.loss_streak >= 2:
                    w *= 0.35
                elif self.win_streak >= 3:
                    w *= 0.40

            weights.append(max(0.01, w))

        chosen = self.rng.choices(tiers, weights=weights, k=1)[0]
        self.recent_tiers.append(chosen)
        if len(self.recent_tiers) > 6:
            self.recent_tiers.pop(0)
        return chosen, round(self._stats_for(chosen).ema_cheater_rate, 3)

    def next_decision(
        self,
        coin_balance_millions: float,
        last_won: bool | None = None,
        last_outcome: MatchOutcome | None = None,
    ) -> MatchDecision:
        if last_outcome is not None:
            self.record_outcome(last_outcome)
        elif last_won is not None:
            last_tier = self.recent_tiers[-1] if self.recent_tiers else self._allowed_tiers()[0]
            self.record_outcome(MatchOutcome(tier=last_tier, won=last_won))

        tier, risk = self._select_tier(coin_balance_millions)
        delay, reason = self._sample_human_delay()
        decision = MatchDecision(
            match_index=self.matches_played,
            selected_tier=tier,
            delay_sec=delay,
            tables_mask=(1 << tier),
            reason=reason,
            cheater_risk=risk,
        )
        self.matches_played += 1
        return decision

    def build_native_config(self, base_cfg: dict, decision: MatchDecision) -> dict:
        """Produce a patched `nativeAutoQueueTick` JSON config reflecting `decision`."""
        cfg = dict(base_cfg)
        cfg["tables8BallMask"] = decision.tables_mask
        cfg["tables9BallMask"] = int(cfg.get("tables9BallMask", 511)) & 0x1FF
        cfg["maximumTable8Ball"] = 0
        cfg["lowerSteps8BallMin"] = 0
        cfg["lowerSteps8BallMax"] = 0
        cfg["coinTargetMillions"] = self.profile.coin_target_millions
        cfg["tableSelection"] = 1
        return cfg

    def save_state(self, path: Path) -> None:
        payload = {
            "matches_played": self.matches_played,
            "win_streak": self.win_streak,
            "loss_streak": self.loss_streak,
            "last_was_cheater": self.last_was_cheater,
            "recent_tiers": self.recent_tiers,
            "tier_stats": {str(k): asdict(v) for k, v in self.tier_stats.items()},
        }
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    def load_state(self, path: Path) -> bool:
        if not path.is_file():
            return False
        data = json.loads(path.read_text(encoding="utf-8"))
        self.matches_played = int(data.get("matches_played", 0))
        self.win_streak = int(data.get("win_streak", 0))
        self.loss_streak = int(data.get("loss_streak", 0))
        self.last_was_cheater = bool(data.get("last_was_cheater", False))
        self.recent_tiers = [int(x) for x in data.get("recent_tiers", [])]
        self.tier_stats = {
            int(k): TierStats(**v) for k, v in data.get("tier_stats", {}).items()
        }
        return True
