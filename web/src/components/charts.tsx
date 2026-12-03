// Hand-written SVG charts. Colour identifies a forecast variant only (validated palette:
// model D blue, baseline A orange, B aqua, C yellow); roles are shown by position and text.
// Every chart has a text summary (aria-label) and a table elsewhere on the page.
import { useEffect, useRef, useState, type ReactNode } from "react";
import type { AccuracyRow, GroupRow, SeasonLine } from "../data";
import { k1, int, pct, signed } from "../format";

export const COLORS = { D: "#257de0", A: "#f47230", B: "#00b894", C: "#f2a600" } as const;
export const INK = "#191919";
export const INK2 = "#666666";
export const GRID = "#e7e7e7";
export const AXIS = "#c2c2c2";
export const NEUTRAL = "#8a8a8a";

export function useWidth<T extends HTMLElement>(fallback = 640): [React.RefObject<T | null>, number] {
  const ref = useRef<T | null>(null);
  const [w, setW] = useState(fallback);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const ro = new ResizeObserver((entries) => {
      const cw = entries[0]?.contentRect.width;
      if (cw && Math.abs(cw - w) > 1) setW(cw);
    });
    ro.observe(el);
    setW(el.getBoundingClientRect().width || fallback);
    return () => ro.disconnect();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  return [ref, w];
}

const lin = (d0: number, d1: number, r0: number, r1: number) => (v: number) => r0 + ((v - d0) / (d1 - d0 || 1)) * (r1 - r0);

function niceTicks(max: number, count = 5): number[] {
  if (max <= 0) return [0];
  const raw = max / count;
  const mag = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => s >= raw) ?? raw;
  const out: number[] = [];
  for (let v = 0; v <= max + 1e-9; v += step) out.push(Math.round(v * 1000) / 1000);
  return out;
}

interface Tip {
  x: number;
  y: number;
  content: ReactNode;
}

function TipBox({ tip, width }: { tip: Tip | null; width: number }) {
  if (!tip) return null;
  const left = Math.min(Math.max(tip.x + 12, 4), width - 230);
  return (
    <div className="tip" role="status" style={{ left, top: Math.max(tip.y - 10, 0) }}>
      {tip.content}
    </div>
  );
}

// ------------------------------------------------------------------ predicted vs actual

