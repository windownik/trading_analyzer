"""Локальный JSON-кэш свечей с догрузкой только недостающих данных."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path

from config import CacheConfig, ExchangeConfig
from data_fetcher import DataFetchError, fetch_candles
from models import Candle

logger = logging.getLogger(__name__)


def load_candles_with_cache(
    exchange_config: ExchangeConfig,
    cache_config: CacheConfig,
    since: datetime,
    until: datetime | None = None,
) -> list[Candle]:
    """
    Загрузить свечи за период, используя локальный кэш.

    При наличии кэша читает сохранённые свечи и запрашивает с биржи только
    недостающий диапазон (в начале, в конце или полностью при первом запуске).
    """
    if until is None:
        until = datetime.now(timezone.utc)

    if not cache_config.enabled:
        return fetch_candles(exchange_config, since=since, until=until)

    cache_path = _cache_path(exchange_config, cache_config.cache_dir)
    cached = _load_from_cache(cache_path, exchange_config)

    if cached is None:
        logger.info("Кэш не найден, полная загрузка с биржи.")
        candles = fetch_candles(exchange_config, since=since, until=until)
        _save_to_cache(cache_path, exchange_config, candles)
        return candles

    logger.info("Из кэша загружено %d свечей (%s).", len(cached), cache_path.name)

    gaps = _find_gaps(cached, since, until)
    if not gaps:
        logger.info("Кэш актуален, запросы к бирже не нужны.")
    else:
        for gap_since, gap_until in gaps:
            logger.info(
                "Догрузка с биржи: %s — %s",
                gap_since.isoformat(),
                gap_until.isoformat(),
            )
            fetched = fetch_candles(
                exchange_config,
                since=gap_since,
                until=gap_until,
                allow_empty=True,
            )
            cached = _merge_candles(cached, fetched)

        _save_to_cache(cache_path, exchange_config, cached)
        logger.info("Кэш обновлён: %d свечей.", len(cached))

    result = _filter_period(cached, since, until)
    if not result:
        raise DataFetchError(
            f"Нет свечей для {exchange_config.symbol} за период "
            f"{since.isoformat()} — {until.isoformat()}."
        )
    return result


def _cache_path(config: ExchangeConfig, cache_dir: str) -> Path:
    safe_symbol = config.symbol.replace("/", "_")
    return Path(cache_dir) / f"{safe_symbol}_{config.timeframe}.json"


def _load_from_cache(path: Path, config: ExchangeConfig) -> list[Candle] | None:
    if not path.is_file():
        return None

    try:
        with path.open(encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Не удалось прочитать кэш %s: %s", path, exc)
        return None

    if data.get("symbol") != config.symbol or data.get("timeframe") != config.timeframe:
        logger.warning(
            "Кэш %s не совпадает с конфигом (%s %s), игнорируем.",
            path.name,
            config.symbol,
            config.timeframe,
        )
        return None

    candles: list[Candle] = []
    for item in data.get("candles", []):
        ts = datetime.fromisoformat(item["timestamp"])
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=timezone.utc)
        candles.append(
            Candle(
                timestamp=ts,
                open=float(item["open"]),
                high=float(item["high"]),
                low=float(item["low"]),
                close=float(item["close"]),
                volume=float(item["volume"]),
            )
        )

    return _merge_candles(candles, [])


def _save_to_cache(path: Path, config: ExchangeConfig, candles: list[Candle]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)

    payload = {
        "exchange_id": config.exchange_id,
        "symbol": config.symbol,
        "timeframe": config.timeframe,
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "candles": [
            {
                "timestamp": c.timestamp.isoformat(),
                "open": c.open,
                "high": c.high,
                "low": c.low,
                "close": c.close,
                "volume": c.volume,
            }
            for c in candles
        ],
    }

    with path.open("w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)


def _find_gaps(
    cached: list[Candle],
    since: datetime,
    until: datetime,
) -> list[tuple[datetime, datetime]]:
    """Найти интервалы, которые нужно догрузить с биржи."""
    if not cached:
        return [(since, until)]

    first = cached[0].timestamp
    last = cached[-1].timestamp
    gaps: list[tuple[datetime, datetime]] = []

    if since < first:
        gaps.append((since, first))

    if last < until:
        gaps.append((last, until))

    return gaps


def _merge_candles(existing: list[Candle], new: list[Candle]) -> list[Candle]:
    """Объединить списки свечей, убрать дубликаты (новые данные приоритетнее)."""
    by_ts: dict[datetime, Candle] = {c.timestamp: c for c in existing}
    for candle in new:
        by_ts[candle.timestamp] = candle
    return sorted(by_ts.values(), key=lambda c: c.timestamp)


def _filter_period(candles: list[Candle], since: datetime, until: datetime) -> list[Candle]:
    """Оставить свечи в запрошенном диапазоне [since, until)."""
    return [c for c in candles if since <= c.timestamp < until]
