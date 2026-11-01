"""Paper ledger: record a decision today, grade it later against real closes.

Pure computation (numpy/pandas only, no file I/O, no clock): entries are
frozen DTOs, settlement is recomputed from price data every time, and
``today`` is injected so results are reproducible.

See docs/superpowers/specs/2026-11-01-paper-ledger-design.md.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd

from markov_regime.domain.forecast import DOWN, FLAT, UP
from markov_regime.domain.types import ForecastResult

ACTIONS = ("buy", "sell", "hold")
SETTLED, PENDING, NO_DATA = "settled", "pending", "no_data"
#: Extra business days beyond the horizon before a missing exit bar counts as lost data.
STALE_GRACE_DAYS = 30
ROW_MINE, ROW_FOLLOW, ROW_HOLD = "내 판단", "예보 따라하기", "그냥 보유"
_BUCKET_ACTION = {UP: "buy", DOWN: "sell", FLAT: "hold"}
_ACTION_BUCKET = {action: bucket for bucket, action in _BUCKET_ACTION.items()}
_SUMMARY_COLUMNS = ["정산 건수", "적중률", "평균 손익", "누적 손익", "수수료 합계"]


def _is_nan(value: float | None) -> bool:
    return value is None or (isinstance(value, float) and math.isnan(value))


def _num_out(value: float) -> float | None:
    return None if _is_nan(value) else float(value)


def _num_in(value: float | None) -> float:
    return math.nan if value is None else float(value)


def _floats(values: Sequence[float]) -> tuple[float, float, float]:
    """Plain-float triple (numpy scalars are not JSON serializable)."""
    down, flat, up = (float(v) for v in values)
    return down, flat, up


def follow_action(probs: Sequence[float]) -> str:
    """The decision that follows the forecast: highest-probability bucket."""
    if any(_is_nan(p) for p in probs):
        return "hold"
    return _BUCKET_ACTION[int(np.argmax(probs))]


@dataclass(frozen=True)
class HorizonSnapshot:
    """The forecast for one horizon at the moment of recording."""

    horizon: int
    band: float
    probs: tuple[float, float, float]  # (down, flat, up)
    base: tuple[float, float, float]
    skill: float
    regime_skill: float
    follow_action: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "horizon": self.horizon,
            "band": self.band,
            "probs": [_num_out(p) for p in self.probs],
            "base": [_num_out(p) for p in self.base],
            "skill": _num_out(self.skill),
            "regime_skill": _num_out(self.regime_skill),
            "follow_action": self.follow_action,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> HorizonSnapshot:
        return cls(
            horizon=int(data["horizon"]),
            band=float(data["band"]),
            probs=_floats([_num_in(p) for p in data["probs"]]),
            base=_floats([_num_in(p) for p in data["base"]]),
            skill=_num_in(data.get("skill")),
            regime_skill=_num_in(data.get("regime_skill")),
            follow_action=str(data["follow_action"]),
        )


@dataclass(frozen=True)
class LedgerEntry:
    """One recorded decision plus the forecast context it was made in."""

    id: str
    ticker: str
    as_of: str  # YYYY-MM-DD of the last daily bar
    entry_close: float
    action: str
    note: str
    recorded_at: str
    regime: int
    days_in_state: int
    fee_bps: int
    flat_band_1d: float
    horizons: tuple[HorizonSnapshot, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "ticker": self.ticker,
            "as_of": self.as_of,
            "entry_close": self.entry_close,
            "action": self.action,
            "note": self.note,
            "recorded_at": self.recorded_at,
            "regime": self.regime,
            "days_in_state": self.days_in_state,
            "fee_bps": self.fee_bps,
            "flat_band_1d": self.flat_band_1d,
            "horizons": [h.to_dict() for h in self.horizons],
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> LedgerEntry:
        action = str(data["action"])
        if action not in ACTIONS:
            raise ValueError(f"unknown action: {action!r}")
        return cls(
            id=str(data["id"]),
            ticker=str(data["ticker"]),
            as_of=str(data["as_of"]),
            entry_close=float(data["entry_close"]),
            action=action,
            note=str(data.get("note", "")),
            recorded_at=str(data["recorded_at"]),
            regime=int(data["regime"]),
            days_in_state=int(data["days_in_state"]),
            fee_bps=int(data["fee_bps"]),
            flat_band_1d=float(data["flat_band_1d"]),
            horizons=tuple(HorizonSnapshot.from_dict(h) for h in data["horizons"]),
        )


def make_entry(
    ticker: str,
    forecast: ForecastResult,
    action: str,
    note: str,
    fee_bps: int,
    flat_band_1d: float,
    recorded_at: str,
) -> LedgerEntry:
    """Build an entry dated at the forecast's last bar -- never a chosen date,
    so a decision cannot be back-filled once the outcome is known."""
    if action not in ACTIONS:
        raise ValueError(f"action must be one of {ACTIONS}, got {action!r}")
    as_of = f"{forecast.as_of:%Y-%m-%d}"
    snapshots = tuple(
        HorizonSnapshot(
            horizon=int(hf.horizon),
            band=float(hf.band),
            probs=_floats(hf.probs),
            base=_floats(hf.base),
            skill=float(tr.skill),
            regime_skill=float(tr.regime_skill),
            follow_action=follow_action(hf.probs),
        )
        for hf, tr in zip(forecast.horizons, forecast.track, strict=True)
    )
    return LedgerEntry(
        id=f"{ticker}-{as_of}",
        ticker=ticker,
        as_of=as_of,
        entry_close=float(forecast.last_close),
        action=action,
        note=note,
        recorded_at=recorded_at,
        regime=int(forecast.state),
        days_in_state=int(forecast.days_in_state),
        fee_bps=int(fee_bps),
        flat_band_1d=float(flat_band_1d),
        horizons=snapshots,
    )


def duplicate(entries: Sequence[LedgerEntry], ticker: str, as_of: str) -> bool:
    return any(e.ticker == ticker and e.as_of == as_of for e in entries)


@dataclass(frozen=True)
class HorizonResult:
    """Outcome of one entry at one horizon. Numeric fields are NaN unless settled."""

    horizon: int
    status: str
    exit_date: pd.Timestamp | None = None
    ret: float = math.nan
    bucket: int | None = None
    my_pnl: float = math.nan
    my_hit: bool | None = None
    follow_action: str = "hold"
    follow_pnl: float = math.nan
    follow_hit: bool | None = None
    hold_ret: float = math.nan


def _bucket(ret: float, band: float) -> int:
    if ret > band:
        return UP
    return DOWN if ret < -band else FLAT


def _pnl(action: str, ret: float, round_trip_fee: float) -> float:
    if action == "buy":
        return ret - round_trip_fee
    if action == "sell":
        return -ret - round_trip_fee
    return 0.0


def _hit(action: str, bucket: int) -> bool:
    return _ACTION_BUCKET[action] == bucket


def _unsettled(entry: LedgerEntry, snap: HorizonSnapshot, today: pd.Timestamp) -> HorizonResult:
    start = np.datetime64(pd.Timestamp(entry.as_of).date())
    end = np.datetime64(today.date())
    stale = int(np.busday_count(start, end)) > snap.horizon + STALE_GRACE_DAYS
    status = NO_DATA if stale else PENDING
    return HorizonResult(snap.horizon, status, follow_action=snap.follow_action)


def _settle_one(
    entry: LedgerEntry, snap: HorizonSnapshot, later: pd.Series, today: pd.Timestamp
) -> HorizonResult:
    if len(later) < snap.horizon:
        return _unsettled(entry, snap, today)
    ret = float(later.iloc[snap.horizon - 1]) / entry.entry_close - 1
    fee = 2 * entry.fee_bps / 10_000
    bucket = _bucket(ret, snap.band)
    return HorizonResult(
        horizon=snap.horizon,
        status=SETTLED,
        exit_date=later.index[snap.horizon - 1],
        ret=ret,
        bucket=bucket,
        my_pnl=_pnl(entry.action, ret, fee),
        my_hit=_hit(entry.action, bucket),
        follow_action=snap.follow_action,
        follow_pnl=_pnl(snap.follow_action, ret, fee),
        follow_hit=_hit(snap.follow_action, bucket),
        hold_ret=ret,
    )


def _closes_after(close: pd.Series, as_of: pd.Timestamp) -> pd.Series:
    """Valid closes strictly after ``as_of``, on a tz-naive DatetimeIndex.

    NaN closes are dropped so the h-th bar is a real price; an empty or
    non-datetime series simply yields no later bars.
    """
    clean = close.dropna()
    index = pd.DatetimeIndex(clean.index)
    if index.tz is not None:
        index = index.tz_localize(None)
    clean = pd.Series(clean.to_numpy(dtype=float), index=index)
    return clean[clean.index > as_of]


def settle(entry: LedgerEntry, close: pd.Series, today: pd.Timestamp) -> tuple[HorizonResult, ...]:
    """Grade ``entry`` at every recorded horizon using only closes strictly
    after its ``as_of`` date; exit is the h-th such trading day."""
    later = _closes_after(close, pd.Timestamp(entry.as_of))
    return tuple(_settle_one(entry, snap, later, today) for snap in entry.horizons)


def _row(pnls: list[float], hits: list[bool], fees: float) -> dict[str, float]:
    n = len(pnls)
    return {
        "정산 건수": n,
        "적중률": sum(hits) / n if n else math.nan,
        "평균 손익": sum(pnls) / n if n else math.nan,
        "누적 손익": float(sum(pnls)) if n else math.nan,
        "수수료 합계": fees,
    }


def summarize(
    entries: Sequence[LedgerEntry],
    results_by_id: Mapping[str, Sequence[HorizonResult]],
    horizon: int,
) -> pd.DataFrame:
    """Compare my decisions, following the forecast, and buy & hold over the
    settled entries at ``horizon`` (simple sums, not compounded)."""
    mine: tuple[list[float], list[bool]] = ([], [])
    follow: tuple[list[float], list[bool]] = ([], [])
    held: tuple[list[float], list[bool]] = ([], [])
    my_fees = follow_fees = 0.0
    for entry in entries:
        res = next((r for r in results_by_id.get(entry.id, ()) if r.horizon == horizon), None)
        if res is None or res.status != SETTLED:
            continue
        fee = 2 * entry.fee_bps / 10_000
        mine[0].append(res.my_pnl)
        mine[1].append(bool(res.my_hit))
        follow[0].append(res.follow_pnl)
        follow[1].append(bool(res.follow_hit))
        held[0].append(res.hold_ret)
        held[1].append(res.bucket == UP)
        my_fees += fee if entry.action != "hold" else 0.0
        follow_fees += fee if res.follow_action != "hold" else 0.0
    rows = {
        ROW_MINE: _row(*mine, my_fees),
        ROW_FOLLOW: _row(*follow, follow_fees),
        ROW_HOLD: _row(*held, 0.0),
    }
    return pd.DataFrame.from_dict(rows, orient="index")[_SUMMARY_COLUMNS]
