"""Конфигурация проекта анализа зон проторговки SOL/USDT."""

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone


@dataclass(frozen=True)
class ExchangeConfig:
    """Настройки биржи и загрузки данных."""

    exchange_id: str = "binance"
    symbol: str = "SOL/USDT"
    timeframe: str = "5m"
    candle_limit: int = 1000
    request_delay_ms: int = 200
    lookback_days: int = 30


@dataclass(frozen=True)
class ZoneAnalysisConfig:
    """Поиск зон проторговки с расширением по длительности."""

    # Минимум следующих свечей для подтверждения; зона на графике только если длина > этого числа
    look_ahead_candles: int = 5
    # Расширение зоны: 50% размера свечи вверх и вниз от high/low
    zone_extension_ratio: float = 0.5
    # MA размера свечи — период и порог для опорной свечи
    ma_period: int = 20
    # Пропускать опорную, если размер > ma_size_filter_ratio × MA (1.2 = на 20% выше среднего)
    ma_size_filter_ratio: float = 1.2


@dataclass(frozen=True)
class CacheConfig:
    """Локальный JSON-кэш свечей."""

    enabled: bool = True
    cache_dir: str = "cache/candles"


@dataclass(frozen=True)
class ChartConfig:
    """Настройки графика."""

    output_file: str = "output/candle_size_analysis.html"
    height: int = 1150
    # Сколько свечей показать при открытии (288 = 1 день на 5m)
    initial_visible_candles: int = 288
    line_width: float = 2.0
    marker_size: float = 6.0
    bar_opacity: float = 0.7


@dataclass
class AppConfig:
    """Корневой конфиг приложения."""

    exchange: ExchangeConfig = field(default_factory=ExchangeConfig)
    cache: CacheConfig = field(default_factory=CacheConfig)
    zone_analysis: ZoneAnalysisConfig = field(default_factory=ZoneAnalysisConfig)
    chart: ChartConfig = field(default_factory=ChartConfig)

    @property
    def since(self) -> datetime:
        return datetime.now(timezone.utc) - timedelta(days=self.exchange.lookback_days)


DEFAULT_CONFIG = AppConfig()
