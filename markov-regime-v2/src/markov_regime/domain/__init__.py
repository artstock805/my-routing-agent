"""Pure domain layer: numpy/pandas only.

Never import streamlit, plotly, or yfinance here (enforced by
tests/test_architecture.py::test_domain_imports_no_streamlit_plotly_yfinance).
"""
