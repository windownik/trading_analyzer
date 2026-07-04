"""Загрузка свечей с Binance через ccxt."""

from __future__ import annotations

import logging
import time
from datetime import datetime, timezone

import ccxt
import pandas as pd
from ccxt.base.errors import ExchangeError, NetworkError, RequestTimeout

from config import ExchangeConfig
from models import Candle

logger = logging.getLogger(__name__)

OHLCV_COLUMNS = ["timestamp", "open", "high", "low", "close", "volume"]


class DataFetchError(Exception):
    """Ошибка при загрузке данных с биржи."""


def fetch_candles(
    config: ExchangeConfig,
    since: datetime,
    until: datetime | None = None,
    *,
    allow_empty: bool = False,
) -> list[Candle]:
    """
    Загрузить свечи за период с Binance.

    Args:
        config: настройки биржи (символ, таймфрейм, лимиты).
        since:  начало периода (UTC).
        until:  конец периода (UTC); по умолчанию — сейчас.
        allow_empty: не бросать ошибку, если свечей нет (для догрузки в кэш).

    Returns:
        Список свечей Candle, отсортированный по времени.

    Raises:
        DataFetchError: нет связи с API или пустой ответ.
    """
    if until is None:
        until = datetime.now(timezone.utc)

    since_ms = int(since.timestamp() * 1000)
    until_ms = int(until.timestamp() * 1000)

    if since_ms >= until_ms:
        raise DataFetchError("Начало периода должно быть раньше конца.")

    exchange = _create_exchange(config.exchange_id)
    raw_candles: list[list[float]] = []
    cursor_ms = since_ms

    logger.info(
        "Загрузка %s %s с %s по %s",
        config.symbol,
        config.timeframe,
        since.isoformat(),
        until.isoformat(),
    )

    try:
        while cursor_ms < until_ms:
            batch = exchange.fetch_ohlcv(
                symbol=config.symbol,
                timeframe=config.timeframe,
                since=cursor_ms,
                limit=config.candle_limit,
            )
            if not batch:
                break

            batch = [c for c in batch if c[0] < until_ms]
            if not batch:
                break

            raw_candles.extend(batch)

            last_ts = batch[-1][0]
            if last_ts <= cursor_ms:
                break

            cursor_ms = last_ts + 1
            time.sleep(config.request_delay_ms / 1000)

    except (NetworkError, RequestTimeout) as exc:
        raise DataFetchError(f"Нет связи с API {config.exchange_id}: {exc}") from exc
    except ExchangeError as exc:
        raise DataFetchError(f"Ошибка биржи {config.exchange_id}: {exc}") from exc
    except ccxt.BaseError as exc:
        raise DataFetchError(f"Ошибка ccxt: {exc}") from exc

    if not raw_candles:
        if allow_empty:
            logger.info("Нет новых свечей за указанный интервал.")
            return []
        raise DataFetchError(
            f"Не получено ни одной свечи для {config.symbol} за указанный период."
        )

    df = pd.DataFrame(raw_candles, columns=OHLCV_COLUMNS)
    df["timestamp"] = pd.to_datetime(df["timestamp"], unit="ms", utc=True)
    df = df.drop_duplicates(subset=["timestamp"]).sort_values("timestamp")
    df = df.reset_index(drop=True)

    candles = _dataframe_to_candles(df)
    logger.info("Загружено %d свечей.", len(candles))
    return candles


def candles_to_dataframe(candles: list[Candle]) -> pd.DataFrame:
    """Преобразовать список свечей в таблицу pandas."""
    if not candles:
        return pd.DataFrame(columns=OHLCV_COLUMNS)

    return pd.DataFrame(
        [
            {
                "timestamp": c.timestamp,
                "open": c.open,
                "high": c.high,
                "low": c.low,
                "close": c.close,
                "volume": c.volume,
            }
            for c in candles
        ]
    )


def _create_exchange(exchange_id: str) -> ccxt.Exchange:
    """Создать клиент ccxt для указанной биржи."""
    exchange_class = getattr(ccxt, exchange_id)
    return exchange_class({"enableRateLimit": True, "options": {"defaultType": "spot"}})


def _dataframe_to_candles(df: pd.DataFrame) -> list[Candle]:
    """Преобразовать таблицу OHLCV в список Candle."""
    candles: list[Candle] = []
    for row in df.itertuples(index=False):
        candles.append(
            Candle(
                timestamp=row.timestamp.to_pydatetime(),
                open=float(row.open),
                high=float(row.high),
                low=float(row.low),
                close=float(row.close),
                volume=float(row.volume),
            )
        )
    return candles
