"""Paper-ledger domain logic: follow-the-forecast rule, entry creation, and
settlement / summary arithmetic (hand-computed expectations)."""

from __future__ import annotations

import math

import numpy as np
import pandas as pd
import pytest

from markov_regime.domain import ledger
from markov_regime.domain.ledger import HorizonSnapshot, LedgerEntry
from markov_regime.domain.types import ForecastResult, HorizonForecast, TrackRecord

AS_OF = "2026-01-02"  # a Friday
ENTRY_CLOSE = 100.0
FEE_BPS = 10  # round trip = 0.002
BAND_1D = 0.005


def _snap(horizon: int = 1, probs=(0.2, 0.3, 0.5), band: float | None = None) -> HorizonSnapshot:
    return HorizonSnapshot(
        horizon=horizon,
        band=BAND_1D * math.sqrt(horizon) if band is None else band,
        probs=probs,
        base=(0.3, 0.4, 0.3),
        skill=0.01,
        regime_skill=0.02,
        follow_action=ledger.follow_action(probs),
    )


def _entry(action: str = "buy", horizons=(1,), band: float | None = None, as_of: str = AS_OF):
    return LedgerEntry(
        id=f"SPY-{as_of}",
        ticker="SPY",
        as_of=as_of,
        entry_close=ENTRY_CLOSE,
        action=action,
        note="메모",
        recorded_at="2026-01-02T10:00:00+09:00",
        regime=2,
        days_in_state=3,
        fee_bps=FEE_BPS,
        flat_band_1d=BAND_1D,
        horizons=tuple(_snap(h, band=band) for h in horizons),
    )


def _close(values: list[float], start: str = "2026-01-02") -> pd.Series:
    idx = pd.bdate_range(start=start, periods=len(values))
    return pd.Series(values, index=idx, dtype=float)


def _result(entry: LedgerEntry, close: pd.Series, today: str = "2026-01-30", i: int = 0):
    return ledger.settle(entry, close, pd.Timestamp(today))[i]


# --- follow_action ---------------------------------------------------------


@pytest.mark.parametrize(
    ("probs", "expected"),
    [
        ((0.2, 0.3, 0.5), "buy"),
        ((0.5, 0.3, 0.2), "sell"),
        ((0.2, 0.6, 0.2), "hold"),
        ((float("nan"), 0.3, 0.5), "hold"),
    ],
)
def test_follow_action_picks_highest_probability_bucket(probs, expected) -> None:
    assert ledger.follow_action(probs) == expected


# --- make_entry ------------------------------------------------------------


def _track(h: int) -> TrackRecord:
    return TrackRecord(
        horizon=h, n_evaluated=50, hit_rate=0.5, base_hit_rate=0.4, brier=0.6,
        base_brier=0.62, skill=0.03, calibration=pd.DataFrame(), regime_state=2,
        regime_n=20, regime_hit_rate=0.5, regime_base_hit_rate=0.4, regime_skill=0.04,
    )


def _horizon(h: int, probs) -> HorizonForecast:
    return HorizonForecast(
        horizon=h, band=BAND_1D * math.sqrt(h), state=2, probs=probs,
        base=(0.3, 0.4, 0.3), n=100, n_total=300, ci=((0, 1),) * 3, low_sample=False,
    )


def _forecast() -> ForecastResult:
    return ForecastResult(
        as_of=pd.Timestamp("2026-01-02"), last_close=123.45, state=2, days_in_state=4,
        horizons=(_horizon(1, (0.2, 0.3, 0.5)), _horizon(5, (0.6, 0.3, 0.1))),
        track=(_track(1), _track(5)), fan=pd.DataFrame(),
    )


def test_make_entry_uses_last_bar_and_builds_id() -> None:
    entry = ledger.make_entry(
        "SPY", _forecast(), "buy", "note", FEE_BPS, BAND_1D, "2026-01-03T09:00:00+09:00"
    )

    assert entry.as_of == "2026-01-02"
    assert entry.entry_close == pytest.approx(123.45)
    assert entry.id == "SPY-2026-01-02"
    assert entry.regime == 2
    assert entry.days_in_state == 4
    assert [s.horizon for s in entry.horizons] == [1, 5]
    assert [s.follow_action for s in entry.horizons] == ["buy", "sell"]
    assert entry.horizons[0].skill == pytest.approx(0.03)
    assert entry.horizons[0].regime_skill == pytest.approx(0.04)


def test_make_entry_rejects_unknown_action() -> None:
    with pytest.raises(ValueError, match="action"):
        ledger.make_entry("SPY", _forecast(), "short", "", FEE_BPS, BAND_1D, "t")


# --- serialization ---------------------------------------------------------


