import { useMemo, useState } from "react";
import { useSize } from "../lib/useSize";
import { clamp, extent, niceTicks } from "../lib/scales";
import { MONTHS_AR, MONTHS_SHORT_AR, num } from "../lib/format";
import { Tooltip } from "./Tooltip";

// Hand-drawn SVG line chart: axes, gridlines, crosshair and a hover tooltip.
// `series` is [{ id, label, color, values: [12 numbers] }].
export function LineChart({
  series,
  height = 300,
  unit = "°",
  digits = 1,
  compact = false,
  area = false,
  showLegend = true,
}) {
  const [ref, size] = useSize();
  const [hover, setHover] = useState(null);

  const width = size.width;
  const pad = compact
    ? { top: 10, right: 10, bottom: 18, left: 30 }
    : { top: 16, right: 18, bottom: 28, left: 44 };
  const innerW = Math.max(0, width - pad.left - pad.right);
  const innerH = Math.max(0, height - pad.top - pad.bottom);

  const domain = useMemo(() => {
    const values = series.flatMap((item) => item.values).filter((value) => Number.isFinite(value));
    const [lo, hi] = extent(values);
    return niceTicks(lo, hi, compact ? 4 : 5);
  }, [series, compact]);

  const slot = innerW / 12;
  const xAt = (index) => pad.left + slot * (index + 0.5);
  const yAt = (value) =>
    pad.top + innerH - ((value - domain.min) / (domain.max - domain.min || 1)) * innerH;

  const ready = width > 60 && innerW > 20;

  const paths = useMemo(() => {
    if (!ready) return [];
    return series.map((item) => {
      let path = "";
      item.values.forEach((value, index) => {
        if (!Number.isFinite(value)) return;
        path += `${path ? "L" : "M"}${xAt(index).toFixed(1)} ${yAt(value).toFixed(1)} `;
      });
      return path.trim();
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [series, ready, innerW, innerH, domain.min, domain.max, pad.left, pad.top]);

  const areaPath = useMemo(() => {
    if (!area || !ready || series.length !== 1) return "";
    const values = series[0].values;
    const points = values
      .map((value, index) => (Number.isFinite(value) ? `${xAt(index).toFixed(1)} ${yAt(value).toFixed(1)}` : null))
      .filter(Boolean);
    if (points.length < 2) return "";
    const baseline = (pad.top + innerH).toFixed(1);
    return `M${points.join(" L")} L${xAt(values.length - 1).toFixed(1)} ${baseline} L${xAt(0).toFixed(
      1,
    )} ${baseline} Z`;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [area, series, ready, innerW, innerH, domain.min, domain.max, pad.left, pad.top]);

  const tickDigits = domain.step >= 1 ? 0 : 1;
  const monthLabels = compact || slot < 46 ? MONTHS_SHORT_AR : MONTHS_AR;

  const onMove = (event) => {
    if (!ready) return;
    const rect = event.currentTarget.getBoundingClientRect();
    const index = clamp(Math.floor((event.clientX - rect.left) / (innerW / 12)), 0, 11);
    setHover(index);
  };

  let tip = null;
  if (hover !== null && ready) {
    const values = series
      .map((item) => item.values[hover])
      .filter((value) => Number.isFinite(value));
    const topValue = values.length ? Math.max(...values) : domain.max;
    const y = yAt(topValue);
    tip = {
      x: clamp(xAt(hover), 78, Math.max(78, width - 78)),
      y: y - 10,
      transform: y < 92 ? "translate(-50%, 0)" : "translate(-50%, -100%)",
      title: MONTHS_AR[hover],
      rows: series.map((item) => ({
        label: item.label,
        value: `${num(item.values[hover], digits)}${unit}`,
        color: item.color,
      })),
    };
    if (y < 92) tip.y = y + 14;
  }

  return (
    <div className="chart" ref={ref}>
      {showLegend && series.length > 1 ? (
        <div className="legend">
          {series.map((item) => (
            <span key={item.id} className="legend__item">
              <i style={{ background: item.color }} />
              {item.label}
            </span>
          ))}
        </div>
      ) : null}

      {ready ? (
        <svg width={width} height={height} className="chart__svg" direction="ltr" role="img">
          {domain.ticks.map((tick) => (
            <g key={tick}>
              <line
                x1={pad.left}
                x2={pad.left + innerW}
                y1={yAt(tick)}
                y2={yAt(tick)}
                className={tick === 0 ? "grid grid--zero" : "grid"}
              />
              <text x={pad.left - 8} y={yAt(tick) + 4} className="axis-label" textAnchor="end">
                {num(tick, tickDigits)}
              </text>
            </g>
          ))}

          <line
            x1={pad.left}
            x2={pad.left + innerW}
            y1={pad.top + innerH}
            y2={pad.top + innerH}
            className="axis"
          />

          {monthLabels.map((label, index) => (
            <text key={label + index} x={xAt(index)} y={height - 8} className="axis-label" textAnchor="middle">
              {label}
            </text>
          ))}

          {areaPath ? <path d={areaPath} className="chart__area" /> : null}

          {series.map((item, index) => (
            <path
              key={item.id}
              d={paths[index]}
              fill="none"
              stroke={item.color}
              strokeWidth={compact ? 2 : 2.4}
              strokeLinejoin="round"
              strokeLinecap="round"
            />
          ))}

          {hover !== null ? (
            <g>
              <line
                x1={xAt(hover)}
                x2={xAt(hover)}
                y1={pad.top}
                y2={pad.top + innerH}
                className="crosshair"
              />
              {series.map((item) => {
                const value = item.values[hover];
                if (!Number.isFinite(value)) return null;
                return (
                  <circle
                    key={item.id}
                    cx={xAt(hover)}
                    cy={yAt(value)}
                    r={compact ? 2.6 : 4}
                    fill={item.color}
                    stroke="#fff"
                    strokeWidth={1.6}
                  />
                );
              })}
            </g>
          ) : null}

          <rect
            x={pad.left}
            y={pad.top}
            width={innerW}
            height={innerH}
            fill="transparent"
            onMouseMove={onMove}
            onMouseLeave={() => setHover(null)}
          />
        </svg>
      ) : (
        <div className="chart__placeholder" style={{ height }} />
      )}

      <Tooltip tip={tip} />
    </div>
  );
}
