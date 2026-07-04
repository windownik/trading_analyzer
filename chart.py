"""Графики Plotly для анализа размера свечей."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from config import ChartConfig, ZoneAnalysisConfig

CHART_DIV_ID = "main-chart"

# Цвета столбцов индикатора
_ZONE_BAR_COLOR = "#00FF57"       # ярко-зелёный — зона проторговки
_NORMAL_BAR_COLOR = "rgba(140, 140, 140, 0.35)"  # приглушённый серый — остальное

# Начальное разделение панелей (paper coordinates, 0=низ 1=верх)
_DEFAULT_SPLIT_TOP = 0.62      # граница свечи | индикатор
_DEFAULT_SPLIT_BOTTOM = 0.32     # граница индикатор | объём
_SPLIT_GAP = 0.008
_SLIDER_BOTTOM = 0.06
_TOP_DOMAIN_HI = 0.97
_INDICATOR_Y_SCALE = 1.1  # верх шкалы = max(видимые столбцы) × 1.1
_VOLUME_MA_PERIOD = 20
_VOLUME_MA_COLOR = "#FF9800"
_CLOSE_MA_PERIOD = 20
_CLOSE_MA_COLOR = "#AB47BC"


def plot_candle_size_analysis(
    df: pd.DataFrame,
    symbol: str,
    chart_config: ChartConfig,
    zone_config: ZoneAnalysisConfig | None = None,
) -> str:
    """Интерактивный график: свечи + индикатор с перетаскиваемой границей."""
    output_path = Path(chart_config.output_file)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    if zone_config is None:
        zone_config = ZoneAnalysisConfig()

    visible = min(chart_config.initial_visible_candles, len(df))
    x_start = df["timestamp"].iloc[-visible]
    x_end = df["timestamp"].iloc[-1]
    initial_y_range = _calc_y_range(df, x_start, x_end)
    initial_indicator_y_range = _calc_indicator_y_range(
        df, x_start, x_end, scale=_INDICATOR_Y_SCALE
    )
    close_ma = (
        df["close"]
        .rolling(window=_CLOSE_MA_PERIOD, min_periods=_CLOSE_MA_PERIOD)
        .mean()
    )
    volume_ma = (
        df["volume"]
        .rolling(window=_VOLUME_MA_PERIOD, min_periods=_VOLUME_MA_PERIOD)
        .mean()
    )
    initial_volume_y_range = _calc_volume_y_range(
        df, x_start, x_end, scale=_INDICATOR_Y_SCALE, ma_period=_VOLUME_MA_PERIOD
    )
    base_asset = symbol.split("/")[0] if "/" in symbol else symbol

    zone_label_suffix = (
        f"Зона: от {zone_config.look_ahead_candles} св. · "
        f"±{zone_config.zone_extension_ratio:.0%} · "
        f"MA ≤{zone_config.ma_size_filter_ratio}×"
    )
    indicator_label_full = f"Размер свечи (high−low)<br>{zone_label_suffix}"
    indicator_label_body = f"Размер тела (|open−close|)<br>{zone_label_suffix}"

    if "body_size" not in df.columns:
        df = df.copy()
        df["body_size"] = (df["open"] - df["close"]).abs()
    candle_size_values = df["candle_size"].tolist()
    body_size_values = df["body_size"].tolist()

    fig = make_subplots(
        rows=3,
        cols=1,
        shared_xaxes=True,
        row_heights=[0.45, 0.30, 0.25],
        vertical_spacing=0.01,
    )

    fig.add_trace(
        go.Candlestick(
            x=df["timestamp"],
            open=df["open"],
            high=df["high"],
            low=df["low"],
            close=df["close"],
            name="Свечи",
            increasing={"line": {"color": "#26A69A"}, "fillcolor": "#26A69A"},
            decreasing={"line": {"color": "#EF5350"}, "fillcolor": "#EF5350"},
        ),
        row=1,
        col=1,
    )
    fig.add_trace(
        go.Scatter(
            x=df["timestamp"],
            y=close_ma,
            name=f"SMA {_CLOSE_MA_PERIOD}",
            mode="lines",
            line={"color": _CLOSE_MA_COLOR, "width": 1.5},
        ),
        row=1,
        col=1,
    )

    bar_colors = [
        _ZONE_BAR_COLOR if in_zone else _NORMAL_BAR_COLOR
        for in_zone in df["in_trading_zone"]
    ]
    fig.add_trace(
        go.Bar(
            x=df["timestamp"],
            y=df["candle_size"],
            name="Размер свечи",
            marker={"color": bar_colors, "line": {"width": 0}},
            opacity=1.0,
        ),
        row=2,
        col=1,
    )

    volume_colors = [
        "#26A69A" if close >= open_ else "#EF5350"
        for open_, close in zip(df["open"], df["close"], strict=True)
    ]
    fig.add_trace(
        go.Bar(
            x=df["timestamp"],
            y=df["volume"],
            name="Объём",
            marker={"color": volume_colors, "line": {"width": 0}},
            opacity=1.0,
        ),
        row=3,
        col=1,
    )
    fig.add_trace(
        go.Scatter(
            x=df["timestamp"],
            y=volume_ma,
            name=f"MA {_VOLUME_MA_PERIOD}",
            mode="lines",
            line={"color": _VOLUME_MA_COLOR, "width": 1.5},
        ),
        row=3,
        col=1,
    )

    range_buttons = [
        dict(count=1, label="1д", step="day", stepmode="backward"),
        dict(count=3, label="3д", step="day", stepmode="backward"),
        dict(count=7, label="7д", step="day", stepmode="backward"),
        dict(count=30, label="30д", step="day", stepmode="backward"),
        dict(step="all", label="Всё"),
    ]

    split_top_lo = _DEFAULT_SPLIT_TOP + _SPLIT_GAP
    split_top_hi = _DEFAULT_SPLIT_TOP - _SPLIT_GAP
    split_bottom_lo = _DEFAULT_SPLIT_BOTTOM + _SPLIT_GAP
    split_bottom_hi = _DEFAULT_SPLIT_BOTTOM - _SPLIT_GAP

    fig.update_xaxes(
        title_text="Время (UTC)",
        range=[x_start, x_end],
        rangeslider={"visible": True, "thickness": 0.06},
        rangeselector={"buttons": range_buttons, "x": 0, "y": 1.02, "xanchor": "left"},
        type="date",
        showspikes=False,
        row=3,
        col=1,
    )
    for row in (1, 2):
        fig.update_xaxes(
            range=[x_start, x_end],
            rangeslider_visible=False,
            showspikes=False,
            showticklabels=False,
            row=row,
            col=1,
        )

    fig.update_yaxes(
        title_text="Цена USDT",
        range=initial_y_range,
        showspikes=False,
        domain=[split_top_lo, _TOP_DOMAIN_HI],
        row=1,
        col=1,
    )
    fig.update_yaxes(
        title_text="",
        showspikes=False,
        domain=[split_bottom_lo, split_top_hi],
        range=initial_indicator_y_range,
        autorange=False,
        row=2,
        col=1,
    )
    fig.update_yaxes(
        title_text="",
        showspikes=False,
        domain=[_SLIDER_BOTTOM, split_bottom_hi],
        range=initial_volume_y_range,
        autorange=False,
        row=3,
        col=1,
    )

    # Подписи внутри панелей (левый верхний угол каждой)
    fig.add_annotation(
        text=f"<b>{symbol}</b>",
        xref="x domain",
        yref="y domain",
        x=0.01,
        y=0.98,
        xanchor="left",
        yanchor="top",
        showarrow=False,
        font={"size": 12, "color": "#333"},
        bgcolor="rgba(255,255,255,0.85)",
        bordercolor="#ddd",
        borderwidth=1,
        borderpad=4,
    )
    fig.add_annotation(
        text=indicator_label_full,
        xref="x2 domain",
        yref="y2 domain",
        x=0.01,
        y=0.96,
        xanchor="left",
        yanchor="top",
        showarrow=False,
        font={"size": 11, "color": "#333"},
        bgcolor="rgba(255,255,255,0.85)",
        bordercolor="#ddd",
        borderwidth=1,
        borderpad=4,
        align="left",
    )
    fig.add_annotation(
        text=f"Объём ({base_asset})",
        xref="x3 domain",
        yref="y3 domain",
        x=0.01,
        y=0.96,
        xanchor="left",
        yanchor="top",
        showarrow=False,
        font={"size": 11, "color": "#333"},
        bgcolor="rgba(255,255,255,0.85)",
        bordercolor="#ddd",
        borderwidth=1,
        borderpad=4,
        align="left",
    )

    fig.update_layout(
        title={
            "text": (
                f"Анализ проторговок — {symbol}<br>"
                f"<sup>Перетащите границы между панелями | "
                f"Цена: +/− справа | Время: слайдер внизу</sup>"
            ),
            "x": 0.5,
        },
        height=chart_config.height,
        showlegend=False,
        barmode="overlay",
        hovermode="x unified",
        hoverlabel={
            "bgcolor": "rgba(0,0,0,0)",
            "bordercolor": "rgba(0,0,0,0)",
            "font": {"size": 1, "color": "rgba(0,0,0,0)"},
        },
        dragmode="pan",
        margin={"l": 60, "r": 80, "t": 90, "b": 50},
    )

    plotly_config = {
        "scrollZoom": True,
        "displayModeBar": True,
        "displaylogo": False,
    }

    html = fig.to_html(
        full_html=True,
        include_plotlyjs=True,
        config=plotly_config,
        div_id=CHART_DIV_ID,
    )
    html = _inject_custom_js(
        html,
        initial_y_range,
        initial_indicator_y_range,
        initial_volume_y_range,
        _DEFAULT_SPLIT_TOP,
        _DEFAULT_SPLIT_BOTTOM,
        _INDICATOR_Y_SCALE,
        base_asset,
        candle_size_values=candle_size_values,
        body_size_values=body_size_values,
        indicator_label_full=indicator_label_full,
        indicator_label_body=indicator_label_body,
    )
    output_path.write_text(html, encoding="utf-8")
    return str(output_path)


def _calc_y_range(
    df: pd.DataFrame,
    x_start: pd.Timestamp,
    x_end: pd.Timestamp,
    padding_ratio: float = 0.08,
) -> list[float]:
    window = df[(df["timestamp"] >= x_start) & (df["timestamp"] <= x_end)]
    y_min = float(window["low"].min())
    y_max = float(window["high"].max())
    padding = (y_max - y_min) * padding_ratio
    return [y_min - padding, y_max + padding]


def _calc_indicator_y_range(
    df: pd.DataFrame,
    x_start: pd.Timestamp,
    x_end: pd.Timestamp,
    scale: float = 1.1,
) -> list[float]:
    """Шкала индикатора: от 0 до scale × max(размер свечи) в видимом окне."""
    window = df[(df["timestamp"] >= x_start) & (df["timestamp"] <= x_end)]
    if window.empty:
        return [0.0, 1.0]
    max_size = float(window["candle_size"].max())
    if max_size <= 0:
        max_size = 0.001
    return [0.0, max_size * scale]


def _calc_volume_y_range(
    df: pd.DataFrame,
    x_start: pd.Timestamp,
    x_end: pd.Timestamp,
    scale: float = 1.1,
    ma_period: int | None = None,
) -> list[float]:
    """Шкала объёма: от 0 до scale × max(volume, MA) в видимом окне."""
    window = df[(df["timestamp"] >= x_start) & (df["timestamp"] <= x_end)]
    if window.empty:
        return [0.0, 1.0]
    max_volume = float(window["volume"].max())
    if ma_period:
        ma_max = window["volume"].rolling(
            window=ma_period, min_periods=1
        ).mean().max()
        if pd.notna(ma_max):
            max_volume = max(max_volume, float(ma_max))
    if max_volume <= 0:
        max_volume = 0.001
    return [0.0, max_volume * scale]


def _inject_custom_js(
    html: str,
    initial_y_range: list[float],
    initial_indicator_y_range: list[float],
    initial_volume_y_range: list[float],
    initial_split_top: float,
    initial_split_bottom: float,
    indicator_y_scale: float,
    base_asset: str,
    *,
    candle_size_values: list[float],
    body_size_values: list[float],
    indicator_label_full: str,
    indicator_label_body: str,
) -> str:
    y_range_json = json.dumps(initial_y_range)
    indicator_y_json = json.dumps(initial_indicator_y_range)
    volume_y_json = json.dumps(initial_volume_y_range)
    split_top_json = json.dumps(initial_split_top)
    split_bottom_json = json.dumps(initial_split_bottom)
    scale_json = json.dumps(indicator_y_scale)
    base_asset_json = json.dumps(base_asset)
    candle_size_json = json.dumps(candle_size_values)
    body_size_json = json.dumps(body_size_values)
    label_full_json = json.dumps(indicator_label_full)
    label_body_json = json.dumps(indicator_label_body)

    style = """