def test_to_dict_from_dict_round_trips_and_maps_nan_to_none() -> None:
    nan = float("nan")
    entry = _entry()
    entry = LedgerEntry(**{**entry.__dict__, "horizons": (_snap(1, probs=(nan, nan, nan)),)})

    data = entry.to_dict()
    restored = LedgerEntry.from_dict(data)

    assert data["horizons"][0]["probs"] == [None, None, None]
    assert math.isnan(restored.horizons[0].probs[0])
    assert restored.horizons[0].follow_action == "hold"
    assert restored.id == entry.id and restored.note == "메모"


def test_from_dict_raises_on_missing_field() -> None:
    with pytest.raises((KeyError, ValueError, TypeError)):
        LedgerEntry.from_dict({"id": "x"})


# --- settle: hand-computed -------------------------------------------------


def test_settle_buy_up_deducts_round_trip_fee() -> None:
    # r = 101/100 - 1 = 0.01 > band 0.005 -> UP; pnl = 0.01 - 0.002
    res = _result(_entry("buy"), _close([100, 101]))

    assert res.status == "settled"
    assert res.exit_date == pd.Timestamp("2026-01-05")
    assert res.ret == pytest.approx(0.01)
    assert res.bucket == ledger.UP
    assert res.my_pnl == pytest.approx(0.008)
    assert res.my_hit is True
    assert res.hold_ret == pytest.approx(0.01)


def test_settle_sell_after_drop_profits_minus_fee() -> None:
    # r = -0.02 -> DOWN; sell pnl = 0.02 - 0.002
    res = _result(_entry("sell"), _close([100, 98]))

    assert res.bucket == ledger.DOWN
    assert res.my_pnl == pytest.approx(0.018)
    assert res.my_hit is True


def test_settle_sell_after_rise_loses_move_plus_fee() -> None:
    res = _result(_entry("sell"), _close([100, 101]))

    assert res.my_pnl == pytest.approx(-0.012)
    assert res.my_hit is False


def test_settle_hold_has_zero_pnl_and_hits_only_when_flat() -> None:
    flat = _result(_entry("hold"), _close([100, 100.3]))  # r = 0.003 within band
    up = _result(_entry("hold"), _close([100, 101]))

    assert flat.bucket == ledger.FLAT and flat.my_pnl == 0.0 and flat.my_hit is True
    assert up.my_pnl == 0.0 and up.my_hit is False


def test_settle_exact_band_is_flat() -> None:
    # r exactly equals the stored band -> FLAT (strict inequality)
    res = _result(_entry("buy", band=0.5), _close([100, 150]))

    assert res.bucket == ledger.FLAT
    assert res.my_hit is False


def test_settle_follow_and_buy_hold_columns() -> None:
    # snapshot probs favour UP -> follow = buy; r = 0.01
    res = _result(_entry("hold"), _close([100, 101]))

    assert res.follow_action == "buy"
    assert res.follow_pnl == pytest.approx(0.008)
    assert res.follow_hit is True


def test_settle_uses_hth_trading_date_after_as_of() -> None:
    close = _close([100, 101, 102, 103, 104, 105, 106])
    entry = _entry("buy", horizons=(1, 5))

    results = ledger.settle(entry, close, pd.Timestamp("2026-02-27"))

    assert results[1].exit_date == close.index[5]
    assert results[1].ret == pytest.approx(0.05)


def test_settle_is_pending_when_not_enough_later_bars() -> None:
    entry = _entry("buy", horizons=(1, 5))

    results = ledger.settle(entry, _close([100, 101, 102]), pd.Timestamp("2026-01-06"))

    assert results[0].status == "settled"
    assert results[1].status == "pending"
    assert results[1].exit_date is None
    assert math.isnan(results[1].my_pnl)


def test_settle_is_no_data_when_stale_beyond_horizon_plus_30_business_days() -> None:
    res = _result(_entry("buy"), _close([100]), today="2026-06-30")

    assert res.status == "no_data"


def test_settle_pending_right_at_the_stale_boundary() -> None:
    # exactly h + 30 business days after as_of is still pending
    as_of = pd.Timestamp(AS_OF)
    today = as_of + pd.offsets.BDay(31)

    res = ledger.settle(_entry("buy"), _close([100]), today)[0]

    assert res.status == "pending"


def test_settle_ignores_bars_on_or_before_as_of() -> None:
    close = _close([90, 95, 100, 101], start="2025-12-30")  # 12-30,12-31,01-01,01-02

    res = ledger.settle(_entry("buy"), close, pd.Timestamp("2026-02-01"))[0]

    assert res.status == "pending"


# --- duplicate -------------------------------------------------------------


def test_duplicate_matches_same_ticker_and_as_of_only() -> None:
    entries = [_entry()]

    assert ledger.duplicate(entries, "SPY", AS_OF) is True
    assert ledger.duplicate(entries, "QQQ", AS_OF) is False
    assert ledger.duplicate(entries, "SPY", "2026-01-05") is False


