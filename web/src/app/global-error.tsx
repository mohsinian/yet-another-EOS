"use client";

import { CrashState } from "@/components/common/crash-state";
import "./globals.css";

/** A crash in the root layout itself. It replaces the whole document, so it brings its own html and body. */
export default function GlobalError({ error, retry }: { error: unknown; retry: () => void }) {
  return (
    <html lang="en" className="h-full antialiased">
      <body className="flex min-h-full flex-col">
        <title>Something went wrong · yet-another-EOS</title>
        <CrashState error={error} retry={retry} />
      </body>
    </html>
  );
}
