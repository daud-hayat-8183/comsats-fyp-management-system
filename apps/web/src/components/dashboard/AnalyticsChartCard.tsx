"use client";

import React, { useId, useState } from "react";
import { BarChart3 } from "lucide-react";

export interface ChartDataPoint {
  label: string;
  value: number;
  unit?: string;
  subtitle?: string;
}

function buildSmoothPath(points: Array<{ x: number; y: number }>): string {
  if (points.length === 0) return "";
  if (points.length === 1) return `M ${points[0].x} ${points[0].y}`;
  let d = `M ${points[0].x} ${points[0].y}`;
  for (let i = 0; i < points.length - 1; i++) {
    const p0 = points[Math.max(0, i - 1)];
    const p1 = points[i];
    const p2 = points[i + 1];
    const p3 = points[Math.min(points.length - 1, i + 2)];
    const cp1x = p1.x + (p2.x - p0.x) / 6;
    const cp1y = p1.y + (p2.y - p0.y) / 6;
    const cp2x = p2.x - (p3.x - p1.x) / 6;
    const cp2y = p2.y - (p3.y - p1.y) / 6;
    d += ` C ${cp1x.toFixed(1)} ${cp1y.toFixed(1)}, ${cp2x.toFixed(1)} ${cp2y.toFixed(1)}, ${p2.x.toFixed(1)} ${p2.y.toFixed(1)}`;
  }
  return d;
}

