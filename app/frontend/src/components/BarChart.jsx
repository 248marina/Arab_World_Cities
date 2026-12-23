import { useMemo, useState } from "react";
import { useSize } from "../lib/useSize";
import { clamp, extent, niceTicks } from "../lib/scales";
import { MONTHS_AR, MONTHS_SHORT_AR, num } from "../lib/format";
import { Tooltip } from "./Tooltip";

// Hand-drawn grouped bar chart (one group per month) with axes, gridlines and
// a hover band + tooltip. `series` is [{ id, label, color, values: [12 numbers] }].
export function BarChart({ series, height = 300, unit = " مم", digits = 0, compact = false, showLegend = true }) {
  const [ref, size] = useSize();
  const [hover, setHover] = useState(null);

  const width = size.width;
  const pad = compact
    ? { top: 10, right: 10, bottom: 18, left: 32 }
    : { top: 16, right: 18, bottom: 28, left: 48 };
  const innerW = Math.max(0, width - pad.left - pad.right);
  const innerH = Math.max(0, height - pad.top - pad.bottom);

  const domain = useMemo(() => {
    const values = series.flatMap((item) => item.values).filter((value) => Number.isFinite(value));
    const [, hi] = extent(values);
    return niceTicks(0, hi, compact ? 4 : 5);
  }, [series, compact]);

  const slot = innerW / 12;
  const yAt = (value) =>
    pad.top + innerH - ((value - domain.min) / (domain.max - domain.min || 1)) * innerH;
  const baseline = yAt(Math.max(domain.min, 0));

  const ready = width > 60 && innerW > 20;

  const barWidth = Math.max(2, Math.min(22, (slot * 0.72) / Math.max(1, series.length)));
  const groupWidth = barWidth * series.length + (series.length - 1) * 2;

  const tickDigits = domain.step >= 10 ? 0 : domain.step >= 1 ? 0 : 1;
  const monthLabels = compact || slot < 46 ? MONTHS_SHORT_AR : MONTHS_AR;

  const onMove = (event) => {
    if (!ready) return;
    const rect = event.currentTarget.getBoundingClientRect();
    setHover(clamp(Math.floor((event.clientX - rect.left) / slot), 0, 11));
  };

  let tip = null;
  if (hover !== null && ready) {
    const values = series.map((item) => item.values[hover]).filter((value) => Number.isFinite(value));
    const top = values.length ? Math.max(...values) : 0;
    const y = yAt(top);
    const below = y < 96;
    tip = {
      x: clamp(pad.left + slot * (hover + 0.5), 78, Math.max(78, width - 78)),
      y: below ? y + 16 : y - 10,
      transform: below ? "translate(-50%, 0)" : "translate(-50%, -100%)",
      title: MONTHS_AR[hover],
      rows: series.map((item) => ({
        label: item.label,
        value: `${num(item.values[hover], digits)}${unit}`,
        color: item.color,
      })),
    };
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
                className="grid"
              />
              <text x={pad.left - 8} y={yAt(tick) + 4} className="axis-label" textAnchor="end">
                {num(tick, tickDigits)}
              </text>
            </g>
          ))}

          {hover !== null ? (
            <rect
              x={pad.left + slot * hover}
              y={pad.top}
              width={slot}
              height={innerH}
              className="bar-hover"
            />
          ) : null}

          {MONTHS_AR.map((_, month) =>
            [...series].reverse().map((item, index) => {
              const value = item.values[month];
              if (!Number.isFinite(value) || value <= 0) return null;
              const x =
                pad.left + slot * month + (slot - groupWidth) / 2 + index * (barWidth + 2);
              const y = yAt(value);
              return (
                <rect
                  key={`${item.id}-${month}`}
                  x={x}
                  y={y}
                  width={barWidth}
                  height={Math.max(1, baseline - y)}
                  rx={Math.min(2.5, barWidth / 2)}
                  fill={item.color}
                  opacity={hover === null || hover === month ? 1 : 0.55}
                />
              );
            }),
          )}

          <line x1={pad.left} x2={pad.left + innerW} y1={baseline} y2={baseline} className="axis" />

          {monthLabels.map((label, index) => (
            <text
              key={label + index}
              x={pad.left + slot * (index + 0.5)}
              y={height - 8}
              className="axis-label"
              textAnchor="middle"
            >
              {label}
            </text>
          ))}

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
