"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { LoaderCircleIcon } from "lucide-react";
import { useState } from "react";
import { useForm, useWatch } from "react-hook-form";
import { toast } from "sonner";
import { z } from "zod";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { errorMessage } from "@/lib/api/errors";
import type { components } from "@/lib/api/schema";
import { useSolveIssue } from "@/lib/queries/issues";
import { CharacterCounter } from "./new-issue-dialog";

type Issue = components["schemas"]["Issue"];

const NOTE_LIMIT = 2000;

const solveIssueSchema = z.object({
  resolutionNote: z
    .string()
    .trim()
    .min(1, "Write what the team decided")
    .max(NOTE_LIMIT, "Keep it under 2000 characters"),
});

type SolveIssueValues = z.infer<typeof solveIssueSchema>;

type SolveIssueDialogProps = {
  teamId: string;
  issue: Issue;
  open: boolean;
  onOpenChange: (open: boolean) => void;
};

/** Solves the Issue with a resolution note (`POST …/issues/{id}/solve`). */
export function SolveIssueDialog({ teamId, issue, open, onOpenChange }: SolveIssueDialogProps) {
  const solveIssue = useSolveIssue(teamId);
  const [serverError, setServerError] = useState<string | null>(null);
  const form = useForm<SolveIssueValues>({
    resolver: zodResolver(solveIssueSchema),
    defaultValues: { resolutionNote: "" },
  });

  const note = useWatch({ control: form.control, name: "resolutionNote" });
  const noteError = form.formState.errors.resolutionNote;

  // Closing (cancel, Esc, backdrop, success) starts the next open with a clean form.
  function handleOpenChange(next: boolean) {
    if (!next) {
      form.reset();
      setServerError(null);
    }
    onOpenChange(next);
  }

  function handleSubmit(values: SolveIssueValues) {
    setServerError(null);
    solveIssue.mutate(
      { issueId: issue.id, resolutionNote: values.resolutionNote },
      {
        onSuccess: () => {
          toast.success("Issue solved");
          handleOpenChange(false);
        },
        // A 409 (solved by someone else meanwhile) surfaces here as the server's message.
        onError: (error) => setServerError(errorMessage(error)),
      },
    );
  }

  return (
    <Dialog open={open} onOpenChange={handleOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Solve Issue</DialogTitle>
          <DialogDescription className="break-words">{issue.title}</DialogDescription>
        </DialogHeader>
        <form
          onSubmit={form.handleSubmit(handleSubmit)}
          noValidate
          className="grid gap-4"
        >
          <div className="grid gap-2">
            <Label htmlFor="solve-issue-note">Resolution note</Label>
            <Textarea
              id="solve-issue-note"
              placeholder="What did the team decide?"
              autoFocus
              rows={3}
              aria-invalid={noteError ? true : undefined}
              aria-describedby={noteError ? "solve-issue-note-error" : undefined}
              onKeyDown={(event) => {
                if ((event.ctrlKey || event.metaKey) && event.key === "Enter") {
                  event.preventDefault();
                  form.handleSubmit(handleSubmit)();
                }
              }}
              {...form.register("resolutionNote")}
            />
            <CharacterCounter value={note} max={NOTE_LIMIT} />
            {noteError && (
              <p id="solve-issue-note-error" className="text-xs text-destructive">
                {noteError.message}
              </p>
            )}
          </div>
          <p className="text-xs text-muted-foreground">Solved Issues can&apos;t be reopened.</p>
          {serverError && (
            <p role="alert" className="text-sm text-destructive">
              {serverError}
            </p>
          )}
          <DialogFooter>
            <DialogClose render={<Button variant="outline" type="button" />}>Cancel</DialogClose>
            <Button type="submit" disabled={solveIssue.isPending}>
              {solveIssue.isPending && <LoaderCircleIcon className="animate-spin" aria-hidden="true" />}
              Solve Issue
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