<style>
  .js-plotly-plot .hoverlayer,
  .js-plotly-plot .hoverlayer .hovertext {
    visibility: hidden !important;
    pointer-events: none !important;
  }

  .chart-wrapper {
    position: relative;
    width: 100%;
  }

  .chart-splitter {
    position: absolute;
    left: 58px;
    right: 78px;
    height: 10px;
    margin-top: -5px;
    cursor: row-resize;
    z-index: 200;
    background: transparent;
  }
  .chart-splitter::after {
    content: "";
    position: absolute;
    left: 0; right: 0; top: 4px;
    height: 2px;
    background: #888;
    border-radius: 2px;
    opacity: 0.55;
    transition: opacity 0.15s, background 0.15s;
  }
  .chart-splitter:hover::after,
  .chart-splitter.dragging::after {
    background: #2196F3;
    opacity: 1;
    height: 3px;
    top: 3px;
  }

  .candle-info-panel {
    position: absolute;
    top: 8px;
    left: 68px;
    z-index: 100;
    background: rgba(255, 255, 255, 0.95);
    border: 1px solid #bbb;
    border-radius: 8px;
    padding: 10px 14px;
    font: 13px/1.55 Menlo, Consolas, monospace;
    min-width: 210px;
    box-shadow: 0 2px 12px rgba(0, 0, 0, 0.15);
    pointer-events: none;
  }
  .candle-info-panel .label { color: #666; }
  .candle-info-panel .value { color: #111; font-weight: 600; }
  .candle-info-panel .sep { border-top: 1px solid #ddd; margin: 6px 0; }
  .candle-info-panel .placeholder { color: #999; font-style: italic; }

  .y-scale-panel {
    position: fixed;
    right: 16px;
    top: 50%;
    transform: translateY(-50%);
    z-index: 9999;
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 10px;
    padding: 12px 8px;
    background: rgba(255, 255, 255, 0.92);
    border: 1px solid #ccc;
    border-radius: 10px;
    box-shadow: 0 2px 8px rgba(0, 0, 0, 0.12);
    user-select: none;
  }
  .y-scale-panel label {
    font: 11px/1.2 Arial, sans-serif;
    color: #555;
    writing-mode: vertical-rl;
    transform: rotate(180deg);
  }
  .y-scale-btn {
    width: 36px; height: 36px;
    font-size: 22px; font-weight: bold; line-height: 1;
    border: 1px solid #bbb; border-radius: 6px;
    background: #f5f5f5; cursor: pointer; color: #333;
  }
  .y-scale-btn:hover { background: #e8e8e8; }
  #y-zoom-slider {
    writing-mode: vertical-lr; direction: rtl;
    width: 28px; height: 220px; cursor: pointer;
    accent-color: #2196F3;
  }

  .size-mode-panel {
    position: absolute;
    z-index: 150;
    display: flex;
    gap: 4px;
    padding: 4px;
    background: rgba(255, 255, 255, 0.92);
    border: 1px solid #ccc;
    border-radius: 8px;
    box-shadow: 0 2px 8px rgba(0, 0, 0, 0.12);
    user-select: none;
  }
  .size-mode-btn {
    padding: 5px 10px;
    font: 11px/1.2 Arial, sans-serif;
    border: 1px solid #bbb;
    border-radius: 5px;
    background: #f5f5f5;
    cursor: pointer;
    color: #333;
    white-space: nowrap;
  }
  .size-mode-btn:hover { background: #e8e8e8; }
  .size-mode-btn.active {
    background: #2196F3;
    border-color: #1976D2;
    color: #fff;
  }

  .close-ma-panel {
    position: absolute;
    z-index: 150;
    display: flex;
    align-items: center;
    gap: 6px;
    padding: 5px 8px;
    background: rgba(255, 255, 255, 0.92);
    border: 1px solid #ccc;
    border-radius: 8px;
    box-shadow: 0 2px 8px rgba(0, 0, 0, 0.12);
    user-select: none;
    font: 11px/1.2 Arial, sans-serif;
    color: #333;
  }
  .close-ma-panel label {
    white-space: nowrap;
    color: #555;
  }
  .close-ma-panel input {
    width: 52px;
    padding: 4px 6px;
    border: 1px solid #bbb;
    border-radius: 5px;
    font: 11px/1.2 Menlo, Consolas, monospace;
    text-align: center;
  }
  .close-ma-panel input:focus {
    outline: none;
    border-color: #AB47BC;
    box-shadow: 0 0 0 2px rgba(171, 71, 188, 0.2);
  }
</style>
"""

    panel = """
<div id="candle-info-panel" class="candle-info-panel">
  <div id="candle-info-content"><span class="placeholder">Наведите на график</span></div>
</div>
<div class="y-scale-panel" title="Масштаб оси цены">
  <button id="y-zoom-in" class="y-scale-btn" title="Приблизить цену">+</button>
  <input id="y-zoom-slider" type="range" min="1" max="100" value="50">
  <button id="y-zoom-out" class="y-scale-btn" title="Отдалить цену">−</button>
  <button id="y-zoom-reset" class="y-scale-btn" title="Сброс" style="font-size:16px">↺</button>
  <label for="y-zoom-slider">Масштаб</label>
</div>
<div id="size-mode-panel" class="size-mode-panel" title="Режим расчёта размера">
  <button id="size-mode-full" class="size-mode-btn active" data-mode="full">High−Low</button>
  <button id="size-mode-body" class="size-mode-btn" data-mode="body">Тело</button>
</div>
<div id="close-ma-panel" class="close-ma-panel" title="Скользящая средняя по цене закрытия">
  <label for="close-ma-period">SMA close</label>
  <input id="close-ma-period" type="number" min="1" max="500" value="20" step="1">
</div>
"""

    script = f"""
<script>
(function() {{
  const CHART_ID = "{CHART_DIV_ID}";
  const INITIAL_Y = {y_range_json};
  const INITIAL_INDICATOR_Y = {indicator_y_json};
  const INITIAL_VOLUME_Y = {volume_y_json};
  const BASE_ASSET = {base_asset_json};
  const SPLIT = {{
    gap: {_SPLIT_GAP},
    sliderBottom: {_SLIDER_BOTTOM},
    topHi: {_TOP_DOMAIN_HI},
    minPanel: 0.08,
    top: {split_top_json},
    bottom: {split_bottom_json},
  }};
  const INDICATOR_SCALE = {scale_json};
  const CANDLE_SIZE_VALUES = {candle_size_json};
  const BODY_SIZE_VALUES = {body_size_json};
  const INDICATOR_LABEL_FULL = {label_full_json};
  const INDICATOR_LABEL_BODY = {label_body_json};
  const CLOSE_MA_TRACE_IDX = 1;
  const INDICATOR_TRACE_IDX = 2;
  const DEFAULT_CLOSE_MA_PERIOD = {_CLOSE_MA_PERIOD};
  let sizeMode = "full";
  let lastCrosshairX = null;
  let draggingSplit = null;

  function getChart() {{ return document.getElementById(CHART_ID); }}

  function toMs(x) {{
    if (x == null) return NaN;
    if (typeof x === "number") return x;
    const ms = Date.parse(x);
    return isNaN(ms) ? NaN : ms;
  }}

  function getBarTrace(gd, yaxisKey) {{
    if (!gd || !gd.data) return null;
    return gd.data.find((t) => t.type === "bar" && t.yaxis === yaxisKey) || null;
  }}

  function getXRangeMs(gd) {{
    const xr = (gd.layout.xaxis3 && gd.layout.xaxis3.range)
      || (gd.layout.xaxis2 && gd.layout.xaxis2.range)
      || (gd.layout.xaxis && gd.layout.xaxis.range);
    if (!xr || xr.length !== 2) return null;
    const x0 = toMs(xr[0]);
    const x1 = toMs(xr[1]);
    if (isNaN(x0) || isNaN(x1)) return null;
    return [x0, x1];
  }}

  function updateBarYRange(gd, yaxisKey, layoutRangeKey, scale) {{
    if (!gd || !gd.layout) return;
    const bar = getBarTrace(gd, yaxisKey);
    const xr = getXRangeMs(gd);
    if (!bar || !xr) return;

    const [x0, x1] = xr;
    let maxVal = 0;
    for (let i = 0; i < bar.x.length; i++) {{
      const t = toMs(bar.x[i]);
      if (isNaN(t) || t < x0 || t > x1) continue;
      const v = bar.y[i];
      if (typeof v === "number" && isFinite(v)) {{
        maxVal = Math.max(maxVal, v);
      }}
    }}

    if (maxVal <= 0) return;

    const top = maxVal * scale;
    const cur = gd.layout[layoutRangeKey] && gd.layout[layoutRangeKey].range;
    if (cur && cur.length === 2 && Math.abs(cur[1] - top) / top < 0.001) return;

    Plotly.relayout(gd, {{
      [layoutRangeKey + ".range"]: [0, top],
      [layoutRangeKey + ".autorange"]: false,
    }});
  }}

  function updateIndicatorYRange(gd) {{
    updateBarYRange(gd, "y2", "yaxis2", INDICATOR_SCALE);
  }}

  function updateVolumeYRange(gd) {{
    if (!gd || !gd.layout) return;
    const xr = getXRangeMs(gd);
    if (!xr) return;

    const [x0, x1] = xr;
    let maxVal = 0;
    for (const t of gd.data) {{
      if (t.yaxis !== "y3" || (t.type !== "bar" && t.type !== "scatter")) continue;
      for (let i = 0; i < t.x.length; i++) {{
        const time = toMs(t.x[i]);
        if (isNaN(time) || time < x0 || time > x1) continue;
        const v = t.y[i];
        if (typeof v === "number" && isFinite(v)) {{
          maxVal = Math.max(maxVal, v);
        }}
      }}
    }}

    if (maxVal <= 0) return;

    const top = maxVal * INDICATOR_SCALE;
    const cur = gd.layout.yaxis3 && gd.layout.yaxis3.range;
    if (cur && cur.length === 2 && Math.abs(cur[1] - top) / top < 0.001) return;

    Plotly.relayout(gd, {{
      "yaxis3.range": [0, top],
      "yaxis3.autorange": false,
    }});
  }}

  function clampSplits(topSplit, bottomSplit) {{
    const minGap = SPLIT.minPanel + SPLIT.gap * 2;
    bottomSplit = Math.max(
      SPLIT.sliderBottom + SPLIT.minPanel,
      Math.min(bottomSplit, topSplit - minGap)
    );
    topSplit = Math.max(
      bottomSplit + minGap,
      Math.min(topSplit, SPLIT.topHi - SPLIT.minPanel)
    );
    return [topSplit, bottomSplit];
  }}

  function getYDomains(gd) {{
    const l = gd.layout;
    return {{
      top: l.yaxis.domain || [0.5, 1],
      middle: l.yaxis2.domain || [0.25, 0.5],
      bottom: l.yaxis3.domain || [0, 0.25],
    }};
  }}

  function applySplits(topSplit, bottomSplit) {{
    const gd = getChart();
    if (!gd) return;
    [topSplit, bottomSplit] = clampSplits(topSplit, bottomSplit);
    SPLIT.top = topSplit;
    SPLIT.bottom = bottomSplit;
    Plotly.relayout(gd, {{
      "yaxis.domain": [topSplit + SPLIT.gap, SPLIT.topHi],
      "yaxis2.domain": [bottomSplit + SPLIT.gap, topSplit - SPLIT.gap],
      "yaxis3.domain": [SPLIT.sliderBottom, bottomSplit - SPLIT.gap],
    }});
  }}

  function repositionSplitters() {{
    const gd = getChart();
    const splitterTop = document.getElementById("chart-splitter-top");
    const splitterBottom = document.getElementById("chart-splitter-bottom");
    const sizeModePanel = document.getElementById("size-mode-panel");
    const closeMaPanel = document.getElementById("close-ma-panel");
    if (!gd || !gd._fullLayout || !gd._fullLayout._size) return;
    const size = gd._fullLayout._size;

    if (splitterTop && gd.layout.yaxis && gd.layout.yaxis.domain) {{
      const splitPaper = gd.layout.yaxis.domain[0];
      splitterTop.style.top = (size.t + size.h * (1 - splitPaper) - 5) + "px";
    }}
    if (splitterBottom && gd.layout.yaxis2 && gd.layout.yaxis2.domain) {{
      const splitPaper = gd.layout.yaxis2.domain[0];
      splitterBottom.style.top = (size.t + size.h * (1 - splitPaper) - 5) + "px";
    }}
    if (sizeModePanel && gd.layout.yaxis2 && gd.layout.yaxis2.domain) {{
      const d = gd.layout.yaxis2.domain;
      const panelTop = size.t + size.h * (1 - d[1]) + 8;
      const panelLeft = size.l + size.w * 0.52;
      sizeModePanel.style.top = panelTop + "px";
      sizeModePanel.style.left = panelLeft + "px";
    }}
    if (closeMaPanel && gd.layout.yaxis && gd.layout.yaxis.domain) {{
      const d = gd.layout.yaxis.domain;
      const panelTop = size.t + size.h * (1 - d[1]) + 8;
      const panelLeft = size.l + size.w * 0.72;
      closeMaPanel.style.top = panelTop + "px";
      closeMaPanel.style.left = panelLeft + "px";
    }}
  }}

  function getSizeValues(mode) {{
    return mode === "body" ? BODY_SIZE_VALUES : CANDLE_SIZE_VALUES;
  }}

  function getSizeLabel(mode) {{
    return mode === "body" ? INDICATOR_LABEL_BODY : INDICATOR_LABEL_FULL;
  }}

  function calcSMA(values, period) {{
    const out = new Array(values.length).fill(null);
    if (period < 1 || !values.length) return out;
    let sum = 0;
    for (let i = 0; i < values.length; i++) {{
      const v = values[i];
      if (typeof v !== "number" || !isFinite(v)) continue;
      sum += v;
      if (i >= period) {{
        const prev = values[i - period];
        if (typeof prev === "number" && isFinite(prev)) sum -= prev;
      }}
      if (i >= period - 1) out[i] = sum / period;
    }}
    return out;
  }}

  function getCloseValues(gd) {{
    const candle = gd && gd.data ? gd.data[0] : null;
    if (!candle || candle.type !== "candlestick" || !candle.close) return [];
    return candle.close;
  }}

  function updateCloseMA(period) {{
    const gd = getChart();
    if (!gd) return;

    const p = Math.round(Number(period));
    if (!Number.isFinite(p) || p < 1 || p > 500) return;

    const closeValues = getCloseValues(gd);
    if (!closeValues.length) return;

    const maValues = calcSMA(closeValues, p);
    Plotly.restyle(
      gd,
      {{ y: [maValues], name: ["SMA " + p] }},
      [CLOSE_MA_TRACE_IDX]
    );
  }}

  function initCloseMAControls() {{
    const input = document.getElementById("close-ma-period");
    if (!input) return;

    const apply = () => updateCloseMA(input.value);
    input.addEventListener("change", apply);
    input.addEventListener("keydown", (e) => {{
      if (e.key === "Enter") {{
        e.preventDefault();
        apply();
      }}
    }});
  }}

  function setSizeMode(mode) {{
    if (mode !== "full" && mode !== "body") return;
    sizeMode = mode;

    const gd = getChart();
    if (!gd) return;

    document.querySelectorAll(".size-mode-btn").forEach((btn) => {{
      btn.classList.toggle("active", btn.dataset.mode === mode);
    }});

    Plotly.restyle(gd, {{ y: [getSizeValues(mode)] }}, [INDICATOR_TRACE_IDX]);
    Plotly.relayout(gd, {{ "annotations[1].text": getSizeLabel(mode) }});
    updateIndicatorYRange(gd);
  }}

  function initSizeModeToggle() {{
    document.getElementById("size-mode-full").onclick = () => setSizeMode("full");
    document.getElementById("size-mode-body").onclick = () => setSizeMode("body");
  }}

  function initSplitters() {{
    const gd = getChart();
    if (!gd) return;

    function bindSplitter(id, updateFn) {{
      const splitter = document.getElementById(id);
      if (!splitter) return;

      splitter.addEventListener("mousedown", (e) => {{
        draggingSplit = updateFn;
        splitter.classList.add("dragging");
        e.preventDefault();
      }});
    }}

    bindSplitter("chart-splitter-top", (yInPlot, size) => {{
      applySplits(1 - yInPlot / size.h, SPLIT.bottom);
    }});
    bindSplitter("chart-splitter-bottom", (yInPlot, size) => {{
      applySplits(SPLIT.top, 1 - yInPlot / size.h);
    }});

    document.addEventListener("mousemove", (e) => {{
      if (!draggingSplit) return;
      const g = getChart();
      if (!g._fullLayout || !g._fullLayout._size) return;
      const size = g._fullLayout._size;
      const rect = g.getBoundingClientRect();
      const yInPlot = e.clientY - rect.top - size.t;
      draggingSplit(yInPlot, size);
      repositionSplitters();
    }});

    document.addEventListener("mouseup", () => {{
      if (!draggingSplit) return;
      draggingSplit = null;
      document.querySelectorAll(".chart-splitter").forEach((el) => {{
        el.classList.remove("dragging");
      }});
    }});

    gd.on("plotly_afterplot", repositionSplitters);
    repositionSplitters();
  }}

  function buildCrosshairShapes(x, gd) {{
    const d = getYDomains(gd);
    const line = {{ color: "#444", width: 1, dash: "dot" }};
    return [
      {{ type: "line", xref: "x", yref: "paper",
         x0: x, x1: x, y0: d.top[0], y1: d.top[1], line: line, layer: "above" }},
      {{ type: "line", xref: "x", yref: "paper",
         x0: x, x1: x, y0: d.middle[0], y1: d.middle[1], line: line, layer: "above" }},
      {{ type: "line", xref: "x", yref: "paper",
         x0: x, x1: x, y0: d.bottom[0], y1: d.bottom[1], line: line, layer: "above" }},
    ];
  }}

  function setCrosshair(gd, x) {{
    lastCrosshairX = x;
    Plotly.relayout(gd, {{ shapes: buildCrosshairShapes(x, gd) }});
  }}

  function clearCrosshair(gd) {{
    lastCrosshairX = null;
    Plotly.relayout(gd, {{ shapes: [] }});
    document.getElementById("candle-info-content").innerHTML =
      '<span class="placeholder">Наведите на график</span>';
  }}

  function updateHoverPanel(data) {{
    const el = document.getElementById("candle-info-content");
    if (!el || !data.points || !data.points.length) return;
    const fmt = (v) => typeof v === "number" ? v.toFixed(4) : "—";
    const row = (l, v) => '<div><span class="label">' + l + ': </span><span class="value">' + v + '</span></div>';
    let html = "<div><b>" + new Date(data.points[0].x).toISOString().slice(0,16).replace("T"," ") + " UTC</b></div>";
    let ind = "";
    for (const p of data.points) {{
      if (p.data.type === "candlestick") {{
        html += row("Open", fmt(p.open) + " USDT");
        html += row("High", fmt(p.high) + " USDT");
        html += row("Low", fmt(p.low) + " USDT");
        html += row("Close", fmt(p.close) + " USDT");
      }} else if (p.data.type === "scatter" && p.data.yaxis === "y") {{
        html += row(p.data.name, fmt(p.y) + " USDT");
      }} else if (p.data.type === "bar") {{
        if (p.data.name === "Объём") {{
          ind += row("Объём", fmt(p.y) + " " + BASE_ASSET);
        }} else {{
          const sizeLabel = sizeMode === "body" ? "Размер тела" : "Размер";
          ind += row(sizeLabel, fmt(p.y) + " USDT");
        }}
      }} else if (p.data.type === "scatter" && p.data.name && p.data.name.startsWith("MA")) {{
        ind += row(p.data.name, fmt(p.y) + " " + BASE_ASSET);
      }}
    }}
    if (ind) html += '<div class="sep"></div>' + ind;
    el.innerHTML = html;
  }}

  function initControls() {{
    const gd = getChart();
    if (!gd || !gd.layout) {{ setTimeout(initControls, 200); return; }}

    gd.style.position = "relative";
    const info = document.getElementById("candle-info-panel");
    if (info && info.parentElement !== gd) gd.appendChild(info);

    document.getElementById("y-zoom-in").onclick = () => {{
      const [y0, y1] = gd.layout.yaxis.range;
      const c = (y0+y1)/2, h = (y1-y0)/2*0.8;
      Plotly.relayout(gd, {{"yaxis.range": [c-h, c+h]}});
    }};
    document.getElementById("y-zoom-out").onclick = () => {{
      const [y0, y1] = gd.layout.yaxis.range;
      const c = (y0+y1)/2, h = (y1-y0)/2*1.25;
      Plotly.relayout(gd, {{"yaxis.range": [c-h, c+h]}});
    }};
    document.getElementById("y-zoom-reset").onclick = () =>
      Plotly.relayout(gd, {{"yaxis.range": INITIAL_Y}});

    gd.on("plotly_hover", (data) => {{
      if (data.points && data.points.length) {{
        setCrosshair(gd, data.points[0].x);
        updateHoverPanel(data);
      }}
    }});
    gd.on("plotly_unhover", () => clearCrosshair(gd));
    gd.on("plotly_relayout", (ev) => {{
      if (lastCrosshairX && ev.shapes === undefined) setCrosshair(gd, lastCrosshairX);
      if (
        ev["yaxis.domain[0]"] !== undefined ||
        ev["yaxis2.domain[0]"] !== undefined ||
        ev["yaxis3.domain[0]"] !== undefined
      ) repositionSplitters();
      const xChanged =
        ev["xaxis.range[0]"] !== undefined ||
        ev["xaxis2.range[0]"] !== undefined ||
        ev["xaxis3.range[0]"] !== undefined ||
        ev["xaxis.autorange"] === true ||
        ev["xaxis2.autorange"] === true ||
        ev["xaxis3.autorange"] === true;
      if (xChanged) {{
        updateIndicatorYRange(gd);
        updateVolumeYRange(gd);
      }}
    }});

    gd.on("plotly_afterplot", () => {{
      repositionSplitters();
      updateIndicatorYRange(gd);
      updateVolumeYRange(gd);
    }});

    initSplitters();
    initSizeModeToggle();
    initCloseMAControls();
    const wrapper = gd.closest(".chart-wrapper");
    const sizeModePanel = document.getElementById("size-mode-panel");
    const closeMaPanel = document.getElementById("close-ma-panel");
    if (wrapper && sizeModePanel && sizeModePanel.parentElement !== wrapper) {{
      wrapper.appendChild(sizeModePanel);
    }}
    if (wrapper && closeMaPanel && closeMaPanel.parentElement !== wrapper) {{
      wrapper.appendChild(closeMaPanel);
    }}
    repositionSplitters();
  }}

  if (document.readyState === "loading")
    document.addEventListener("DOMContentLoaded", initControls);
  else
    initControls();
}})();
</script>
"""

    # Оборачиваем график + добавляем перетаскиваемые границы
    html = html.replace(
        f'<div id="{CHART_DIV_ID}"',
        (
            f'<div class="chart-wrapper">'
            f'<div id="chart-splitter-top" class="chart-splitter" '
            f'title="Перетащите: свечи / индикатор"></div>'
            f'<div id="chart-splitter-bottom" class="chart-splitter" '
            f'title="Перетащите: индикатор / объём"></div>'
            f'<div id="{CHART_DIV_ID}"'
        ),
        1,
    )
    html = html.replace(
        f'id="{CHART_DIV_ID}"',
        f'id="{CHART_DIV_ID}"',
        1,
    )
    # Закрываем wrapper после plotly div
    marker = f'id="{CHART_DIV_ID}" class="plotly-graph-div"'
    idx = html.find(marker)
    if idx != -1:
        close_div = html.find("</div>", idx)
        if close_div != -1:
            html = html[: close_div + 6] + "</div>" + html[close_div + 6 :]

    html = html.replace("</head>", f"{style}</head>", 1)
    html = html.replace("</body>", f"{panel}{script}</body>", 1)
    return html
