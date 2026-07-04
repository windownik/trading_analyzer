"""Структуры данных — только хранение, без логики."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

import pandas as pd


@dataclass(frozen=True)
class Candle:
    """Одна свеча OHLCV."""

    timestamp: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float


@dataclass
class TradingZone:
    """Найденная зона проторговки."""

    start_index: int
    end_index: int
    start_time: datetime
    end_time: datetime
    zone_high: float
    zone_low: float


@dataclass
class CandleSizeAnalysis:
    """Результат анализа: размер каждой свечи и найденные зоны проторговки."""

    candles_df: pd.DataFrame
    trading_zones: list[TradingZone]