# --- summarize -------------------------------------------------------------


def _summary_fixture():
    close_a = _close([100, 101])  # buy, r = +0.01 (UP)
    entry_a = _entry("buy", as_of="2026-01-02")
    close_b = _close([100, 98], start="2026-01-05")  # sell, r = -0.02 (DOWN)
    entry_b = _entry("sell", as_of="2026-01-05")
    entry_c = _entry("hold", as_of="2026-01-06")  # pending: no later bar
    today = pd.Timestamp("2026-01-12")
    results = {
        entry_a.id: ledger.settle(entry_a, close_a, today),
        entry_b.id: ledger.settle(entry_b, close_b, today),
        entry_c.id: ledger.settle(entry_c, _close([100], start="2026-01-06"), today),
    }
    return [entry_a, entry_b, entry_c], results


def test_summarize_totals_for_three_strategies() -> None:
    entries, results = _summary_fixture()

    df = ledger.summarize(entries, results, 1)

    assert list(df.index) == ["내 판단", "예보 따라하기", "그냥 보유"]
    mine = df.loc["내 판단"]
    assert mine["정산 건수"] == 2  # pending excluded
    assert mine["적중률"] == pytest.approx(1.0)
    assert mine["누적 손익"] == pytest.approx(0.008 + 0.018)
    assert mine["평균 손익"] == pytest.approx((0.008 + 0.018) / 2)
    assert mine["수수료 합계"] == pytest.approx(0.004)
    hold = df.loc["그냥 보유"]
    assert hold["누적 손익"] == pytest.approx(0.01 - 0.02)
    assert hold["적중률"] == pytest.approx(0.5)  # bucket UP only for A
    assert hold["수수료 합계"] == 0.0


def test_summarize_follow_row_uses_snapshot_decision_and_fees() -> None:
    entries, results = _summary_fixture()

    follow = ledger.summarize(entries, results, 1).loc["예보 따라하기"]

    # snapshot probs (0.2, 0.3, 0.5) -> follow = buy: A +0.008, B r=-0.02 -> -0.022
    assert follow["누적 손익"] == pytest.approx(0.008 - 0.022)
    assert follow["적중률"] == pytest.approx(0.5)
    assert follow["수수료 합계"] == pytest.approx(0.004)


def test_summarize_hold_trades_cost_no_fee() -> None:
    entry = _entry("hold")
    results = {entry.id: ledger.settle(entry, _close([100, 100.1]), pd.Timestamp("2026-01-12"))}

    mine = ledger.summarize([entry], results, 1).loc["내 판단"]

    assert mine["수수료 합계"] == 0.0 and mine["누적 손익"] == 0.0


def test_summarize_empty_has_zero_counts_and_nan_rates() -> None:
    df = ledger.summarize([], {}, 1)

    assert (df["정산 건수"] == 0).all()
    assert np.isnan(df.loc["내 판단", "적중률"])
    # nothing settled yet: a cumulative "+0.0%" would read as a real result
    assert df["누적 손익"].isna().all()


def test_make_entry_with_numpy_scalars_is_json_serializable() -> None:
    import json
    from dataclasses import replace

    fc = _forecast()
    fc = replace(
        fc,
        state=np.int64(2),
        days_in_state=np.int64(4),
        last_close=np.float64(123.45),
        horizons=tuple(
            replace(h, probs=tuple(np.float64(p) for p in h.probs), horizon=np.int64(h.horizon))
            for h in fc.horizons
        ),
    )

    entry = ledger.make_entry("SPY", fc, "buy", "", np.int64(10), np.float64(0.005), "t")

    assert json.dumps(entry.to_dict())


# --- review regressions ----------------------------------------------------


def test_settle_with_empty_close_is_pending_not_a_crash() -> None:
    res = ledger.settle(_entry("buy"), pd.Series(dtype=float), pd.Timestamp("2026-01-06"))[0]

    assert res.status == "pending"


def test_settle_with_empty_close_goes_stale_to_no_data() -> None:
    res = ledger.settle(_entry("buy"), pd.Series(dtype=float), pd.Timestamp("2026-06-30"))[0]

    assert res.status == "no_data"


def test_settle_accepts_tz_aware_close_index() -> None:
    close = _close([100, 101])
    close.index = close.index.tz_localize("America/New_York")

    res = ledger.settle(_entry("buy"), close, pd.Timestamp("2026-01-30"))[0]

    assert res.status == "settled" and res.ret == pytest.approx(0.01)


def test_settle_skips_nan_closes_when_choosing_exit_bar() -> None:
    close = _close([100, float("nan"), 102])

    res = ledger.settle(_entry("buy"), close, pd.Timestamp("2026-01-30"))[0]

    assert res.status == "settled"
    assert res.ret == pytest.approx(0.02)
    assert not math.isnan(res.my_pnl)
