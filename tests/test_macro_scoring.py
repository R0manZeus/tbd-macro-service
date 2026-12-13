import pytest

from app.services.macro_service import build_macro_driver, calculate_macro_score


@pytest.mark.parametrize(
    "args,expected",
    [
        (
            ("USD", 2.5, 2.7, 1.8, 4.2),
            {
                "inflation_score": 62.5,
                "core_inflation_score": 60.0,
                "inflation_signal": 61.0,
                "inflation_divergence": 0.2,
                "unemployment_score": 50.0,
                "growth_score": 67.0,
                "overall_macro_score": 58.9,
            },
        ),
        (
            ("CAD", 2.3, None, 1.5, 6.2, 2.5, 2.7, 2.9),
            {
                "inflation_score": 60.3,
                "core_inflation_score": 60.0,
                "inflation_signal": 60.12,
                "inflation_divergence": 0.3,
                "unemployment_score": 50.0,
                "growth_score": 62.5,
                "overall_macro_score": 57.56,
            },
        ),
        (
            ("JPY", 3.1, 2.8, 0.5, 2.4),
            {
                "inflation_score": 69.1,
                "core_inflation_score": 60.0,
                "inflation_signal": 63.64,
                "inflation_divergence": 0.3,
                "unemployment_score": 51.5,
                "growth_score": 47.5,
                "overall_macro_score": 56.77,
            },
        ),
        (
            ("CHF", None, None, None, None),
            {
                "inflation_score": 50.0,
                "core_inflation_score": 50.0,
                "inflation_signal": 50.0,
                "inflation_divergence": None,
                "unemployment_score": 50.0,
                "growth_score": 50.0,
                "overall_macro_score": 50.0,
            },
        ),
    ],
)
def test_scoring_matches_monolith_golden_cases(args, expected):
    assert calculate_macro_score(*args) == expected


def test_cad_cpi_common_is_reference_only():
    first = calculate_macro_score("CAD", 2.0, None, 2.0, 6.0, 3.0, 3.0, 0.0)
    second = calculate_macro_score("CAD", 2.0, None, 2.0, 6.0, 3.0, 3.0, 99.0)
    assert first == second


def test_cad_trim_and_median_are_scored_independently():
    result = calculate_macro_score("CAD", 2.0, None, 2.0, 6.0, 4.0, 2.0, 100.0)
    assert result["core_inflation_score"] == pytest.approx(70.0)


def test_macro_driver_fallback_without_previous_state():
    assert (
        build_macro_driver(None, {"inflation_signal": 60, "unemployment_score": 50, "growth_score": 50})
        == "macro conditions change"
    )
