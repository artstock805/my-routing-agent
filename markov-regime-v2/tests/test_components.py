"""RED test for T9 (docs/task_list.md): ui/components.py must html.escape any
user-derived string before it reaches an ``unsafe_allow_html=True`` markdown
block (docs/audit_v1.md SEC-003: v1 interpolated the raw ticker into HTML).
"""

from __future__ import annotations

from markov_regime.ui.components import box_header_html, fnum, fvol, panel, sign_color


def test_components_escape_html() -> None:
    """A ticker-like string containing an HTML/script payload must come out
    escaped, both as a panel title and as a row label/value."""
    payload = "<img src=x onerror=alert(1)>"

    html = panel(payload, "#ff8c00", rows=[(payload, payload, "#fff")])

    assert "<img" not in html
    assert "&lt;img" in html

    header_html = box_header_html(payload, "#ff8c00")
    assert "<img" not in header_html
    assert "&lt;img" in header_html


def test_panel_renders_plain_rows_unescaped_for_known_safe_values() -> None:
    html = panel("PERFORMANCE", "#a78bfa", rows=[("Sharpe", "1.23", "#fff")])
    assert "PERFORMANCE" in html
    assert "Sharpe" in html
    assert "1.23" in html


def test_panel_bar_row_renders_width_bar() -> None:
    html = panel("NEXT-DAY", "#ff8c00", rows=[("__bar__", 42.5, "#22c55e")])
    assert "width:42.5%" in html


def test_fnum_formats_and_handles_nan() -> None:
    assert fnum(1234.5, "{:,.2f}", pre="$") == "$1,234.50"
    assert fnum(float("nan")) == "—"
    assert fnum(None) == "—"


def test_fvol_scales_by_magnitude() -> None:
    assert fvol(1_500_000_000) == "1.50B"
    assert fvol(2_500_000) == "2.50M"
    assert fvol(3_500) == "3.50K"
    assert fvol(42) == "42"
    assert fvol(float("nan")) == "—"


def test_sign_color_picks_by_sign() -> None:
    assert sign_color(1.0, pos="G", neg="R", zero="Z") == "G"
    assert sign_color(-1.0, pos="G", neg="R", zero="Z") == "R"
    assert sign_color(0.0, pos="G", neg="R", zero="Z") == "Z"
    assert sign_color(float("nan"), pos="G", neg="R", zero="Z") == "Z"
