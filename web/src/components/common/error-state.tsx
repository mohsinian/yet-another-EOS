import { CircleAlertIcon, LoaderCircleIcon } from "lucide-react";
import type { ReactNode } from "react";
import { Button } from "@/components/ui/button";
import { cn } from "cn";

type ErrorStateProps = {
  /** Short headline, e.g. "Can't reach the API". */
  title: string;
  /** One sentence of detail; usually the error message. */
  message?: string;
  /** When set, shows a Retry button that calls it. */
  onRetry?: () => void;
  /** True while a retry is running: the button shows a spinner and is disabled. */
  isRetrying?: boolean;
  /** Replaces the Retry button with something else, for example a link. */
  action?: ReactNode;
  className?: string;
};

/** A centred block for a region that could not load. */
export function ErrorState({
  title,
  message,
  onRetry,
  isRetrying = false,
  action,
  className,
}: ErrorStateProps) {
  return (
    <div
      role="alert"
      className={cn(
        "flex flex-col items-center justify-center gap-2 px-6 py-10 text-center",
        className,
      )}
    >
      <div
        className="flex size-10 items-center justify-center rounded-full bg-destructive/10 text-destructive"
        aria-hidden="true"
      >
        <CircleAlertIcon className="size-5" />
      </div>
      <p className="text-sm font-semibold">{title}</p>
      {message && <p className="max-w-sm text-sm text-muted-foreground">{message}</p>}
      {onRetry && (
        <Button variant="outline" size="sm" className="mt-2" onClick={onRetry} disabled={isRetrying}>
          {isRetrying && <LoaderCircleIcon className="animate-spin" aria-hidden="true" />}
          Retry
        </Button>
      )}
      {!onRetry && action}
    </div>
  );
}
