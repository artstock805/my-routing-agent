"""Theme constants and style_fig: pure, importable without a running app."""

from __future__ import annotations

import plotly.graph_objects as go

from markov_regime.ui import theme


def test_regime_color_and_name_cover_all_three_states() -> None:
    assert set(theme.REGIME_COLOR) == {0, 1, 2}
    assert set(theme.REGIME_NAME) == {0, 1, 2}
    assert theme.REGIME_NAME[0] == "BEAR"
    assert theme.REGIME_NAME[2] == "BULL"


def test_pos_name_covers_long_flat_short() -> None:
    assert set(theme.POS_NAME) == {1, 0, -1}


def test_style_fig_sets_height_and_theme_colors() -> None:
    fig = go.Figure()
    styled = theme.style_fig(fig, height=321, legend=True)

    assert styled is fig
    assert styled.layout.height == 321
    assert styled.layout.showlegend is True
    assert styled.layout.paper_bgcolor == theme.PANEL


def test_global_css_contains_orange_accent_and_mono_font() -> None:
    assert theme.ORANGE in theme.GLOBAL_CSS
    assert "JetBrains Mono" in theme.GLOBAL_CSS
