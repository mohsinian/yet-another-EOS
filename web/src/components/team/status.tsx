import {
  CheckCheckIcon,
  CheckIcon,
  CircleCheckIcon,
  CircleXIcon,
  ClockIcon,
  XIcon,
  type LucideIcon,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import type { components } from "@/lib/api/schema";
import { cn } from "cn";

type ScoreStatus = components["schemas"]["ScoreCell"]["status"];
type RockStatus = components["schemas"]["Rock"]["status"];

/** Spoken form of a score status: "on track", "off track", "pending". */
export const SCORE_STATUS_TEXT: Record<ScoreStatus, string> = {
  on_track: "on track",
  off_track: "off track",
  pending: "pending",
};

const SCORE_STATUS_ICONS: Record<ScoreStatus, { Icon: LucideIcon; className: string }> = {
  on_track: { Icon: CheckIcon, className: "text-status-on-track-foreground" },
  off_track: { Icon: XIcon, className: "text-status-off-track-foreground" },
  pending: { Icon: ClockIcon, className: "text-status-pending-foreground" },
};

/**
 * The ✓ / ✗ / ◷ icon of a score cell. Unless `decorative`, it carries an sr-only
 * status text, so the status is never conveyed by colour or glyph alone.
 */
export function MeasurableStatusIcon({
  status,
  decorative = false,
  className,
}: {
  status: ScoreStatus;
  /** True when the caller already names the status (e.g. in an aria-label). */
  decorative?: boolean;
  className?: string;
}) {
  const { Icon, className: iconClassName } = SCORE_STATUS_ICONS[status];
  return (
    <span className="inline-flex items-center justify-center">
      <Icon aria-hidden="true" className={cn("size-3.5 shrink-0", iconClassName, className)} />
      {!decorative && <span className="sr-only">{SCORE_STATUS_TEXT[status]}</span>}
    </span>
  );
}

const ROCK_STATUS: Record<RockStatus, { label: string; Icon: LucideIcon; className: string }> = {
  on_track: {
    label: "On track",
    Icon: CircleCheckIcon,
    className: "bg-status-on-track text-status-on-track-foreground",
  },
  off_track: {
    label: "Off track",
    Icon: CircleXIcon,
    className: "bg-status-off-track text-status-off-track-foreground",
  },
  complete: {
    label: "Complete",
    Icon: CheckCheckIcon,
    className: "bg-primary/10 text-primary",
  },
};

/** A Rock's status as an icon + text badge (icon + text, never colour alone). */
export function RockStatusBadge({ status }: { status: RockStatus }) {
  const { label, Icon, className } = ROCK_STATUS[status];
  return (
    <Badge variant="secondary" className={className}>
      <Icon aria-hidden="true" />
      {label}
    </Badge>
  );
}

/** Lower-case status word used in sentences: "Set as on track · off track because…". */
export function rockStatusText(status: RockStatus): string {
  return status === "on_track" ? "on track" : status === "off_track" ? "off track" : "complete";
}
