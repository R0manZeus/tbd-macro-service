"""TradedByDesign macro scoring logic extracted from the source application.

The scoring functions below preserve the existing model; do not change weights
or benchmark values without an explicit product decision and regression tests.
"""

NAIRU_RANGES = {'USD': {'type': 'range', 'value': 4.2, 'range': (4.0, 4.3), 'benchmark_type': 'fed_longer_run_rate', 'source_date': '2026-06'}, 'GBP': {'type': 'point', 'value': 4.75, 'range': None, 'benchmark_type': 'nairu', 'source_date': '2026-02'}, 'AUD': {'type': 'point', 'value': 4.5, 'range': None, 'benchmark_type': 'nairu', 'source_date': '2026'}, 'EUR': {'type': 'point', 'value': 6.7, 'range': None, 'benchmark_type': 'nairu_nawru', 'source_date': '2023'}, 'NZD': {'type': 'range', 'value': 5.0, 'range': (4.5, 5.5), 'benchmark_type': 'nairu', 'source_date': '2019'}, 'CAD': {'type': 'range', 'value': 6.0, 'range': (5.5, 6.5), 'benchmark_type': 'natural_unemployment_rate', 'source_date': '2019'}, 'JPY': {'type': 'range', 'value': 2.75, 'range': (2.5, 3.0), 'benchmark_type': 'structural_unemployment', 'source_date': '2019'}, 'CHF': {'type': 'point', 'value': 3.5, 'range': None, 'benchmark_type': 'natural_structural_unemployment', 'source_date': 'historical'}}

def calculate_macro_score(currency: str, cpi: float | None, core_cpi: float | None, gdp_growth: float | None, unemployment: float | None, cad_cpi_trim: float | None=None, cad_cpi_median: float | None=None, cad_cpi_common: float | None=None) -> dict:
    """
    Calculate the Macro score from the latest available indicators.

    TradedByDesign interprets macro data through the lens of
    expected monetary-policy direction and FX investor perception.

    Macro weighting:
        Core CPI:      30%
        Headline CPI:  20%
        Unemployment:  30%
        GDP Growth:   20%

    The Macro score is recalculated from the current indicator state.
    It is NOT a running points balance.
    """
    inflation_score = 50.0
    if cpi is not None:
        if cpi <= 5.0:
            inflation_score = 35.0 + max(cpi, 0.0) * 11.0
            inflation_score = min(inflation_score, 90.0)
        else:
            inflation_score = 90.0 + (cpi - 5.0) * 1.0
        inflation_score = max(-1000.0, min(1000.0, inflation_score))
    core_inflation_score = 50.0
    if currency.upper() == 'CAD':
        cad_trim_score = 50.0
        cad_median_score = 50.0
        if cad_cpi_trim is not None:
            if cad_cpi_trim >= 5.0:
                cad_trim_score = 90.0
            elif cad_cpi_trim >= 4.0:
                cad_trim_score = 80.0
            elif cad_cpi_trim >= 3.0:
                cad_trim_score = 70.0
            elif cad_cpi_trim >= 2.0:
                cad_trim_score = 60.0
            elif cad_cpi_trim >= 1.0:
                cad_trim_score = 50.0
            else:
                cad_trim_score = 35.0
        if cad_cpi_median is not None:
            if cad_cpi_median >= 5.0:
                cad_median_score = 90.0
            elif cad_cpi_median >= 4.0:
                cad_median_score = 80.0
            elif cad_cpi_median >= 3.0:
                cad_median_score = 70.0
            elif cad_cpi_median >= 2.0:
                cad_median_score = 60.0
            elif cad_cpi_median >= 1.0:
                cad_median_score = 50.0
            else:
                cad_median_score = 35.0
        core_values_present = [value for value in (cad_cpi_trim, cad_cpi_median) if value is not None]
        if core_values_present:
            available_scores = []
            if cad_cpi_trim is not None:
                available_scores.append(cad_trim_score)
            if cad_cpi_median is not None:
                available_scores.append(cad_median_score)
            core_inflation_score = sum(available_scores) / len(available_scores)
    elif core_cpi is not None:
        if core_cpi >= 5.0:
            core_inflation_score = 90.0
        elif core_cpi >= 4.0:
            core_inflation_score = 80.0
        elif core_cpi >= 3.0:
            core_inflation_score = 70.0
        elif core_cpi >= 2.0:
            core_inflation_score = 60.0
        elif core_cpi >= 1.0:
            core_inflation_score = 50.0
        else:
            core_inflation_score = 35.0
    inflation_divergence = None
    inflation_signal = core_inflation_score * 0.6 + inflation_score * 0.4
    if currency.upper() == 'CAD':
        cad_divergence_values = [value for value in (cad_cpi_trim, cad_cpi_median) if value is not None]
        if cpi is not None and cad_divergence_values:
            cad_core_reference = sum(cad_divergence_values) / len(cad_divergence_values)
            inflation_divergence = abs(cpi - cad_core_reference)
    elif cpi is not None and core_cpi is not None:
        inflation_divergence = abs(cpi - core_cpi)
    if inflation_divergence is not None:
        if inflation_divergence >= 1.5:
            inflation_signal = core_inflation_score * 0.75 + inflation_score * 0.25
        elif inflation_divergence >= 0.75:
            inflation_signal = core_inflation_score * 0.65 + inflation_score * 0.35
    growth_score = 50.0
    if gdp_growth is not None:
        if gdp_growth <= 3.0:
            growth_score = 40.0 + gdp_growth * 15.0
        else:
            growth_score = 85.0 + (gdp_growth - 3.0) * 3.0
        growth_score = max(-1000.0, min(1000.0, growth_score))
    unemployment_score = 50.0
    if unemployment is not None:
        benchmark = NAIRU_RANGES.get(currency.upper())
        if benchmark is None:
            unemployment_score = 50.0
        elif benchmark['type'] == 'range':
            nairu_low, nairu_high = benchmark['range']
            if unemployment < nairu_low:
                distance = nairu_low - unemployment
                unemployment_score = min(1000.0, 50.0 + distance * 15.0)
            elif unemployment > nairu_high:
                distance = unemployment - nairu_high
                unemployment_score = max(-1000.0, 50.0 - distance * 15.0)
            else:
                unemployment_score = 50.0
        elif benchmark['type'] == 'point':
            nairu_value = benchmark['value']
            if unemployment < nairu_value:
                distance = nairu_value - unemployment
                unemployment_score = min(1000.0, 50.0 + distance * 15.0)
            elif unemployment > nairu_value:
                distance = unemployment - nairu_value
                unemployment_score = max(-1000.0, 50.0 - distance * 15.0)
            else:
                unemployment_score = 50.0
        else:
            unemployment_score = 50.0
    overall = inflation_signal * 0.5 + unemployment_score * 0.3 + growth_score * 0.2
    return {'inflation_score': round(inflation_score, 2), 'core_inflation_score': round(core_inflation_score, 2), 'inflation_signal': round(inflation_signal, 2), 'inflation_divergence': round(inflation_divergence, 2) if inflation_divergence is not None else None, 'unemployment_score': round(unemployment_score, 2), 'growth_score': round(growth_score, 2), 'overall_macro_score': round(overall, 2)}

