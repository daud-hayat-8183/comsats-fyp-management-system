"use client";

import React, { useId, useState } from "react";
import { BarChart3 } from "lucide-react";

export interface ChartDataPoint {
  label: string;
  value: number;
  unit?: string;
  subtitle?: string;
  id?: string;
  highlight?: boolean;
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
  targetLine,
  emptyTitle = "Awaiting progress entries",
  emptyDescription = "Data points populate automatically as verified supervisor progress reports are logged.",
}: {
  title: string;
  subtitle: string;
  seriesLabel: string;
  points: ChartDataPoint[];
  ySuffix?: string;
  maxOverride?: number;
  targetLine?: { value: number; label: string };
  emptyTitle?: string;
  emptyDescription?: string;
}) {
  const gradId = useId().replace(/:/g, "");
  const [hoverIdx, setHoverIdx] = useState<number | null>(null);

  if (points.length === 0) {
    return (
      <div className="portal-card p-6">
        <div className="mb-4">
          <h2 className="text-[16px] font-semibold text-[#172033] dark:text-white">{title}</h2>
          <p className="mt-0.5 text-[12.5px] text-[#718096] dark:text-slate-400">{subtitle}</p>
        </div>
        <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-[#E8ECF3] bg-[#F5F7FB]/60 px-6 py-9 text-center dark:border-slate-800 dark:bg-slate-900/50">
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

  const displayPoints =
    points.length === 1
      ? [{ label: "Baseline", value: 0, unit: points[0].unit, subtitle: "Project kickoff" }, points[0]]
      : points;

  const width = 680;
  const height = 220;
  const padLeft = 42;
  const padRight = 24;
  const padTop = 20;
  const padBottom = 34;
  const plotW = width - padLeft - padRight;
  const plotH = height - padTop - padBottom;

  const rawMax = Math.max(...displayPoints.map((p) => p.value), targetLine?.value ?? 0, 1);
  const yMax = maxOverride ?? Math.max(Math.ceil(rawMax * 1.18), 4);
  const yTicks = [0, 0.25, 0.5, 0.75, 1].map((t) => Math.round(yMax * t));

  const coords = displayPoints.map((p, idx) => {
    const x =
      displayPoints.length === 1
        ? padLeft + plotW / 2
        : padLeft + (idx / (displayPoints.length - 1)) * plotW;
    const clamped = Math.max(0, Math.min(yMax, p.value));
    const y = padTop + plotH - (clamped / yMax) * plotH;
    return { x, y, point: p };
  });

  const linePath = buildSmoothPath(coords);
  const baseY = padTop + plotH;
  const areaPath = `${linePath} L ${coords[coords.length - 1].x.toFixed(1)} ${baseY} L ${coords[0].x.toFixed(1)} ${baseY} Z`;
  const targetY =
    targetLine !== undefined
      ? padTop + plotH - (Math.min(yMax, Math.max(0, targetLine.value)) / yMax) * plotH
      : null;

  const activePoint = hoverIdx !== null ? coords[hoverIdx] : null;

  return (
    <div className="portal-card p-6">
      <div className="mb-4 flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h2 className="text-[15.5px] font-semibold tracking-[-0.01em] text-[#172033] dark:text-white">
            {title}
          </h2>
          <p className="mt-0.5 text-[12px] text-[#718096] dark:text-slate-400">{subtitle}</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {targetLine && (
            <div className="inline-flex items-center gap-1.5 rounded-full border border-emerald-200 bg-[#DDF7EE]/60 px-2.5 py-1 text-[11px] font-medium text-[#047857] dark:border-emerald-800/70 dark:bg-emerald-950/50 dark:text-emerald-300">
              <span className="h-0.5 w-3 border-t-2 border-dashed border-[#059669]" />
              <span>{targetLine.label}</span>
            </div>
          )}
          <div className="inline-flex items-center gap-2 rounded-full border border-[#E8ECF3] bg-[#F5F7FB] px-3 py-1 text-[11px] font-medium text-[#475569] dark:border-slate-800 dark:bg-slate-900 dark:text-slate-300">
            <span className="h-2 w-2 rounded-full bg-gradient-to-r from-[#4F46E5] to-[#8065E8]" />
            <span>{seriesLabel}</span>
          </div>
        </div>
      </div>

      <div className="relative w-full">
        <svg
          viewBox={`0 0 ${width} ${height}`}
          className="h-[210px] w-full overflow-visible sm:h-[225px]"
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

          {targetY !== null && (
            <line
              x1={padLeft}
              x2={width - padRight}
              y1={targetY}
              y2={targetY}
              stroke="#10B981"
              strokeWidth="1.5"
              strokeDasharray="5 4"
            />
          )}

          <path d={areaPath} fill={`url(#area-${gradId})`} />
          <path
            d={linePath}
            fill="none"
            stroke={`url(#stroke-${gradId})`}
            strokeWidth="2.6"
            strokeLinecap="round"
            strokeLinejoin="round"
          />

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
              <p className="max-w-[220px] truncate text-[11px] text-[#718096] dark:text-slate-400">
                {activePoint.point.subtitle}
              </p>
            )}
          </div>
        )}
      </div>
    </div>
  );
}

