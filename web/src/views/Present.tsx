// Presentation mode: six screens, arrow keys / buttons, progress, exit, direct links (#/present/3),
// refresh-safe. N toggles speaker notes, T starts/pauses the stopwatch. No audience interaction is required.
import { useEffect, useLayoutEffect, useMemo, useState } from "react";
import type { Data } from "../data";
import { go, parseHash } from "../router";
import { longDate } from "../format";
import { buildSlides } from "./slides";
import { Stopwatch } from "../components/Stopwatch";

export function Present({ data, n }: { data: Data; n: number }) {
  const slides = useMemo(() => buildSlides(data), [data]);
  const count = slides.length;
  const i = Math.min(Math.max(1, Number.isFinite(n) ? n : 1), count);
  const [notes, setNotes] = useState(false);
  const slide = slides[i - 1];

  useEffect(() => {
    if (String(i) !== String(n)) go(`/present/${i}`);
  }, [i, n]);

  // A layout effect attaches the keys in the same commit that shows the slide, so no key press is lost on load.
  useLayoutEffect(() => {
    // Read the current slide from the URL at key time, so fast key presses never act on a stale slide number.
    const current = () => {
      const v = Number(parseHash(window.location.hash)[1] ?? 1);
      return Math.min(Math.max(1, Number.isFinite(v) ? v : 1), count);
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.metaKey || e.ctrlKey || e.altKey) return;
      const cur = current();
      if (["ArrowRight", "PageDown", " "].includes(e.key)) {
        e.preventDefault();
        if (cur < count) go(`/present/${cur + 1}`);
      } else if (["ArrowLeft", "PageUp"].includes(e.key)) {
        e.preventDefault();
        if (cur > 1) go(`/present/${cur - 1}`);
      } else if (e.key === "Home") go("/present/1");
      else if (e.key === "End") go(`/present/${count}`);
      else if (e.key === "Escape") go("/");
      else if (e.key.toLowerCase() === "n") setNotes((v) => !v);
      else if (e.key.toLowerCase() === "f") {
        if (document.fullscreenElement) void document.exitFullscreen();
        else void document.documentElement.requestFullscreen?.().catch(() => undefined);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [count]);

  useEffect(() => {
    document.title = `${i}/${count} · ${slide.title}`;
    return () => {
      document.title = "Forecasting 2027 MLB Pitcher Strikeouts";
    };
  }, [i, count, slide.title]);

  return (
    <div className={`present${notes ? " with-notes" : ""}`} data-testid="present" data-slide={i}>
      <main className="slide" id="main" tabIndex={-1} aria-roledescription="slide" aria-label={`Slide ${i} of ${count}: ${slide.title}`}>
        <h1 className="slide-title">{slide.title}</h1>
        <div className="slide-body">{slide.body}</div>
      </main>
      {notes && (
        <aside className="notes" aria-label="Speaker notes" data-testid="notes">
          <p className="notes-time">
            Slide {i} · {slide.minutes}
          </p>
          {slide.notes}
        </aside>
      )}
      <nav className="present-bar" aria-label="Presentation controls">
        <button type="button" onClick={() => go(`/present/${i - 1}`)} disabled={i === 1} aria-label="Previous slide">
          ← Back
        </button>
        <div className="progress" role="progressbar" aria-valuemin={1} aria-valuemax={count} aria-valuenow={i} aria-label="Slide progress">
          <div className="progress-fill" style={{ width: `${(100 * i) / count}%` }} />
        </div>
        <span className="progress-text" data-testid="progress">
          {i} / {count}
        </span>
        <button type="button" onClick={() => go(`/present/${i + 1}`)} disabled={i === count} aria-label="Next slide">
          Next →
        </button>
        <Stopwatch slideMinutes={slide.minutes} limitSec={7 * 60} />
        <button type="button" onClick={() => setNotes((v) => !v)} aria-pressed={notes}>
          Notes (N)
        </button>
        <button type="button" onClick={() => go("/")} aria-label="Exit presentation">
          Exit (Esc)
        </button>
      </nav>
    </div>
  );
}

export function Notes({ data }: { data: Data }) {
  const slides = useMemo(() => buildSlides(data), [data]);
  return (
    <div className="wrap view prose notes-page" data-testid="notes-page" data-ready="1">
      <p className="no-print">
        <a href="#/present/1">← Presentation mode</a>
      </p>
      <h1>Speaker notes: Forecasting 2027 MLB Pitcher Strikeouts</h1>
      <p>
        Seven minutes, six screens. Open presentation mode at <code>#/present/1</code>; arrow keys or the buttons move between screens, N shows these notes,
        T starts or pauses the stopwatch, F toggles full screen, Esc exits. Forecast cutoff {longDate(data.meta.forecastCutoff)}.
      </p>
      <h2>Plain definitions to use</h2>
      <ul>
        <li>
          <strong>Batters faced (BF):</strong> every batter a pitcher faces is one chance.
        </li>
        <li>
          <strong>Strikeout rate (K rate):</strong> strikeouts divided by batters faced; how often a chance ends in a strikeout.
        </li>
        <li>
          <strong>Mean absolute error (MAE):</strong> the average size of a miss in strikeouts, ignoring whether the forecast was high or low.
        </li>
      </ul>
      {slides.map((s, k) => (
        <section key={s.id} className="notes-slide">
          <h2>
            {k + 1}. {s.title} <span className="muted">({s.minutes})</span>
          </h2>
          {s.notes}
        </section>
      ))}
      <h2>Offline fallback</h2>
      <ul>
        <li>
          No internet: from the project's <code>web/</code> folder run <code>npm run demo</code>. It serves the built site from the laptop and opens
          presentation mode.
        </li>
        <li>
          No laptop or browser: present from the printed slides, <code>docs/presentation/strikeout_forecast_slides.pdf</code> (also at <code>slides.pdf</code> on
          the site).
        </li>
      </ul>
    </div>
  );
}

export function PrintSlides({ data }: { data: Data }) {
  const slides = useMemo(() => buildSlides(data), [data]);
  return (
    <div className="print-deck" data-testid="print-deck" data-ready="1">
      {slides.map((s, k) => (
        <section key={s.id} className="print-slide">
          <h1 className="slide-title">{s.title}</h1>
          <div className="slide-body">{s.body}</div>
          <div className="print-foot">
            Forecasting 2027 MLB Pitcher Strikeouts · Shirin Alapati · CS 133 · {k + 1}/{slides.length}
          </div>
        </section>
      ))}
    </div>
  );
}
