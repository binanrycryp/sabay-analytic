"""Explicit engine registration. Import order is the catalog order."""

from __future__ import annotations

from app.engines.analyzers.bbma import BBMAEngine
from app.engines.analyzers.harmonic import HarmonicEngine
from app.engines.analyzers.ichimoku import IchimokuEngine
from app.engines.analyzers.ict import ICTEngine
from app.engines.analyzers.levels import LevelsEngine
from app.engines.analyzers.mtf import CorrelationEngine, MultiTimeframeEngine
from app.engines.analyzers.orderflow import OrderFlowEngine
from app.engines.analyzers.pivots import LevelsPivotsEngine
from app.engines.analyzers.price_action import PriceActionEngine
from app.engines.analyzers.profile import VolumeProfileEngine
from app.engines.analyzers.regime import RegimeEngine
from app.engines.analyzers.smc import SMCEngine
from app.engines.analyzers.snr import SNRConfluenceEngine
from app.engines.analyzers.structure import MarketStructureEngine
from app.engines.analyzers.technical import (
    MomentumEngine,
    MovingAverageEngine,
    TrendEngine,
    VolatilityEngine,
    VolumeEngine,
)
from app.engines.analyzers.wyckoff import WyckoffEngine
from app.engines.registry import registry
from app.engines.risk import RiskEngine

ENGINE_CLASSES = (
    MovingAverageEngine,
    MomentumEngine,
    VolatilityEngine,
    TrendEngine,
    VolumeEngine,
    PriceActionEngine,
    MarketStructureEngine,
    ICTEngine,
    SMCEngine,
    LevelsEngine,
    LevelsPivotsEngine,
    SNRConfluenceEngine,
    VolumeProfileEngine,
    OrderFlowEngine,
    WyckoffEngine,
    IchimokuEngine,
    HarmonicEngine,
    BBMAEngine,
    RegimeEngine,
    MultiTimeframeEngine,
    CorrelationEngine,
    RiskEngine,
)


def build_registry() -> None:
    for engine_cls in ENGINE_CLASSES:
        if engine_cls.id not in registry:
            registry.register(engine_cls)


build_registry()

ENGINE_REGISTRY = registry
