"""The engine↔strategy contract.

The catalogue is only worth reading if a row marked runnable can actually run. That
means every strategy names a detector that is **registered in the engine library**,
that engine has a directional adapter, and no adapter points at an engine that no
longer exists. These tests make that a merge gate instead of a convention.
"""

from __future__ import annotations

import pytest

from app.engines.bootstrap import ENGINE_REGISTRY
from app.engines.strategies import contract
from app.engines.strategies.catalog import all_strategies, get_strategy
from app.engines.strategies.detection import EXTRACTORS


def test_the_contract_has_no_blocking_gaps():
    contract.ensure_contract()
    summary = contract.summary()
    assert summary["ok"] is True
    assert summary["blocking_gaps"] == {}


def test_every_detector_is_a_registered_engine():
    registered = set(ENGINE_REGISTRY.ids())
    used = {item.detector for item in all_strategies() if item.detector}
    assert used <= registered, sorted(used - registered)


def test_every_detector_engine_has_an_adapter():
    missing = set(contract.detector_engines()) - set(EXTRACTORS)
    assert not missing, f"engines with no directional adapter: {sorted(missing)}"


def test_no_adapter_points_at_a_missing_engine():
    registered = set(ENGINE_REGISTRY.ids())
    assert set(EXTRACTORS) <= registered, sorted(set(EXTRACTORS) - registered)


def test_every_detector_engine_is_used_by_the_catalogue():
    """An engine nothing points at is either a missing row or a mislabelled engine."""
    unused = set(contract.detector_engines()) - {item.detector for item in all_strategies() if item.detector}
    assert not unused, f"detector engines with no strategy: {sorted(unused)}"


def test_a_runnable_candle_strategy_always_has_a_detector():
    broken = contract.gaps()["runnable_without_detector"]
    assert not broken, broken


def test_external_data_strategies_are_context_not_detectors():
    """Macro/sentiment/funding reads cannot be candle detectors; they are classified."""
    macro = get_strategy("macro.cpi")
    assert macro is not None
    assert macro.detector is None
    assert contract.is_context(macro) is True
    assert "macro.cpi" not in contract.gaps()["runnable_without_detector"]


def test_bbma_engine_is_wired_to_its_strategy():
    """The one engine the catalogue did not use now has an explicit row."""
    bbma = get_strategy("ind.bbma_reentry")
    assert bbma is not None
    assert bbma.detector == "bbma.setups"
    assert bbma.status == "IMPLEMENTED"
    assert "ind.bbma_reentry" in contract.detector_strategies("bbma.setups")


def test_the_coverage_endpoint_reports_the_contract():
    from app.api.strategies import catalog_coverage

    data = catalog_coverage()["data"]
    assert data["complete"] is True
    assert data["engine_contract"]["ok"] is True
    assert data["engine_contract"]["engines"] == len(ENGINE_REGISTRY.ids())


@pytest.mark.parametrize("engine_id", sorted(EXTRACTORS))
def test_each_adapter_returns_a_direction_and_never_raises(engine_id):
    """An adapter reads published fields; an empty result must answer NEUTRAL."""
    direction, note = EXTRACTORS[engine_id]({})
    assert direction in {"BULLISH", "BEARISH", "NEUTRAL"}
    assert note is None or isinstance(note, str)
