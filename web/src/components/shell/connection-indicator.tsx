import { cn } from "@/lib/utils";
import type { ConnectionStatus } from "@/lib/realtime/use-team-events";

const LABELS: Record<ConnectionStatus, string> = {
  connecting: "Connecting…",
  live: "Live",
  reconnecting: "Reconnecting…",
};

const DOTS: Record<ConnectionStatus, string> = {
  connecting: "bg-neutral-300",
  live: "bg-emerald-500",
  reconnecting: "bg-amber-500 motion-safe:animate-pulse",
};

/** Small live-status dot in the header: green "Live", grey while connecting, pulsing amber when lost. */
export function ConnectionIndicator({ status }: { status: ConnectionStatus }) {
  return (
    <div
      role="status"
      aria-live="polite"
      className="flex items-center gap-1.5 text-xs text-muted-foreground"
    >
      <span aria-hidden="true" className={cn("size-2 rounded-full", DOTS[status])} />
      {/* sr-only below sm: the dot alone carries the status; screen readers still get the words. */}
      <span className={cn("max-sm:sr-only", status === "reconnecting" && "text-amber-700")}>
        {LABELS[status]}
      </span>
    </div>
  );
}