export function PredVsActual({
  rows,
  variant,
  highlight = [],
  onSelect,
  height = 420,
}: {
  rows: AccuracyRow[];
  variant: "A" | "D";
  highlight?: { pid: string; label: string }[];
  onSelect?: (pid: string) => void;
  height?: number;
}) {
  const [ref, width] = useWidth<HTMLDivElement>();
  const [tip, setTip] = useState<Tip | null>(null);
  const side = Math.max(240, Math.min(width, height));
  const m = { l: 48, r: 14, t: 14, b: 44 };
  const max = Math.max(10, ...rows.map((r) => Math.max(r.actualK, r.A, r.D))) * 1.04;
  const x = lin(0, max, m.l, side - m.r);
  const y = lin(0, max, side - m.b, m.t);
  const ticks = niceTicks(max, 5);
  const color = COLORS[variant];
  const label = variant === "D" ? "model" : "baseline";
  const hl = new Map(highlight.map((h) => [h.pid, h.label]));
  const errs = rows.reduce((s, r) => s + Math.abs(r[variant] - r.actualK), 0) / (rows.length || 1);
  return (
    <div ref={ref} className="chart" style={{ position: "relative" }}>
      <svg
        width={side}
        height={side}
        role="img"
        aria-label={`Scatter plot of ${rows.length} pitchers: ${label} forecast on the horizontal axis, actual 2026 strikeouts on the vertical axis, equal scales from 0 to ${Math.round(max)}, with a diagonal line for a perfect forecast. Mean absolute error ${k1(errs)} strikeouts.`}
        onMouseLeave={() => setTip(null)}
      >
        {ticks.map((t) => (
          <g key={t}>
            <line x1={x(t)} x2={x(t)} y1={m.t} y2={side - m.b} stroke={GRID} />
            <line x1={m.l} x2={side - m.r} y1={y(t)} y2={y(t)} stroke={GRID} />
            <text x={x(t)} y={side - m.b + 16} textAnchor="middle" className="tick">
              {t}
            </text>
            <text x={m.l - 6} y={y(t) + 4} textAnchor="end" className="tick">
              {t}
            </text>
          </g>
        ))}
        <line x1={x(0)} y1={y(0)} x2={x(max)} y2={y(max)} stroke={INK2} strokeDasharray="4 3" />
        <text x={x(max * 0.9)} y={y(max * 0.9) - 6} textAnchor="end" className="annot" transform={`rotate(-45 ${x(max * 0.9)} ${y(max * 0.9) - 6})`}>
          perfect forecast
        </text>
        {rows.map((r) => (
          <circle
            key={r.pid}
            cx={x(r[variant])}
            cy={y(r.actualK)}
            r={hl.has(r.pid) ? 5.5 : 3.2}
            fill={hl.has(r.pid) ? INK : color}
            fillOpacity={hl.has(r.pid) ? 1 : 0.55}
            stroke={hl.has(r.pid) ? "#fff" : "none"}
            strokeWidth={1.5}
            style={{ cursor: onSelect ? "pointer" : "default" }}
            onMouseEnter={() =>
              setTip({
                x: x(r[variant]),
                y: y(r.actualK),
                content: (
                  <>
                    <strong>{r.name}</strong>
                    <br />
                    {label === "model" ? "Model" : "Baseline"} forecast {k1(r[variant])} K
                    <br />
                    Actual {int(r.actualK)} K{r.status === "verified_zero" ? " (did not pitch)" : ""}
                  </>
                ),
              })
            }
            onClick={() => onSelect?.(r.pid)}
          />
        ))}
        {highlight.map((h) => {
          const r = rows.find((q) => q.pid === h.pid);
          if (!r) return null;
          const px = x(r[variant]);
          const py = y(r.actualK);
          const right = px < side * 0.6;
          return (
            <text key={h.pid} x={px + (right ? 9 : -9)} y={py - 8} textAnchor={right ? "start" : "end"} className="annot strong halo">
              {h.label}
            </text>
          );
        })}
        <text x={(m.l + side - m.r) / 2} y={side - 8} textAnchor="middle" className="axis-label">
          {variant === "D" ? "Model" : "Baseline"} forecast (strikeouts)
        </text>
        <text x={14} y={(m.t + side - m.b) / 2} textAnchor="middle" className="axis-label" transform={`rotate(-90 14 ${(m.t + side - m.b) / 2})`}>
          Actual 2026 strikeouts
        </text>
      </svg>
      <TipBox tip={tip} width={width} />
    </div>
  );
}

// ------------------------------------------------------------------ dumbbell (error by group)