export function AnalyticsChartCard({
  title,
  subtitle,
  seriesLabel,
  points,
  ySuffix = "",
  maxOverride,
  emptyTitle = "Awaiting live progress entries",
  emptyDescription = "Data points will populate automatically as real PostgreSQL records are submitted.",
}: {
  title: string;
  subtitle: string;
  seriesLabel: string;
  points: ChartDataPoint[];
  ySuffix?: string;
  maxOverride?: number;
  emptyTitle?: string;
  emptyDescription?: string;
}) {
  const gradId = useId().replace(/:/g, "");
  const [hoverIdx, setHoverIdx] = useState<number | null>(null);

  if (points.length < 2) {
    return (
      <div className="portal-card p-6">
        <div className="mb-4 flex items-start justify-between gap-3">
          <div>
            <h2 className="text-[16px] font-semibold text-[#172033] dark:text-white">{title}</h2>
            <p className="mt-0.5 text-[12.5px] text-[#718096] dark:text-slate-400">{subtitle}</p>
          </div>
        </div>
        <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-[#E8ECF3] bg-[#F5F7FB]/60 px-6 py-10 text-center dark:border-slate-800 dark:bg-slate-900/50">
          <div className="mb-2.5 flex h-10 w-10 items-center justify-center rounded-xl bg-[#EDE9FE] text-[#4F46E5] dark:bg-indigo-950/70 dark:text-indigo-300">
            <BarChart3 className="h-5 w-5" />
          </div>
          <p className="text-[13.5px] font-semibold text-[#172033] dark:text-slate-200">
            {emptyTitle}
          </p>
          <p className="mt-1 max-w-md text-[12px] text-[#718096] dark:text-slate-400">
            {emptyDescription}
          </p>
        </div>
      </div>
    );
  }

  const width = 760;
  const height = 220;
  const padLeft = 42;
  const padRight = 24;
  const padTop = 20;
  const padBottom = 34;
  const plotW = width - padLeft - padRight;
  const plotH = height - padTop - padBottom;

  const rawMax = Math.max(...points.map((p) => p.value), 1);
  const yMax = maxOverride ?? Math.max(Math.ceil(rawMax * 1.18), 4);
  const yTicks = [0, 0.25, 0.5, 0.75, 1].map((t) => Math.round(yMax * t));

  const coords = points.map((p, idx) => {
    const x =
      points.length === 1
        ? padLeft + plotW / 2
        : padLeft + (idx / (points.length - 1)) * plotW;
    const clamped = Math.max(0, Math.min(yMax, p.value));
    const y = padTop + plotH - (clamped / yMax) * plotH;
    return { x, y, point: p };
  });

  const linePath = buildSmoothPath(coords);
  const baseY = padTop + plotH;
  const areaPath = `${linePath} L ${coords[coords.length - 1].x.toFixed(1)} ${baseY} L ${coords[0].x.toFixed(1)} ${baseY} Z`;

  const activePoint = hoverIdx !== null ? coords[hoverIdx] : null;

  return (
    <div className="portal-card p-6">
      <div className="mb-5 flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h2 className="text-[16px] font-semibold tracking-[-0.01em] text-[#172033] dark:text-white">
            {title}
          </h2>
          <p className="mt-0.5 text-[12.5px] text-[#718096] dark:text-slate-400">{subtitle}</p>
        </div>
        <div className="inline-flex items-center gap-2 self-start rounded-full border border-[#E8ECF3] bg-[#F5F7FB] px-3 py-1 text-[11.5px] font-medium text-[#475569] dark:border-slate-800 dark:bg-slate-900 dark:text-slate-300">
          <span className="h-2 w-2 rounded-full bg-gradient-to-r from-[#4F46E5] to-[#8065E8]" />
          <span>{seriesLabel}</span>
        </div>
      </div>

      <div className="relative w-full">
        <svg
          viewBox={`0 0 ${width} ${height}`}
          className="h-[210px] w-full overflow-visible sm:h-[235px]"
          role="img"
          aria-label={title}
        >
          <defs>
            <linearGradient id={`area-${gradId}`} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#8065E8" stopOpacity="0.22" />
              <stop offset="65%" stopColor="#4F46E5" stopOpacity="0.06" />
              <stop offset="100%" stopColor="#4F46E5" stopOpacity="0.0" />
            </linearGradient>
            <linearGradient id={`stroke-${gradId}`} x1="0" y1="0" x2="1" y2="0">
              <stop offset="0%" stopColor="#4F46E5" />
              <stop offset="100%" stopColor="#8065E8" />
            </linearGradient>
          </defs>

          {/* Subtle horizontal gridlines */}
          {yTicks.map((tick, i) => {
            const y = padTop + plotH - (tick / yMax) * plotH;
            return (
              <g key={i}>
                <line
                  x1={padLeft}
                  x2={width - padRight}
                  y1={y}
                  y2={y}
                  className="stroke-[#E8ECF3] dark:stroke-slate-800"
                  strokeWidth="1"
                  strokeDasharray={i === 0 ? undefined : "3 4"}
                />
                <text
                  x={padLeft - 10}
                  y={y + 4}
                  textAnchor="end"
                  className="fill-[#94A3B8] text-[10.5px] dark:fill-slate-500"
                >
                  {tick}
                  {ySuffix}
                </text>
              </g>
            );
          })}

          {/* Soft gradient area fill */}
          <path d={areaPath} fill={`url(#area-${gradId})`} />

          {/* Smooth indigo-purple line */}
          <path
            d={linePath}
            fill="none"
            stroke={`url(#stroke-${gradId})`}
            strokeWidth="2.6"
            strokeLinecap="round"
            strokeLinejoin="round"
          />

          {/* Interactive hover vertical guide */}
          {activePoint && (
            <line
              x1={activePoint.x}
              x2={activePoint.x}
              y1={padTop}
              y2={baseY}
              stroke="#8065E8"
              strokeWidth="1"
              strokeDasharray="3 3"
              opacity="0.55"
            />
          )}

          {/* Data nodes + X labels */}
          {coords.map((c, idx) => {
            const isHovered = hoverIdx === idx;
            return (
              <g
                key={`${c.point.label}-${idx}`}
                className="cursor-pointer"
                onMouseEnter={() => setHoverIdx(idx)}
                onMouseLeave={() => setHoverIdx(null)}
              >
                <circle
                  cx={c.x}
                  cy={c.y}
                  r={isHovered ? 6 : 4}
                  className="fill-white stroke-[#4F46E5] transition-all duration-150 dark:fill-[#111827] dark:stroke-indigo-400"
                  strokeWidth={isHovered ? 3 : 2.2}
                />
                <circle cx={c.x} cy={c.y} r="16" fill="transparent" />
                <text
                  x={c.x}
                  y={height - 10}
                  textAnchor="middle"
                  className="fill-[#718096] text-[10.5px] font-medium dark:fill-slate-400"
                >
                  {c.point.label}
                </text>
              </g>
            );
          })}
        </svg>

        {/* Refined floating tooltip */}
        {activePoint && (
          <div
            className="pointer-events-none absolute top-2 z-10 rounded-xl border border-[#E8ECF3] bg-white/95 px-3 py-2 text-xs shadow-popover backdrop-blur-xs dark:border-slate-700 dark:bg-slate-900/95"
            style={{
              left: `${Math.min(Math.max((activePoint.x / width) * 100, 12), 78)}%`,
              transform: "translateX(-50%)",
            }}
          >
            <p className="font-semibold text-[#172033] dark:text-white">
              {activePoint.point.label}
            </p>
            <p className="mt-0.5 font-semibold text-[#4F46E5] dark:text-indigo-300">
              {activePoint.point.value}
              {activePoint.point.unit ?? ySuffix}
            </p>
            {activePoint.point.subtitle && (
              <p className="text-[11px] text-[#718096] dark:text-slate-400">
                {activePoint.point.subtitle}
              </p>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
