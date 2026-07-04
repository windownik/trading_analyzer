"""Анализ размера свечей и поиск зон проторговки."""

from __future__ import annotations

import logging

import pandas as pd

from config import ZoneAnalysisConfig
from data_fetcher import candles_to_dataframe
from models import Candle, CandleSizeAnalysis, TradingZone

logger = logging.getLogger(__name__)


def analyze_candle_sizes(
    candles: list[Candle],
    zone_config: ZoneAnalysisConfig,
) -> CandleSizeAnalysis:
    """
    Для каждой свечи посчитать размер (high − low) и найти зоны проторговки.

    Сначала подтверждаем минимум N свечей в зоне, затем расширяем до выхода
    за ±extension_ratio. На график попадают только зоны длиннее N свечей.
    """
    if not candles:
        raise ValueError("Список свечей пуст.")

    df = candles_to_dataframe(candles)
    df = add_candle_size(df)
    df = add_candle_size_ma(df, period=zone_config.ma_period)
    df, trading_zones = find_trading_zones(
        df,
        look_ahead=zone_config.look_ahead_candles,
        extension_ratio=zone_config.zone_extension_ratio,
        ma_filter_ratio=zone_config.ma_size_filter_ratio,
    )

    logger.info(
        "Размер свечей: %d всего, средний %.4f USDT",
        len(df),
        df["candle_size"].mean(),
    )
    logger.info(
        "Зоны проторговки: найдено %d зон (%d свечей)",
        len(trading_zones),
        int(df["in_trading_zone"].sum()),
    )

    return CandleSizeAnalysis(
        candles_df=df,
        trading_zones=trading_zones,
    )


def add_candle_size(df: pd.DataFrame) -> pd.DataFrame:
    """Размер свечи = high − low."""
    result = df.copy()
    result["candle_size"] = result["high"] - result["low"]
    result["body_size"] = (result["open"] - result["close"]).abs()
    return result


def add_candle_size_ma(df: pd.DataFrame, period: int) -> pd.DataFrame:
    """Скользящее среднее размера свечи за `period` баров."""
    result = df.copy()
    result["candle_size_ma"] = (
        result["candle_size"]
        .rolling(window=period, min_periods=period)
        .mean()
    )
    return result


def extended_zone(
    high: float,
    low: float,
    extension_ratio: float,
) -> tuple[float, float]:
    """Расширенная зона: high/low ± extension_ratio × размер свечи."""
    candle_size = high - low
    zone_high = high + extension_ratio * candle_size
    zone_low = low - extension_ratio * candle_size
    return zone_high, zone_low


def _candle_inside_zone(
    row: pd.Series,
    zone_high: float,
    zone_low: float,
) -> bool:
    return row["high"] <= zone_high and row["low"] >= zone_low


def find_trading_zones(
    df: pd.DataFrame,
    look_ahead: int,
    extension_ratio: float,
    ma_filter_ratio: float = 1.2,
) -> tuple[pd.DataFrame, list[TradingZone]]:
    """
    Найти зоны проторговки, двигаясь по графику слева направо.

    1. Опорная свеча (фильтр MA: размер ≤ ma_filter_ratio × MA).
    2. Следующие `look_ahead` свечей должны быть в расширенной зоне опорной.
    3. Расширяем зону дальше, пока свечи остаются внутри ±extension_ratio.
    4. Если длина зоны > look_ahead — помечаем зелёным и переходим после неё.
    """
    if look_ahead < 1:
        raise ValueError("look_ahead должен быть >= 1.")

    result = df.copy()
    result["in_trading_zone"] = False
    zone_col = result.columns.get_loc("in_trading_zone")

    zones: list[TradingZone] = []
    i = 0
    n = len(result)

    while i <= n - look_ahead - 1:
        anchor = result.iloc[i]
        ma = anchor["candle_size_ma"]
        if pd.isna(ma) or anchor["candle_size"] > ma * ma_filter_ratio:
            i += 1
            continue

        zone_high, zone_low = extended_zone(
            anchor["high"],
            anchor["low"],
            extension_ratio,
        )

        confirmed = True
        for j in range(i + 1, i + 1 + look_ahead):
            if not _candle_inside_zone(result.iloc[j], zone_high, zone_low):
                confirmed = False
                break

        if not confirmed:
            i += 1
            continue

        end_index = i + look_ahead
        j = end_index + 1
        while j < n and _candle_inside_zone(result.iloc[j], zone_high, zone_low):
            end_index = j
            j += 1

        zone_length = end_index - i + 1
        if zone_length <= look_ahead:
            i += 1
            continue

        for idx in range(i, end_index + 1):
            result.iat[idx, zone_col] = True

        zone = TradingZone(
            start_index=i,
            end_index=end_index,
            start_time=anchor["timestamp"],
            end_time=result.iloc[end_index]["timestamp"],
            zone_high=zone_high,
            zone_low=zone_low,
        )
        zones.append(zone)

        print(
            f"Зона проторговки найдена: "
            f"{zone.start_time} — {zone.end_time} "
            f"({zone_length} свечей, {i + 1}–{end_index + 1}, "
            f"зона {zone_low:.4f}–{zone_high:.4f} USDT)",
            flush=True,
        )

        i = end_index + 1

    return result, zones
