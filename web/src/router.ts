// Hash routing: direct links and refreshes work on any static host and from a local preview,
// with no server rewrites. Routes: #/, #/accuracy[/pid], #/forecasts[/pid], #/methods,
// #/present/1-6, #/notes, #/print-slides.
import { useEffect, useState } from "react";

export function parseHash(hash: string): string[] {
  const path = hash.replace(/^#\/?/, "").split("?")[0];
  return path.split("/").filter(Boolean).map(decodeURIComponent);
}

export function useRoute(): string[] {
  const [route, setRoute] = useState(() => parseHash(window.location.hash));
  useEffect(() => {
    const on = () => setRoute(parseHash(window.location.hash));
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);
  return route;
}

export function go(path: string): void {
  window.location.hash = path.startsWith("#") ? path : `#${path}`;
}