export function ComparisonBarChartCard({
  title,
  subtitle,
  items,
  ySuffix = "%",
  maxOverride = 100,
  targetLine,
  selectedId,
  onSelect,
}: {
  title: string;
  subtitle: string;
  items: ChartDataPoint[];
  ySuffix?: string;
  maxOverride?: number;
  targetLine?: { value: number; label: string };
  selectedId?: string;
  onSelect?: (id: string) => void;
}) {
  const gradId = useId().replace(/:/g, "");
  const [hoverIdx, setHoverIdx] = useState<number | null>(null);

  const width = 680;
  const height = 225;
  const padLeft = 42;
  const padRight = 20;
  const padTop = 22;
  const padBottom = 38;
  const plotW = width - padLeft - padRight;
  const plotH = height - padTop - padBottom;
  const baseY = padTop + plotH;

  const rawMax = Math.max(...items.map((i) => i.value), targetLine?.value ?? 0, 1);
  const yMax = maxOverride ?? Math.max(Math.ceil(rawMax * 1.15), 10);
  const yTicks = [0, 0.25, 0.5, 0.75, 1].map((t) => Math.round(yMax * t));

  const slotW = items.length > 0 ? plotW / items.length : plotW;
  const barW = Math.min(44, Math.max(18, slotW * 0.56));
  const targetY =
    targetLine !== undefined
      ? padTop + plotH - (Math.min(yMax, Math.max(0, targetLine.value)) / yMax) * plotH
      : null;

  const activeItem = hoverIdx !== null ? items[hoverIdx] : null;

  return (
    <div className="portal-card p-6">
      <div className="mb-4 flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h2 className="text-[15.5px] font-semibold tracking-[-0.01em] text-[#172033] dark:text-white">
            {title}
          </h2>
          <p className="mt-0.5 text-[12px] text-[#718096] dark:text-slate-400">{subtitle}</p>
        </div>
        {targetLine && (
          <div className="inline-flex items-center gap-1.5 self-start rounded-full border border-emerald-200 bg-[#DDF7EE]/60 px-2.5 py-1 text-[11px] font-medium text-[#047857] dark:border-emerald-800/70 dark:bg-emerald-950/50 dark:text-emerald-300">
            <span className="h-0.5 w-3 border-t-2 border-dashed border-[#059669]" />
            <span>{targetLine.label}</span>
          </div>
        )}
      </div>

      <div className="relative w-full">
        <svg
          viewBox={`0 0 ${width} ${height}`}
          className="h-[215px] w-full overflow-visible sm:h-[225px]"
          role="img"
          aria-label={title}
        >
          <defs>
            <linearGradient id={`bar-${gradId}`} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#4F46E5" />
              <stop offset="100%" stopColor="#8065E8" />
            </linearGradient>
            <linearGradient id={`bar-teal-${gradId}`} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#059669" />
              <stop offset="100%" stopColor="#10B981" />
            </linearGradient>
          </defs>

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

          {items.map((item, idx) => {
            const cx = padLeft + slotW * idx + slotW / 2;
            const barH = Math.max(4, (Math.min(yMax, Math.max(0, item.value)) / yMax) * plotH);
            const y = baseY - barH;
            const isSelected = selectedId ? item.id === selectedId : false;
            const meetsTarget = targetLine ? item.value >= targetLine.value : true;
            const shortLabel = item.label.replace(/^DEMO-FA23-/, "G-");

            return (
              <g
                key={`${item.label}-${idx}`}
                className={onSelect ? "cursor-pointer" : "cursor-default"}
                onMouseEnter={() => setHoverIdx(idx)}
                onMouseLeave={() => setHoverIdx(null)}
                onClick={() => item.id && onSelect?.(item.id)}
              >
                <rect
                  x={cx - barW / 2}
                  y={y}
                  width={barW}
                  height={barH}
                  rx={7}
                  fill={meetsTarget ? `url(#bar-${gradId})` : "#94A3B8"}
                  opacity={selectedId && !isSelected ? 0.65 : 0.95}
                  stroke={isSelected ? "#172033" : "none"}
                  strokeWidth={isSelected ? 1.8 : 0}
                />
                <text
                  x={cx}
                  y={y - 6}
                  textAnchor="middle"
                  className="fill-[#172033] text-[10px] font-semibold dark:fill-slate-200"
                >
                  {Math.round(item.value)}
                  {ySuffix}
                </text>
                <text
                  x={cx}
                  y={height - 12}
                  textAnchor="middle"
                  className="fill-[#718096] text-[10.5px] font-medium dark:fill-slate-400"
                >
                  {shortLabel}
                </text>
              </g>
            );
          })}

          {targetY !== null && (
            <line
              x1={padLeft}
              x2={width - padRight}
              y1={targetY}
              y2={targetY}
              stroke="#10B981"
              strokeWidth="1.6"
              strokeDasharray="5 4"
            />
          )}
        </svg>

        {activeItem && hoverIdx !== null && (
          <div
            className="pointer-events-none absolute top-1 z-10 rounded-xl border border-[#E8ECF3] bg-white/95 px-3 py-2 text-xs shadow-popover dark:border-slate-700 dark:bg-slate-900/95"
            style={{
              left: `${Math.min(Math.max(((hoverIdx + 0.5) / Math.max(items.length, 1)) * 100, 14), 82)}%`,
              transform: "translateX(-50%)",
            }}
          >
            <p className="font-semibold text-[#172033] dark:text-white">{activeItem.label}</p>
            <p className="mt-0.5 font-semibold text-[#4F46E5] dark:text-indigo-300">
              {activeItem.value}
              {activeItem.unit ?? ySuffix}
            </p>
            {activeItem.subtitle && (
              <p className="max-w-[230px] truncate text-[11px] text-[#718096] dark:text-slate-400">
                {activeItem.subtitle}
              </p>
            )}
          </div>
        )}
      </div>
    </div>
  );
}

export function BreakdownBarListCard({
  title,
  subtitle,
  items,
}: {
  title: string;
  subtitle: string;
  items: Array<{
    label: string;
    value: number;
    tone?: "indigo" | "emerald" | "amber" | "rose" | "slate";
  }>;
}) {
  const maxVal = Math.max(...items.map((i) => i.value), 1);
  const TONE_CLS: Record<string, string> = {
    indigo: "bg-[#4F46E5]",
    emerald: "bg-[#10B981]",
    amber: "bg-[#F59E0B]",
    rose: "bg-[#EF4444]",
    slate: "bg-[#64748B]",
  };

  return (
    <div className="portal-card flex h-full flex-col justify-between p-6">
      <div>
        <h2 className="text-[15.5px] font-semibold tracking-[-0.01em] text-[#172033] dark:text-white">
          {title}
        </h2>
        <p className="mt-0.5 text-[12px] text-[#718096] dark:text-slate-400">{subtitle}</p>

        <div className="mt-5 space-y-3.5">
          {items.map((item) => {
            const pct = Math.max(item.value > 0 ? 8 : 0, Math.round((item.value / maxVal) * 100));
            return (
              <div key={item.label}>
                <div className="mb-1 flex items-center justify-between text-[12.5px]">
                  <span className="font-medium capitalize text-[#475569] dark:text-slate-300">
                    {item.label.replace(/_/g, " ")}
                  </span>
                  <span className="font-semibold text-[#172033] dark:text-white">
                    {item.value}
                  </span>
                </div>
                <div className="h-2 w-full overflow-hidden rounded-full bg-[#F1F5F9] dark:bg-slate-800">
                  <div
                    className={`h-full rounded-full transition-all duration-300 ${
                      TONE_CLS[item.tone || "indigo"]
                    }`}
                    style={{ width: `${pct}%` }}
                  />
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}
