import { LoaderCircleIcon } from "lucide-react";
import { cn } from "cn";

type LoadingStateProps = {
  /** Text shown next to the spinner. Without it, screen readers still get a "Loading" announcement. */
  label?: string;
  className?: string;
};

/** A centred spinner for a region whose content is still loading. */
export function LoadingState({ label, className }: LoadingStateProps) {
  return (
    <div
      role="status"
      className={cn(
        "flex items-center justify-center gap-2 py-10 text-sm text-muted-foreground",
        className,
      )}
    >
      <LoaderCircleIcon className="size-4 animate-spin" aria-hidden="true" />
      {label ?? <span className="sr-only">Loading…</span>}
    </div>
  );
}
