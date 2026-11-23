import { InboxIcon } from "lucide-react";
import type { ReactNode } from "react";
import { cn } from "cn";

type EmptyStateProps = {
  title: string;
  /** One sentence explaining what to do next. */
  message?: string;
  /** The way out, for example a button that creates the first item. */
  action?: ReactNode;
  icon?: ReactNode;
  className?: string;
};

/** A centred block for a region that loaded but has nothing to show. */
export function EmptyState({ title, message, action, icon, className }: EmptyStateProps) {
  return (
    <div
      className={cn(
        "flex flex-col items-center justify-center gap-2 px-6 py-10 text-center",
        className,
      )}
    >
      <div
        className="flex size-10 items-center justify-center rounded-full bg-muted text-muted-foreground"
        aria-hidden="true"
      >
        {icon ?? <InboxIcon className="size-5" />}
      </div>
      <p className="text-sm font-medium">{title}</p>
      {message && <p className="max-w-sm text-sm text-muted-foreground">{message}</p>}
      {action}
    </div>
  );
}
