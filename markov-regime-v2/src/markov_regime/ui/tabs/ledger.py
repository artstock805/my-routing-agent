"""LEDGER tab: the paper ledger -- decisions recorded from the FORECAST tab,
graded against real closes that arrived afterwards.

Settlement is recomputed from price data on every render (nothing about
results is stored). Independent of the current analysis: it reads the ledger
file and fetches closes per recorded ticker.

See docs/superpowers/specs/2026-11-01-paper-ledger-design.md section 5.2.

Must not import any sibling ``ui/tabs/*`` module.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence

import pandas as pd
import streamlit as st

from markov_regime.data.ledger_store import LedgerStore
from markov_regime.data.source import PriceSource
from markov_regime.domain import ledger as dl
from markov_regime.domain.config import AnalysisConfig
from markov_regime.domain.ledger import HorizonResult, LedgerEntry
from markov_regime.ui import cache, ledger_actions, theme
from markov_regime.ui.components import box, esc, show

HOLD_GREY = "#a3a3a3"
RECENT_LIMIT = 30
MIN_SETTLED = 30
HORIZON_LABELS = {1: "1일", 5: "5일", 20: "20일"}
_MINUS = "−"
_DASH = "—"
_STATUS_KO = {dl.SETTLED: "정산", dl.PENDING: "대기", dl.NO_DATA: "데이터 없음"}
_RESULT_COLUMNS = [
    "날짜", "종목", "내 판단", "예보 판단", "당시 오름/내림 확률", "상태", "수익률", "메모",
]
_FOOTER = "※ 가상 기록이며 실제 주문은 나가지 않습니다. 투자 권유가 아닙니다."
_EMPTY_HINT = (
    "아직 기록이 없습니다. FORECAST 탭 맨 아래 '오늘 판단 기록'에서 매수·매도·관망을 기록하세요."
)


def _pct(value: float, digits: int = 1) -> str:
    return _DASH if math.isnan(value) else f"{value * 100:.{digits}f}%"


def _signed_pct(value: float, digits: int = 1) -> str:
    if math.isnan(value):
        return _DASH
    return f"{'+' if value >= 0 else _MINUS}{abs(value) * 100:.{digits}f}%"


def _fee_text(value: float) -> str:
    return _DASH if value == 0 else f"{_MINUS}{value * 100:.1f}%"


def _pnl_color(value: float) -> str:
    if math.isnan(value) or value == 0:
        return theme.TEXT
    return theme.GREEN if value > 0 else theme.RED


def _tile(label: str, value: str, color: str = theme.TEXT, sub: str = "") -> str:
    sub_html = f'<div style="color:{theme.DIM};font-size:.7rem">{esc(sub)}</div>' if sub else ""
    return (
        '<div class="pnl" style="flex:1 1 150px;margin:0">'
        f'<div style="color:{theme.DIM};font-size:.72rem">{esc(label)}</div>'
        f'<div style="color:{color};font-size:1.25rem;font-weight:700">{esc(value)}</div>'
        f"{sub_html}</div>"
    )


def tiles_html(n_records: int, summary: pd.DataFrame) -> str:
    """The six summary tiles for the selected horizon."""
    mine, follow = summary.loc[dl.ROW_MINE], summary.loc[dl.ROW_FOLLOW]
    held = summary.loc[dl.ROW_HOLD]
    settled = int(mine["정산 건수"]) > 0

    def pnl(row: pd.Series) -> float:
        return float(row["누적 손익"]) if settled else math.nan

    tiles = [
        _tile("기록", f"{n_records}건"),
        _tile("정산", f"{int(mine['정산 건수'])}건"),
        _tile("내 적중률", _pct(float(mine["적중률"]))),
        _tile(
            "내 누적 손익",
            _signed_pct(pnl(mine)),
            _pnl_color(pnl(mine)),
        ),
        _tile("수수료 합계", _fee_text(float(mine["수수료 합계"])), theme.YELLOW),
        _tile(
            "예보 따라하기 손익",
            _signed_pct(pnl(follow)),
            _pnl_color(pnl(follow)),
            sub=f"(그냥 보유 {_signed_pct(pnl(held))})",
        ),
    ]
    body = "".join(tiles)
    return f'<div style="display:flex;flex-wrap:wrap;gap:.5rem;margin-bottom:.6rem">{body}</div>'


def _result_at(
    entry: LedgerEntry, results: Mapping[str, Sequence[HorizonResult]], horizon: int
) -> HorizonResult | None:
    return next((r for r in results.get(entry.id, ()) if r.horizon == horizon), None)


def _square_color(entry: LedgerEntry, res: HorizonResult | None) -> str:
    if res is None or res.status == dl.PENDING:
        return theme.YELLOW
    if res.status == dl.NO_DATA:
        return theme.DIM
    if entry.action == "hold":
        return HOLD_GREY
    return theme.GREEN if res.my_hit else theme.RED


def _chronological(entries: Sequence[LedgerEntry]) -> list[LedgerEntry]:
    return sorted(entries, key=lambda e: (e.as_of, e.recorded_at))


def _square_html(entry: LedgerEntry, color: str) -> str:
    return (
        f'<i title="{esc(entry.ticker)} {esc(entry.as_of)}" style="display:inline-block;'
        f'width:14px;height:14px;margin-right:3px;background:{color}"></i>'
    )


def strip_html(
    entries: Sequence[LedgerEntry], results: Mapping[str, Sequence[HorizonResult]], horizon: int
) -> str:
    """Small squares for the latest ``RECENT_LIMIT`` entries, oldest to newest."""
    squares = "".join(
        _square_html(e, _square_color(e, _result_at(e, results, horizon)))
        for e in _chronological(entries)[-RECENT_LIMIT:]
    )
    legend = (
        f'<span style="color:{theme.DIM};font-size:.72rem;margin-left:.6rem">'
        "초록=맞음 · 빨강=틀림 · 회색=관망 · 노랑=대기</span>"
    )
    return f'<div class="pnl"><div style="line-height:1">{squares}{legend}</div></div>'


def _return_text(res: HorizonResult | None) -> str:
    if res is None or res.status != dl.SETTLED:
        return _DASH
    return _signed_pct(res.ret, 2)


def _entry_row(entry: LedgerEntry, res: HorizonResult | None, horizon: int) -> dict[str, str]:
    snap = next((s for s in entry.horizons if s.horizon == horizon), None)
    probs = _DASH if snap is None else f"{_pct(snap.probs[dl.UP])} / {_pct(snap.probs[dl.DOWN])}"
    return {
        "날짜": entry.as_of,
        "종목": entry.ticker,
        "내 판단": ledger_actions.ACTION_KO[entry.action],
        "예보 판단": ledger_actions.ACTION_KO[snap.follow_action] if snap else _DASH,
        "당시 오름/내림 확률": probs,
        "상태": _STATUS_KO[res.status if res else dl.PENDING],
        "수익률": _return_text(res),
        "메모": entry.note,
    }


def entries_table(
    entries: Sequence[LedgerEntry], results: Mapping[str, Sequence[HorizonResult]], horizon: int
) -> pd.DataFrame:
    """Newest-first listing of every entry at the selected horizon."""
    rows = [
        _entry_row(e, _result_at(e, results, horizon), horizon)
        for e in reversed(_chronological(entries))
    ]
    return pd.DataFrame(rows, columns=_RESULT_COLUMNS)


def comparison_table(summary: pd.DataFrame) -> pd.DataFrame:
    """The three-way comparison, formatted for display."""
    return pd.DataFrame(
        {
            "정산 건수": summary["정산 건수"].astype(int),
            "적중률": summary["적중률"].map(_pct),
            "평균 손익": summary["평균 손익"].map(lambda v: _signed_pct(v, 2)),
            "누적 손익": summary["누적 손익"].map(_signed_pct),
            "수수료 합계": summary["수수료 합계"].map(_fee_text),
        }
    )


def _load_closes(
    entries: Sequence[LedgerEntry], source: PriceSource, years: int
) -> dict[str, pd.Series]:
    closes: dict[str, pd.Series] = {}
    for ticker in sorted({e.ticker for e in entries}):
        ohlc = cache.fetch_ohlc(source, ticker, years)
        closes[ticker] = (
            ohlc["Close"] if not ohlc.empty else pd.Series(dtype=float, index=pd.DatetimeIndex([]))
        )
    return closes


def _settle_all(
    entries: Sequence[LedgerEntry], closes: Mapping[str, pd.Series]
) -> dict[str, tuple[HorizonResult, ...]]:
    today = pd.Timestamp.today().normalize()
    return {e.id: dl.settle(e, closes[e.ticker], today) for e in entries}


def _render_delete(store: LedgerStore, entries: Sequence[LedgerEntry]) -> None:
    with box("ledger_delete", "기록 삭제", theme.RED):
        ids = [e.id for e in reversed(_chronological(entries))]
        st.selectbox("삭제할 기록", ids, key=ledger_actions.DELETE_ID_KEY)
        confirmed = st.checkbox(
            "정말 삭제합니다 (되돌릴 수 없습니다)", key=ledger_actions.DELETE_OK_KEY
        )
        st.button(
            "삭제", key="ledger_delete_btn", disabled=not confirmed,
            on_click=ledger_actions.delete_entry, args=(st.session_state, store),
        )


def render(cfg: AnalysisConfig, source: PriceSource) -> None:
    store = ledger_actions.get_store()
    flash = ledger_actions.pop_flash(st.session_state, ledger_actions.DELETE_FLASH_KEY)
    if flash is not None:
        (st.success if flash[0] == "success" else st.warning)(flash[1])
    entries, unreadable = store.load()
    if unreadable:
        st.warning(f"읽지 못한 기록 {unreadable}건 (건너뛰었습니다)")
    if not entries:
        st.info(_EMPTY_HINT)
        st.caption(_FOOTER)
        return

    with st.spinner("장부 정산 중 …"):
        results = _settle_all(entries, _load_closes(entries, source, cfg.years))
    tiles_slot, strip_slot = st.container(), st.container()
    horizon = st.radio(
        "기간", list(HORIZON_LABELS), format_func=HORIZON_LABELS.__getitem__, horizontal=True,
        key="ledger_horizon",
    )
    summary = dl.summarize(entries, results, horizon)
    with tiles_slot:
        show(tiles_html(len(entries), summary))
    with strip_slot:
        show(strip_html(entries, results, horizon))

    with box("ledger_compare", f"성적 비교 ({HORIZON_LABELS[horizon]} 뒤)", theme.ORANGE):
        st.dataframe(comparison_table(summary), width="stretch")
        if int(summary.loc[dl.ROW_MINE, "정산 건수"]) < MIN_SETTLED:
            st.caption(f"표본 적음 — 정산 {MIN_SETTLED}건 미만이라 성적을 믿기 어렵습니다.")
    with box("ledger_entries", "기록 목록 (최신순)", theme.CYAN):
        st.dataframe(entries_table(entries, results, horizon), hide_index=True, width="stretch")
    _render_delete(store, entries)
    st.caption(_FOOTER)
