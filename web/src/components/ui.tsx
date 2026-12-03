import { useMemo, useState, type ReactNode } from "react";
import type { Meta } from "../data";
import { longDate } from "../format";

export function Header({ route, meta }: { route: string[]; meta: Meta | null }) {
  const at = route[0] ?? "";
  const items = [
    { href: "#/", key: "", label: "Overview" },
    { href: "#/accuracy", key: "accuracy", label: "2026 accuracy" },
    { href: "#/forecasts", key: "forecasts", label: "2027 forecasts" },
    { href: "#/methods", key: "methods", label: "Methods & data" },
  ];
  return (
    <header className="site-header">
      <a className="skip" href="#main" onClick={(e) => { e.preventDefault(); document.getElementById("main")?.focus(); }}>
        Skip to content
      </a>
      <div className="wrap header-row">
        <div className="brand">
          <a href="#/" className="brand-title">
            Forecasting 2027 MLB Pitcher Strikeouts
          </a>
          <span className="brand-sub">
            {meta ? `Forecast cutoff ${longDate(meta.forecastCutoff)}` : " "}
          </span>
        </div>
        <nav aria-label="Main">
          <ul className="nav">
            {items.map((i) => (
              <li key={i.key}>
                <a href={i.href} aria-current={at === i.key ? "page" : undefined}>
                  {i.label}
                </a>
              </li>
            ))}
            <li>
              <a href="#/present/1" className="present-link">
                Present ▸
              </a>
            </li>
          </ul>
        </nav>
      </div>
    </header>
  );
}

export function Footer({ meta }: { meta: Meta | null }) {
  return (
    <footer className="site-footer">
      <div className="wrap footer-grid">
        <div>
          <p>
            <strong>Shirin Alapati</strong> · CS 133 Introduction to Data Visualization · San José State University
          </p>
          <p>
            Data: Lahman Baseball Database (SABR, CC BY-SA 3.0) for seasons through 2025; MLB Stats API (MLB Advanced Media; individual,
            non-commercial use) for 2026; Chadwick Baseball Bureau register (ODC-By) for player IDs. Season statistics shown are for
            evaluation and education only.
          </p>
          {meta && (
            <p className="muted">
              Forecasts issued {longDate(meta.forecastCutoff)} · run {meta.runId} · 2026 forecasts frozen in commit {meta.frozenCommit} · site build {__BUILD_SHA__}
            </p>
          )}
        </div>
        <ul className="footer-links">
          <li>
            <a href="https://shirin-sports-analytics-lab.vercel.app/">← Sports Analytics Lab</a>
          </li>
          <li>
            <a href="./report.pdf">Report (PDF)</a>
          </li>
          <li>
            <a href="https://github.com/shirinalapati/MLB-Strikeout-Forecast-Lab">Source code</a>
          </li>
          <li>
            <a href="#/methods">Sources, cutoff & limitations</a>
          </li>
        </ul>
      </div>
    </footer>
  );
}

export function Stat({ label, value, sub, accent }: { label: string; value: ReactNode; sub?: ReactNode; accent?: "D" | "A" }) {
  return (
    <div className={`stat${accent ? ` stat-${accent}` : ""}`}>
      <div className="stat-label">{label}</div>
      <div className="stat-value">{value}</div>
      {sub && <div className="stat-sub">{sub}</div>}
    </div>
  );
}

export function Segmented<T extends string>({
  label,
  value,
  options,
  onChange,
}: {
  label: string;
  value: T;
  options: { value: T; label: string }[];
  onChange: (v: T) => void;
}) {
  return (
    <div className="segmented" role="group" aria-label={label}>
      <span className="seg-label">{label}</span>
      {options.map((o) => (
        <button key={o.value} type="button" aria-pressed={value === o.value} onClick={() => onChange(o.value)}>
          {o.label}
        </button>
      ))}
    </div>
  );
}

export interface Column<T> {
  key: string;
  label: string;
  value: (r: T) => number | string | null;
  render?: (r: T) => ReactNode;
  numeric?: boolean;
  title?: string;
  hideSm?: boolean;
}

export function SortTable<T>({
  rows,
  columns,
  initialSort,
  rowKey,
  caption,
  pageSize = 25,
  testId,
}: {
  rows: T[];
  columns: Column<T>[];
  initialSort: { key: string; dir: "asc" | "desc" };
  rowKey: (r: T) => string;
  caption: string;
  pageSize?: number;
  testId?: string;
}) {
  const [sort, setSort] = useState(initialSort);
  const [page, setPage] = useState(0);
  const sorted = useMemo(() => {
    const col = columns.find((c) => c.key === sort.key) ?? columns[0];
    const out = [...rows];
    out.sort((a, b) => {
      const va = col.value(a);
      const vb = col.value(b);
      if (va == null && vb == null) return 0;
      if (va == null) return 1;
      if (vb == null) return -1;
      const c = typeof va === "number" && typeof vb === "number" ? va - vb : String(va).localeCompare(String(vb));
      return sort.dir === "asc" ? c : -c;
    });
    return out;
  }, [rows, columns, sort]);
  const pages = Math.max(1, Math.ceil(sorted.length / pageSize));
  const p = Math.min(page, pages - 1);
  const shown = sorted.slice(p * pageSize, (p + 1) * pageSize);
  const toggle = (key: string, numeric?: boolean) => {
    setPage(0);
    setSort((s) => (s.key === key ? { key, dir: s.dir === "asc" ? "desc" : "asc" } : { key, dir: numeric ? "desc" : "asc" }));
  };
  return (
    <div className="table-wrap">
      <table data-testid={testId}>
        <caption className="sr-only">{caption}</caption>
        <thead>
          <tr>
            {columns.map((c) => (
              <th key={c.key} scope="col" aria-sort={sort.key === c.key ? (sort.dir === "asc" ? "ascending" : "descending") : "none"} className={[c.numeric ? "num" : "", c.hideSm ? "hide-sm" : ""].join(" ").trim() || undefined} title={c.title}>
                <button type="button" onClick={() => toggle(c.key, c.numeric)}>
                  {c.label}
                  <span aria-hidden="true" className="sort-mark">
                    {sort.key === c.key ? (sort.dir === "asc" ? " ▲" : " ▼") : ""}
                  </span>
                </button>
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {shown.map((r) => (
            <tr key={rowKey(r)}>
              {columns.map((c) => (
                <td key={c.key} className={[c.numeric ? "num" : "", c.hideSm ? "hide-sm" : ""].join(" ").trim() || undefined}>
                  {c.render ? c.render(r) : (c.value(r) ?? "–")}
                </td>
              ))}
            </tr>
          ))}
          {shown.length === 0 && (
            <tr>
              <td colSpan={columns.length} className="empty">
                No pitchers match these filters.
              </td>
            </tr>
          )}
        </tbody>
      </table>
      <div className="pager">
        <span>
          {sorted.length === 0 ? "0 rows" : `Rows ${p * pageSize + 1}–${Math.min(sorted.length, (p + 1) * pageSize)} of ${sorted.length}`}
        </span>
        <button type="button" onClick={() => setPage(Math.max(0, p - 1))} disabled={p === 0}>
          ← Previous
        </button>
        <button type="button" onClick={() => setPage(Math.min(pages - 1, p + 1))} disabled={p >= pages - 1}>
          Next →
        </button>
      </div>
    </div>
  );
}

export function Loading() {
  return (
    <div className="wrap loading" role="status">
      Loading forecasts…
    </div>
  );
}