export function Dumbbell({ rows, labelKey, big = false }: { rows: GroupRow[]; labelKey: "role" | "experience_band"; big?: boolean }) {
  const [ref, width] = useWidth<HTMLDivElement>();
  const w = Math.max(width, 280);
  const ml = big ? 150 : 118;
  const mr = big ? 300 : 190;
  // When the improvement text does not fit to the right, print it under each row instead.
  const wide = w - ml - mr >= (big ? 260 : 200);
  const rowH = (big ? 72 : 46) + (wide ? 0 : big ? 26 : 18);
  const m = { l: ml, r: wide ? mr : 16, t: big ? 34 : 26, b: big ? 52 : 40 };
  const h = m.t + m.b + rows.length * rowH;
  const max = Math.max(...rows.map((r) => Math.max(r.mae_A, r.mae_D))) * 1.1;
  const x = lin(0, max, m.l, w - m.r);
  const ticks = niceTicks(max, 4);
  return (
    <div ref={ref} className="chart">
      <svg
        width={w}
        height={h}
        role="img"
        aria-label={`Mean absolute error by ${labelKey === "role" ? "role" : "experience"}: ${rows
          .map((r) => `${r[labelKey]} (n=${r.n}) baseline ${k1(r.mae_A)}, model ${k1(r.mae_D)}`)
          .join("; ")}.`}
      >
        {ticks.map((t) => (
          <g key={t}>
            <line x1={x(t)} x2={x(t)} y1={m.t - 6} y2={h - m.b} stroke={GRID} />
            <text x={x(t)} y={h - m.b + 16} textAnchor="middle" className="tick">
              {t}
            </text>
          </g>
        ))}
        <text x={(m.l + w - m.r) / 2} y={h - 6} textAnchor="middle" className="axis-label">
          Mean absolute error, strikeouts (lower is better)
        </text>
        {rows.map((r, i) => {
          const cy = m.t + i * rowH + rowH / 2;
          const op = r.small_group ? 0.45 : 1;
          return (
            <g key={String(r[labelKey])}>
              <text x={m.l - 10} y={cy - 2} textAnchor="end" className="row-label">
                {String(r[labelKey])}
              </text>
              <text x={m.l - 10} y={cy + (big ? 20 : 13)} textAnchor="end" className="tick">
                n = {r.n}
              </text>
              <line x1={x(r.mae_D)} x2={x(r.mae_A)} y1={cy} y2={cy} stroke={AXIS} strokeWidth={2.5} />
              <circle cx={x(r.mae_A)} cy={cy} r={big ? 11 : 8} fill={COLORS.A} opacity={op} stroke="#fff" strokeWidth={1.5} />
              <circle cx={x(r.mae_D)} cy={cy} r={big ? 7.5 : 5.5} fill={COLORS.D} opacity={op} stroke="#fff" strokeWidth={1.5} />
              <text x={wide ? w - m.r + 10 : m.l} y={wide ? cy + 4 : cy + (big ? 32 : 24)} className="annot">
                {wide ? "" : "improvement "}
                {signed(r.mean_improvement)} K [{signed(r.improvement_ci95[0])}, {signed(r.improvement_ci95[1])}]{r.small_group ? " · too few" : ""}
              </text>
              {i === 0 && (
                <>
                  <text x={x(r.mae_D) - 4} y={cy - (big ? 18 : 12)} textAnchor="end" className="annot">
                    model
                  </text>
                  <text x={x(r.mae_A) + 4} y={cy - (big ? 18 : 12)} textAnchor="start" className="annot">
                    baseline
                  </text>
                </>
              )}
            </g>
          );
        })}
        {wide && (
          <text x={w - m.r + 10} y={m.t - 10} className="tick">
            improvement, 95% CI
          </text>
        )}
      </svg>
    </div>
  );
}

// ------------------------------------------------------------------ four variants by period

export interface PeriodBars {
  label: string;
  sub: string;
  n: number;
  values: { A: number; B: number; C: number; D: number };
  note?: string;
}

const VARIANT_NAMES = { A: "A · previous season", B: "B · new workload × previous rate", C: "C · previous workload × new rate", D: "D · full model" };

export function VariantBars({ periods }: { periods: PeriodBars[] }) {
  const [ref, width] = useWidth<HTMLDivElement>();
  const w = Math.max(width, 300);
  const h = 300;
  const m = { l: 44, r: 10, t: 22, b: 62 };
  const max = Math.max(...periods.flatMap((p) => Object.values(p.values))) * 1.15;
  const y = lin(0, max, h - m.b, m.t);
  const groupW = (w - m.l - m.r) / periods.length;
  const barW = Math.min(46, (groupW - 24) / 4);
  const keys = ["A", "B", "C", "D"] as const;
  return (
    <div ref={ref} className="chart">
      <ul className="legend" aria-hidden="true">
        {keys.map((k) => (
          <li key={k}>
            <span className="swatch" style={{ background: COLORS[k] }} />
            {VARIANT_NAMES[k]}
          </li>
        ))}
      </ul>
      <svg
        width={w}
        height={h}
        role="img"
        aria-label={`Mean absolute error of four forecast variants by period. ${periods
          .map((p) => `${p.label} ${p.sub}: A ${k1(p.values.A)}, B ${k1(p.values.B)}, C ${k1(p.values.C)}, D ${k1(p.values.D)}`)
          .join(". ")}.`}
      >
        {niceTicks(max, 4).map((t) => (
          <g key={t}>
            <line x1={m.l} x2={w - m.r} y1={y(t)} y2={y(t)} stroke={GRID} />
            <text x={m.l - 6} y={y(t) + 4} textAnchor="end" className="tick">
              {t}
            </text>
          </g>
        ))}
        {periods.map((p, i) => {
          const gx = m.l + i * groupW + (groupW - 4 * barW - 6) / 2;
          return (
            <g key={p.label}>
              {keys.map((k, j) => {
                const bx = gx + j * (barW + 2);
                const v = p.values[k];
                return (
                  <g key={k}>
                    <rect x={bx} y={y(v)} width={barW} height={y(0) - y(v)} fill={COLORS[k]} rx={3} />
                    <text x={bx + barW / 2} y={y(v) - 4} textAnchor="middle" className="tick strong">
                      {k1(v)}
                    </text>
                  </g>
                );
              })}
              <text x={m.l + i * groupW + groupW / 2} y={h - m.b + 18} textAnchor="middle" className="row-label">
                {p.label}
              </text>
              <text x={m.l + i * groupW + groupW / 2} y={h - m.b + 34} textAnchor="middle" className="tick">
                {p.sub} · n = {int(p.n)}
              </text>
              {p.note && (
                <text x={m.l + i * groupW + groupW / 2} y={h - m.b + 50} textAnchor="middle" className="tick">
                  {p.note}
                </text>
              )}
            </g>
          );
        })}
        <line x1={m.l} x2={w - m.r} y1={y(0)} y2={y(0)} stroke={AXIS} />
      </svg>
    </div>
  );
}