def build_macro_driver(previous_scores: dict | None, current_scores: dict, reference_delta: float | None=None) -> str:
    """
    Determine which macro component contributed most to the
    change in the macro score.

    The driver is based on the actual weighted score contribution,
    not simply on which raw economic value changed.
    """
    if not previous_scores:
        return 'macro conditions change'
    components = [('inflation_signal', 0.5, 'rising inflation raises tightening expectations, strengthening the outlook', 'cooling inflation reduces tightening expectations, weakening the outlook'), ('unemployment_score', 0.3, 'falling unemployment improves the economic outlook', 'rising unemployment weakens the macro outlook'), ('growth_score', 0.2, 'stronger GDP growth improves the economic outlook', 'slower GDP growth weakens the macro outlook')]
    contributions = []
    net_change = 0.0
    for field, weight, positive_text, negative_text in components:
        old_value = previous_scores.get(field)
        new_value = current_scores.get(field)
        if old_value is None or new_value is None:
            continue
        contribution = (new_value - old_value) * weight
        net_change += contribution
        contributions.append((contribution, positive_text, negative_text))
    if not contributions:
        return 'macro conditions change'
    reference_sign = reference_delta if reference_delta is not None else net_change
    same_direction = [c for c in contributions if reference_sign >= 0 and c[0] >= 0 or (reference_sign < 0 and c[0] < 0)]
    if not same_direction:
        return 'macro conditions change'
    strongest_contribution, positive_text, negative_text = max(same_direction, key=lambda c: abs(c[0]))
    return positive_text if strongest_contribution >= 0 else negative_text
