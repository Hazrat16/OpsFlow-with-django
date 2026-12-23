"use client";

import { useState } from "react";

// One series of columns (incidents per day). Chart rules followed here:
// a single hue for a single series (no legend), columns capped at 24px with
// a 4px rounded top and square base, recessive grid and axis, a tooltip on
// hover *and* keyboard focus, and a table with the same numbers.

const HUE = "#2370cd"; // validated: contrast >= 3:1 on white
const GRID = "#e7e7e7";
const BASELINE = "#c2c2c2";
const INK_2 = "#666666";

export type Column = { key: string; label: string; value: number };

export function ColumnChart({ data, unit, title }: { data: Column[]; unit: string; title: string }) {
  const [active, setActive] = useState<number | null>(null);
  const width = 720;
  const height = 220;
  const pad = { top: 16, right: 8, bottom: 28, left: 32 };
  const plotW = width - pad.left - pad.right;
  const plotH = height - pad.top - pad.bottom;
  const max = Math.max(1, ...data.map((d) => d.value));
  const ticks = niceTicks(max);
  const top = ticks[ticks.length - 1];
  const band = plotW / Math.max(1, data.length);
  const barW = Math.min(24, band * 0.7);
  const y = (v: number) => pad.top + plotH - (v / top) * plotH;
  const labelEvery = Math.ceil(data.length / 8);

  return (
    <figure>
      <div className="relative">
        <svg viewBox={`0 0 ${width} ${height}`} className="h-auto w-full" role="img" aria-label={`${title}, chart`}>
          {ticks.map((t) => (
            <g key={t}>
              <line x1={pad.left} x2={width - pad.right} y1={y(t)} y2={y(t)} stroke={t === 0 ? BASELINE : GRID} />
              <text x={pad.left - 6} y={y(t)} dy="0.32em" textAnchor="end" fontSize="11" fill={INK_2}>
                {t}
              </text>
            </g>
          ))}
          {data.map((d, i) => {
            const x = pad.left + i * band + (band - barW) / 2;
            const h = Math.max(0, y(0) - y(d.value));
            const r = Math.min(4, h, barW / 2);
            return (
              <g key={d.key}>
                {h > 0 ? (
                  <path
                    d={`M${x},${y(0)} V${y(d.value) + r} Q${x},${y(d.value)} ${x + r},${y(d.value)} H${x + barW - r} Q${x + barW},${y(d.value)} ${x + barW},${y(d.value) + r} V${y(0)} Z`}
                    fill={HUE}
                    opacity={active === null || active === i ? 1 : 0.55}
                  />
                ) : null}
                {/* hit target: the whole band, taller than the mark */}
                <rect
                  x={pad.left + i * band}
                  y={pad.top}
                  width={band}
                  height={plotH}
                  fill="transparent"
                  tabIndex={0}
                  aria-label={`${d.label}: ${d.value} ${unit}`}
                  onMouseEnter={() => setActive(i)}
                  onMouseLeave={() => setActive(null)}
                  onFocus={() => setActive(i)}
                  onBlur={() => setActive(null)}
                  className="outline-none focus-visible:stroke-indigo-600"
                />
                {i % labelEvery === 0 ? (
                  <text x={x + barW / 2} y={height - 8} textAnchor="middle" fontSize="11" fill={INK_2}>
                    {d.label}
                  </text>
                ) : null}
              </g>
            );
          })}
        </svg>
        {active !== null ? (
          <div
            role="status"
            className="pointer-events-none absolute top-0 rounded-md bg-white px-2.5 py-1.5 text-xs shadow-md ring-1 ring-slate-200"
            style={{ left: `${((pad.left + active * band + band / 2) / width) * 100}%`, transform: "translateX(-50%)" }}
          >
            <span className="text-slate-600">{data[active].label}</span>{" "}
            <span className="font-semibold text-slate-900">
              {data[active].value} {unit}
            </span>
          </div>
        ) : null}
      </div>
      <details className="mt-2 text-sm">
        <summary className="cursor-pointer text-slate-600">Show as table</summary>
        <table className="mt-2 w-full max-w-sm text-left">
          <thead>
            <tr className="text-xs text-slate-500">
              <th className="py-1 font-medium">Day</th>
              <th className="py-1 text-right font-medium">{unit}</th>
            </tr>
          </thead>
          <tbody>
            {data.map((d) => (
              <tr key={d.key} className="border-t border-slate-100">
                <td className="py-1">{d.label}</td>
                <td className="py-1 text-right tabular-nums">{d.value}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </figure>
  );
}

/** 0 and evenly spaced round numbers up to >= max. */
export function niceTicks(max: number, count = 4): number[] {
  const raw = max / count;
  const magnitude = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 5, 10].map((m) => m * magnitude).find((s) => s >= raw) ?? magnitude * 10;
  const stepInt = Math.max(1, step);
  const ticks = [];
  for (let t = 0; t < max + stepInt; t += stepInt) ticks.push(t);
  return ticks;
}
