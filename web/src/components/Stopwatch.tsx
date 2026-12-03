// Presenter stopwatch. T starts/pauses, the Reset button clears it. The time survives slide changes and a page refresh
// (sessionStorage). It turns amber when the talk runs past the current slide's planned end and red past the time limit.
import { useEffect, useState } from "react";

const KEY = "present-stopwatch";
type State = { running: boolean; startedAt: number; banked: number };

function load(): State {
  try {
    const s = JSON.parse(sessionStorage.getItem(KEY) ?? "");
    if (typeof s.banked === "number") return s;
  } catch {
    /* no saved time */
  }
  return { running: false, startedAt: 0, banked: 0 };
}

export const elapsedMs = (s: State, now: number) => s.banked + (s.running ? now - s.startedAt : 0);

export function clock(ms: number) {
  const t = Math.floor(ms / 1000);
  return `${Math.floor(t / 60)}:${String(t % 60).padStart(2, "0")}`;
}

/** "3:20–5:00" -> 300 seconds (the planned end of the slide). */
export function plannedEnd(minutes: string) {
  const end = minutes.split(/[–-]/).pop()?.trim() ?? "";
  const [m, s] = end.split(":").map(Number);
  return Number.isFinite(m) && Number.isFinite(s) ? m * 60 + s : Infinity;
}

export function Stopwatch({ slideMinutes, limitSec }: { slideMinutes: string; limitSec: number }) {
  const [st, setSt] = useState<State>(load);
  const [now, setNow] = useState(() => Date.now());

  useEffect(() => sessionStorage.setItem(KEY, JSON.stringify(st)), [st]);
  useEffect(() => {
    if (!st.running) return;
    const id = window.setInterval(() => setNow(Date.now()), 250);
    return () => window.clearInterval(id);
  }, [st.running]);

  const toggle = () => {
    const t = Date.now();
    setNow(t);
    setSt((s) => (s.running ? { running: false, startedAt: 0, banked: elapsedMs(s, t) } : { running: true, startedAt: t, banked: s.banked }));
  };
  const reset = () => {
    setNow(Date.now());
    setSt({ running: false, startedAt: 0, banked: 0 });
  };

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.metaKey || e.ctrlKey || e.altKey || e.key.toLowerCase() !== "t") return;
      toggle();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const sec = elapsedMs(st, now) / 1000;
  const state = sec >= limitSec ? "over" : sec > plannedEnd(slideMinutes) ? "behind" : "";
  const status = state === "over" ? "over time" : state === "behind" ? "behind plan for this slide" : "on plan";
  return (
    <div className={`stopwatch ${state}`} data-testid="stopwatch">
      <span className="stopwatch-time" data-testid="stopwatch-time" title={`Planned for this slide: ${slideMinutes}`} aria-label={`Elapsed ${clock(sec * 1000)}, ${status}`}>
        {clock(sec * 1000)}
        <span className="stopwatch-limit"> / {clock(limitSec * 1000)}</span>
      </span>
      <button type="button" onClick={toggle} aria-pressed={st.running} data-testid="stopwatch-toggle">
        {st.running ? "Pause (T)" : sec > 0 ? "Resume (T)" : "Start (T)"}
      </button>
      <button type="button" onClick={reset} disabled={sec === 0 && !st.running} aria-label="Reset stopwatch">
        Reset
      </button>
    </div>
  );
}
