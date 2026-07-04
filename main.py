"""Точка входа: загрузить свечи → найти зоны проторговки → построить график."""

from __future__ import annotations

import logging
import sys

from analyser import analyze_candle_sizes
from chart import plot_candle_size_analysis
from config import DEFAULT_CONFIG, AppConfig
from candle_cache import load_candles_with_cache
from data_fetcher import DataFetchError

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)


def print_config(config: AppConfig) -> None:
    print("Анализ зон проторговки", flush=True)
    print(f"  Символ:        {config.exchange.symbol}", flush=True)
    print(f"  Таймфрейм:     {config.exchange.timeframe}", flush=True)
    print(f"  Период:        последние {config.exchange.lookback_days} дней", flush=True)
    cache_status = "вкл." if config.cache.enabled else "выкл."
    print(f"  Кэш свечей:    {cache_status} ({config.cache.cache_dir})", flush=True)
    print(
        f"  Зона:          мин. {config.zone_analysis.look_ahead_candles} св. для старта, "
        f"расширение ±{config.zone_analysis.zone_extension_ratio:.0%}, "
        f"на графике если длина > {config.zone_analysis.look_ahead_candles}",
        flush=True,
    )
    print(
        f"  Фильтр MA:     пропуск опорной, если размер > "
        f"{config.zone_analysis.ma_size_filter_ratio} × MA({config.zone_analysis.ma_period})",
        flush=True,
    )
    print(flush=True)


def print_summary(result) -> None:
    df = result.candles_df

    print(f"Загружено свечей:     {len(df)}", flush=True)
    print(f"Средний размер свечи: {df['candle_size'].mean():.4f} USDT", flush=True)
    print(f"Зон проторговки:      {len(result.trading_zones)}", flush=True)
    print(
        f"Свечей в зонах:       {int(df['in_trading_zone'].sum())}",
        flush=True,
    )
    print(flush=True)


def main() -> int:
    config = DEFAULT_CONFIG
    print_config(config)

    try:
        candles = load_candles_with_cache(
            config.exchange,
            config.cache,
            since=config.since,
        )
    except DataFetchError as exc:
        logger.error("Ошибка загрузки: %s", exc)
        return 1

    try:
        result = analyze_candle_sizes(candles, zone_config=config.zone_analysis)
    except ValueError as exc:
        logger.error("Ошибка анализа: %s", exc)
        return 1

    print_summary(result)

    chart_path = plot_candle_size_analysis(
        df=result.candles_df,
        symbol=config.exchange.symbol,
        chart_config=config.chart,
        zone_config=config.zone_analysis,
    )
    print(f"График сохранён: {chart_path}", flush=True)
    print("Откройте файл в браузере.", flush=True)

    return 0


if __name__ == "__main__":
    sys.exit(main())