// ------------------------------------------------------------------ pitcher history (three small charts, one per quantity)

export interface Projection {
  season: number;
  bf: number;
  rate: number;
  k: number;
  lo?: number;
  hi?: number;
  label: string;
}

function MiniBars({
  title,
  points,
  value,
  proj,
  fmt,
  range,
  width,
}: {
  title: string;
  points: SeasonLine[];
  value: (p: SeasonLine) => number | null;
  proj?: { v: number; lo?: number; hi?: number; season: number; label: string };
  fmt: (v: number) => string;
  range?: boolean;
  width: number;
}) {
  const h = 150;
  const m = { l: 40, r: 8, t: 22, b: 24 };
  const seasons = points.map((p) => p.season);
  if (proj) seasons.push(proj.season);
  const vals = points.map(value).filter((v): v is number => v != null);
  const max = Math.max(1e-6, ...vals, proj?.hi ?? proj?.v ?? 0) * 1.12;
  const n = seasons.length;
  const bw = Math.min(34, (width - m.l - m.r) / Math.max(n, 1) - 6);
  const x = (i: number) => m.l + (i + 0.5) * ((width - m.l - m.r) / Math.max(n, 1));
  const y = lin(0, max, h - m.b, m.t);
  const isRate = !!range && !proj?.lo;
  return (
    <svg width={width} height={h} role="img" aria-label={`${title} by season: ${points.map((p) => `${p.season} ${value(p) == null ? "none" : fmt(value(p)!)}`).join(", ")}${proj ? `; ${proj.label} ${fmt(proj.v)}` : ""}.`}>
      <text x={0} y={13} className="row-label">
        {title}
      </text>
      {niceTicks(max, 3).map((t) => (
        <g key={t}>
          <line x1={m.l} x2={width - m.r} y1={y(t)} y2={y(t)} stroke={GRID} />
          <text x={m.l - 5} y={y(t) + 4} textAnchor="end" className="tick">
            {fmt(t)}
          </text>
        </g>
      ))}
      {points.map((p, i) => {
        const v = value(p);
        if (v == null)
          return (
            <text key={p.season} x={x(i)} y={y(0) - 4} textAnchor="middle" className="tick">
              –
            </text>
          );
        return isRate ? (
          <circle key={p.season} cx={x(i)} cy={y(v)} r={4.5} fill={INK} />
        ) : (
          <rect key={p.season} x={x(i) - bw / 2} y={y(v)} width={bw} height={Math.max(0, y(0) - y(v))} fill={NEUTRAL} rx={3} />
        );
      })}
      {proj && (
        <g>
          {proj.lo != null && proj.hi != null && (
            <line x1={x(n - 1)} x2={x(n - 1)} y1={y(proj.lo)} y2={y(proj.hi)} stroke={COLORS.D} strokeWidth={2} />
          )}
          {isRate ? (
            <circle cx={x(n - 1)} cy={y(proj.v)} r={5} fill="#fff" stroke={COLORS.D} strokeWidth={2.5} />
          ) : (
            <rect x={x(n - 1) - bw / 2} y={y(proj.v)} width={bw} height={Math.max(0, y(0) - y(proj.v))} fill={COLORS.D} fillOpacity={0.18} stroke={COLORS.D} strokeWidth={2} rx={3} />
          )}
        </g>
      )}
      <line x1={m.l} x2={width - m.r} y1={y(0)} y2={y(0)} stroke={AXIS} />
      {seasons.map((s, i) => (
        <text key={s} x={x(i)} y={h - 8} textAnchor="middle" className={`tick${proj && i === n - 1 ? " strong" : ""}`}>
          {proj && i === n - 1 ? `${s}*` : String(s).slice(2).padStart(3, "'")}
        </text>
      ))}
    </svg>
  );
}

