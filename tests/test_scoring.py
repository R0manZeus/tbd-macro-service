import pytest
from app.scoring import calculate_macro_score, build_macro_driver

def test_zero_inflation_and_growth_follow_existing_model():
    result = calculate_macro_score("USD", 0.0, 0.0, 0.0, 4.2)
    assert result["overall_macro_score"] == pytest.approx(40.5)
    assert result["inflation_score"] == pytest.approx(35.0)
    assert result["core_inflation_score"] == pytest.approx(35.0)

def test_cad_common_is_not_used_for_core_score():
    a = calculate_macro_score("CAD", 2.0, None, 2.0, 6.0, 3.0, 3.0, 0.0)
    b = calculate_macro_score("CAD", 2.0, None, 2.0, 6.0, 3.0, 3.0, 99.0)
    assert a["core_inflation_score"] == b["core_inflation_score"]
    assert a["overall_macro_score"] == b["overall_macro_score"]

def test_cad_trim_and_median_are_scored_independently():
    result = calculate_macro_score("CAD", 2.0, None, 2.0, 6.0, 4.0, 2.0, 100.0)
    assert result["core_inflation_score"] == pytest.approx(70.0)

def test_driver_returns_fallback_without_previous_scores():
    current = {"inflation_signal": 60, "unemployment_score": 50, "growth_score": 50}
    assert build_macro_driver(None, current) == "macro conditions change"
