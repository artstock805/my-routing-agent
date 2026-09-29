"""RED test for T10 (docs/task_list.md): the shipped Streamlit config and
launcher script must bind to loopback only (docs/audit_v1.md SEC-001: v1's
run_dashboard.bat/`.streamlit/config.toml` bound to all interfaces with zero
authentication, confirmed reachable from LAN/WAN)."""

from __future__ import annotations

import tomllib
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]


def test_config_binds_loopback() -> None:
    config_path = _ROOT / ".streamlit" / "config.toml"
    data = tomllib.loads(config_path.read_text(encoding="utf-8"))

    assert data["server"]["address"] == "127.0.0.1"


def test_run_dashboard_bat_binds_loopback() -> None:
    bat_path = _ROOT / "run_dashboard.bat"
    text = bat_path.read_text(encoding="utf-8")

    assert "--server.address 127.0.0.1" in text


def test_requirements_txt_has_pinned_upper_bounds() -> None:
    req_path = _ROOT / "requirements.txt"
    text = req_path.read_text(encoding="utf-8")
    deps = [
        line.strip()
        for line in text.splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]
    assert deps, "requirements.txt must list at least one dependency"
    for dep in deps:
        assert "<" in dep, f"{dep!r} has no pinned upper bound (SEC-006/MLE-10)"