export function History({ points, proj }: { points: SeasonLine[]; proj?: Projection }) {
  const [ref, width] = useWidth<HTMLDivElement>();
  const cols = width > 760 ? 3 : 1;
  const w = cols === 3 ? (width - 32) / 3 : width;
  return (
    <div ref={ref} className="history" style={{ gridTemplateColumns: `repeat(${cols}, 1fr)` }}>
      <MiniBars title="Batters faced (chances)" points={points} value={(p) => p.bf} width={w} fmt={(v) => int(v)} proj={proj && { v: proj.bf, season: proj.season, label: proj.label }} />
      <MiniBars
        title="Strikeout rate (how often)"
        points={points}
        value={(p) => p.rate}
        width={w}
        fmt={(v) => pct(v, 0)}
        range
        proj={proj && { v: proj.rate, season: proj.season, label: proj.label }}
      />
      <MiniBars
        title="Strikeouts"
        points={points}
        value={(p) => p.k}
        width={w}
        fmt={(v) => int(v)}
        proj={proj && { v: proj.k, lo: proj.lo, hi: proj.hi, season: proj.season, label: proj.label }}
      />
    </div>
  );
}

// ------------------------------------------------------------------ range bar (80% interval)

export function RangeBar({ lo, hi, mid, max, width = 150, label }: { lo: number; hi: number; mid: number; max: number; width?: number; label?: string }) {
  const x = lin(0, max, 4, width - 4);
  return (
    <svg width={width} height={16} role="img" aria-label={label ?? `80% range ${k1(lo)} to ${k1(hi)}, forecast ${k1(mid)}`}>
      <line x1={x(0)} x2={x(max)} y1={8} y2={8} stroke={GRID} strokeWidth={2} />
      <line x1={x(lo)} x2={x(hi)} y1={8} y2={8} stroke={COLORS.D} strokeWidth={3} strokeLinecap="round" opacity={0.45} />
      <circle cx={x(mid)} cy={8} r={4.5} fill={COLORS.D} stroke="#fff" strokeWidth={1.2} />
    </svg>
  );
}

// ------------------------------------------------------------------ miss decomposition

export function MissBar({ workload, rate, total }: { workload: number; rate: number | null; total: number }) {
  const [ref, width] = useWidth<HTMLDivElement>();
  const w = Math.max(280, width);
  const parts = [
    { key: "workload", v: workload, label: "workload part" },
    { key: "rate", v: rate ?? 0, label: rate == null ? "rate part (undefined: did not pitch)" : "rate part" },
  ];
  const span = Math.max(5, Math.abs(workload) + Math.abs(rate ?? 0), Math.abs(total)) * 1.15;
  const x = lin(-span, span, 10, w - 10);
  let cursor = 0;
  return (
    <div ref={ref} className="chart">
      <svg width={w} height={78} role="img" aria-label={`Miss of ${signed(total)} strikeouts: workload part ${signed(workload)}, rate part ${rate == null ? "undefined" : signed(rate)}.`}>
        <line x1={x(0)} x2={x(0)} y1={6} y2={58} stroke={INK} />
        {parts.map((p, i) => {
          const a = cursor;
          cursor += p.v;
          const x0 = x(Math.min(a, cursor));
          const x1 = x(Math.max(a, cursor));
          return (
            <g key={p.key}>
              <rect x={x0} y={14 + i * 22} width={Math.max(1, x1 - x0)} height={16} rx={3} fill={i === 0 ? NEUTRAL : INK2} />
              <text x={p.v < 0 ? x0 - 6 : x1 + 6} y={26 + i * 22} textAnchor={p.v < 0 ? "end" : "start"} className="tick strong">
                {p.label} {rate == null && i === 1 ? "" : signed(p.v)}
              </text>
            </g>
          );
        })}
        <text x={x(-span) + 2} y={74} className="tick">
          ← forecast too high
        </text>
        <text x={x(span) - 2} y={74} textAnchor="end" className="tick">
          forecast too low →
        </text>
      </svg>
    </div>
  );
}
