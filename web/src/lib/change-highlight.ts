"use client";

import { useEffect, useRef, type RefObject } from "react";

/**
 * "Someone just changed this": a soft tint that fades out over 1.5 s.
 *
 * It is drawn as an inset box-shadow, which sits on top of the element's own background,
 * so it also works on tinted cells (on track / off track) without overriding them.
 * It's a colour fade, not movement, so it stays on under prefers-reduced-motion.
 * The Web Animations API restarts it cleanly every time, with no React state involved.
 */
export function flashElement(element: Element): void {
  element.animate(
    [
      { boxShadow: "inset 0 0 0 999px color-mix(in oklch, var(--primary) 14%, transparent)" },
      { boxShadow: "inset 0 0 0 999px transparent" },
    ],
    { duration: 1500, easing: "cubic-bezier(0.23, 1, 0.32, 1)" },
  );
}

/**
 * Scrolls to the element with `id` and flashes it. Falls back to `fallbackId` (for example
 * the Issues section when the Issue is on the other tab). Returns false if neither exists.
 */
export function revealElement(id: string, fallbackId?: string): boolean {
  const element =
    document.getElementById(id) ?? (fallbackId ? document.getElementById(fallbackId) : null);
  if (!element) return false;
  const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  element.scrollIntoView({ behavior: reduceMotion ? "auto" : "smooth", block: "center" });
  flashElement(element);
  return true;
}

/**
 * Flashes the rows or cells whose content changed after the first load.
 *
 * `entries` maps a stable key (an Issue id, or "m1:2026-11-02" for a score cell) to a
 * signature of the fields people care about (e.g. `${value}|${status}`). Elements opt in
 * with `data-change-key={key}` inside `containerRef`. Keys that are new or whose signature
 * changed since the previous `entries` flash; the first `entries` never do (that's just
 * the page loading).
 *
 * @example
 * const ref = useRef<HTMLDivElement>(null);
 * useChangeHighlight(ref, useMemo(() => new Map(issues?.map((i) => [i.id, `${i.priority}`])), [issues]));
 */
export function useChangeHighlight(
  containerRef: RefObject<HTMLElement | null>,
  entries: ReadonlyMap<string, string> | undefined,
): void {
  const previous = useRef<ReadonlyMap<string, string> | undefined>(undefined);

  useEffect(() => {
    if (!entries) return;
    const before = previous.current;
    previous.current = entries;
    const container = containerRef.current;
    if (!before || !container) return;

    for (const [key, signature] of entries) {
      if (before.get(key) === signature) continue;
      const element = container.querySelector(`[data-change-key="${CSS.escape(key)}"]`);
      if (element) flashElement(element);
    }
  }, [containerRef, entries]);
}
