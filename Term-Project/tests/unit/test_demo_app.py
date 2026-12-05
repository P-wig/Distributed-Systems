from pathlib import Path

import pytest

pytest.importorskip("streamlit")
pytest.importorskip("plotly")
from streamlit.testing.v1 import AppTest  # noqa: E402

APP = Path(__file__).resolve().parents[2] / "demo" / "app.py"
ALGORITHMS = ["Centralized", "LayeredRand", "CoinRand", "RingRand"]


def new_app() -> AppTest:
    at = AppTest.from_file(str(APP), default_timeout=120)
    at.run()
    assert not at.exception
    return at


def button(at: AppTest, prefix: str):
    return next(b for b in at.button if b.label.startswith(prefix))


def small_race(at: AppTest, adversary: str, rule: str = "") -> None:
    at.select_slider[0].set_value(16)
    if rule:
        at.selectbox[1].set_value(rule)
    at.radio[0].set_value(adversary)
    button(at, "Start race").click()
    at.run()
    assert not at.exception


def test_four_lanes_race_and_all_raise_the_alert():
    at = new_app()
    lanes = [s.value for s in at.subheader if s.value in ALGORITHMS]
    assert lanes == ALGORITHMS
    small_race(at, "single_node")
    assert len(at.success) == 4
    assert any("single_node" in c.value for c in at.caption)
    assert not at.warning


def test_race_again_uses_the_next_seed_and_can_change_the_adversary():
    at = new_app()
    small_race(at, "uniform")
    assert any("seed 1" in c.value for c in at.caption)
    at.radio[0].set_value("few_nodes")
    button(at, "Race again").click()
    at.run()
    assert not at.exception
    assert len(at.success) == 4
    assert any("few_nodes" in c.value and "seed 2" in c.value for c in at.caption)


def test_a_deterministic_rule_is_applied_to_the_random_algorithms_only():
    at = new_app()
    small_race(at, "adaptive", rule="round_robin")
    titles = [s.value for s in at.subheader]
    assert "Centralized" in titles
    assert "CoinRand (round robin)" in titles
    assert "RingRand (round robin)" in titles
