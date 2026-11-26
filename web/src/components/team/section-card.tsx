"use client";

import type { LucideIcon } from "lucide-react";
import { createContext, useContext, type ReactNode } from "react";
import { cn } from "cn";

/**
 * The heading level of section titles below this point. The Team page uses h2 (under the
 * page's h1); the Meeting page wraps its sections in level 3, because there they sit under
 * the meeting section's own h2 ("Scorecard", "IDS", ...), and two equal h2s would be confusing.
 */
export const SectionHeadingLevel = createContext<2 | 3>(2);

type SectionCardProps = {
  /** Anchor id, e.g. "issues": links and "View" actions scroll here. */
  id: string;
  title: string;
  icon: LucideIcon;
  /** Muted text after the title, e.g. "Last 13 weeks" or the completion rate. */
  meta?: ReactNode;
  /** Right-aligned header controls (tabs, "New Issue", ...). */
  actions?: ReactNode;
  children: ReactNode;
  className?: string;
};

/**
 * The frame every Team page section uses (Scorecard, Issues, To-Dos, Rocks), so they look
 * like one family. The same sections are reused on the Meeting page.
 */
export function SectionCard({
  id,
  title,
  icon: Icon,
  meta,
  actions,
  children,
  className,
}: SectionCardProps) {
  const titleId = `${id}-title`;
  const Heading = useContext(SectionHeadingLevel) === 3 ? "h3" : "h2";

  return (
    <section
      id={id}
      aria-labelledby={titleId}
      // scroll-mt: scrolling here leaves room for the sticky 56px header.
      className={cn(
        "flex min-w-0 scroll-mt-20 flex-col rounded-xl bg-card ring-1 ring-foreground/10",
        className,
      )}
    >
      <header className="flex min-h-12 flex-wrap items-center gap-x-3 gap-y-2 border-b px-4 py-2.5">
        <Heading id={titleId} className="flex items-center gap-2 text-sm font-semibold">
          <Icon className="size-4 text-muted-foreground" aria-hidden="true" />
          {title}
        </Heading>
        {meta && <div className="min-w-0 text-xs text-muted-foreground">{meta}</div>}
        {actions && <div className="ml-auto flex flex-wrap items-center gap-2">{actions}</div>}
      </header>
      <div className="min-w-0 flex-1">{children}</div>
    </section>
  );
}
