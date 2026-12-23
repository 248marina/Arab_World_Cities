// Small chart/map maths: scales, ticks, colour ramps.

export function extent(values) {
  let lo = Infinity;
  let hi = -Infinity;
  for (const value of values) {
    if (typeof value === "number" && Number.isFinite(value)) {
      if (value < lo) lo = value;
      if (value > hi) hi = value;
    }
  }
  if (lo === Infinity) return [0, 1];
  return [lo, hi];
}

export function niceTicks(min, max, count = 5) {
  if (!Number.isFinite(min) || !Number.isFinite(max)) return { min: 0, max: 1, ticks: [0, 1], step: 1 };
  if (min === max) {
    min -= 1;
    max += 1;
  }
  const raw = (max - min) / Math.max(1, count - 1);
  const magnitude = Math.pow(10, Math.floor(Math.log10(raw)));
  const normal = raw / magnitude;
  const factor = normal <= 1 ? 1 : normal <= 2 ? 2 : normal <= 2.5 ? 2.5 : normal <= 5 ? 5 : 10;
  const step = factor * magnitude;
  const lo = Math.floor(min / step) * step;
  const hi = Math.ceil(max / step) * step;

  const ticks = [];
  for (let value = lo; value <= hi + step * 1e-6; value += step) {
    ticks.push(Math.round(value * 1e6) / 1e6);
  }
  return { min: lo, max: hi, ticks, step };
}

function hexToRgb(hex) {
  const value = hex.replace("#", "");
  return [
    parseInt(value.slice(0, 2), 16),
    parseInt(value.slice(2, 4), 16),
    parseInt(value.slice(4, 6), 16),
  ];
}

function mix(from, to, t) {
  const a = hexToRgb(from);
  const b = hexToRgb(to);
  const c = a.map((channel, index) => Math.round(channel + (b[index] - channel) * t));
  return `rgb(${c[0]} ${c[1]} ${c[2]})`;
}

// Temperature ramp: cold blue -> teal -> sand -> orange -> deep red.
const TEMP_RAMP = [
  [0.0, "#2b6cb0"],
  [0.3, "#5aa3c4"],
  [0.52, "#e6d08a"],
  [0.74, "#e08a45"],
  [1.0, "#a8341b"],
];

export function tempColor(value, lo, hi) {
  if (!Number.isFinite(value)) return "#94a3b8";
  const span = hi - lo || 1;
  const t = Math.min(1, Math.max(0, (value - lo) / span));
  for (let i = 1; i < TEMP_RAMP.length; i += 1) {
    const [stop, color] = TEMP_RAMP[i];
    if (t <= stop) {
      const [prevStop, prevColor] = TEMP_RAMP[i - 1];
      return mix(prevColor, color, (t - prevStop) / (stop - prevStop || 1));
    }
  }
  return TEMP_RAMP[TEMP_RAMP.length - 1][1];
}

const rampStops = TEMP_RAMP.map(([stop, color]) => `${color} ${Math.round(stop * 100)}%`).join(", ");

// The interface is RTL, so the scale reads cold (right) to hot (left).
export const TEMP_GRADIENT = `linear-gradient(270deg, ${rampStops})`;

export const SERIES_COLORS = ["#12657f", "#c2410c", "#4d7c0f", "#7c3aed"];

export function radiusScale(value, lo, hi, minRadius = 4, maxRadius = 13) {
  if (!Number.isFinite(value)) return minRadius;
  const low = Math.sqrt(Math.max(0, lo));
  const high = Math.sqrt(Math.max(0, hi));
  const t = high > low ? (Math.sqrt(Math.max(0, value)) - low) / (high - low) : 0;
  return minRadius + Math.min(1, Math.max(0, t)) * (maxRadius - minRadius);
}

export function clamp(value, lo, hi) {
  return Math.min(hi, Math.max(lo, value));
}
