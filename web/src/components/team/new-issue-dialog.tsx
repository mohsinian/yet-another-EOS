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
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { errorMessage } from "@/lib/api/errors";
import { useCreateIssue } from "@/lib/queries/issues";
import { useTeam } from "@/lib/queries/team";
import { PRIORITY_OPTIONS, PRIORITY_VALUES, type PriorityValue } from "./priority-select";

const TITLE_LIMIT = 200;

const newIssueSchema = z.object({
  title: z
    .string()
    .trim()
    .min(1, "Enter a title")
    .max(TITLE_LIMIT, "Keep it under 200 characters"),
  priority: z.enum(PRIORITY_VALUES),
});

type NewIssueValues = z.infer<typeof newIssueSchema>;

type NewIssueDialogProps = {
  teamId: string;
  open: boolean;
  onOpenChange: (open: boolean) => void;
};

/** value -> label, so `<SelectValue>` shows "No priority" instead of the raw "none". */
const PRIORITY_ITEMS = Object.fromEntries(
  PRIORITY_OPTIONS.map((option) => [option.value, option.label]),
);

/** Creates an Issue owned by the signed-in user (`POST …/issues`). */
export function NewIssueDialog({ teamId, open, onOpenChange }: NewIssueDialogProps) {
  const team = useTeam(teamId);
  const createIssue = useCreateIssue(teamId);
  const [serverError, setServerError] = useState<string | null>(null);
  const form = useForm<NewIssueValues>({
    resolver: zodResolver(newIssueSchema),
    defaultValues: { title: "", priority: "none" },
  });

  const title = useWatch({ control: form.control, name: "title" });
  const priority = useWatch({ control: form.control, name: "priority" });
  const titleError = form.formState.errors.title;
  const viewerName = team.data?.members.find((member) => member.id === team.data?.viewer.id)?.name;

  // Closing (cancel, Esc, backdrop, success) starts the next open with a clean form.
  function handleOpenChange(next: boolean) {
    if (!next) {
      form.reset();
      setServerError(null);
    }
    onOpenChange(next);
  }

  function handleSubmit(values: NewIssueValues) {
    setServerError(null);
    createIssue.mutate(
      {
        title: values.title,
        priority: values.priority === "none" ? null : Number(values.priority),
      },
      {
        onSuccess: () => {
          toast.success("Issue created");
          handleOpenChange(false);
        },
        onError: (error) => setServerError(errorMessage(error)),
      },
    );
  }

  return (
    <Dialog open={open} onOpenChange={handleOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>New Issue</DialogTitle>
          <DialogDescription>{viewerName ? `Owner: you (${viewerName})` : "Owner: you"}</DialogDescription>
        </DialogHeader>
        <form onSubmit={form.handleSubmit(handleSubmit)} noValidate className="grid gap-4">
          <div className="grid gap-2">
            <Label htmlFor="new-issue-title">Title</Label>
            <Input
              id="new-issue-title"
              placeholder="What's the issue?"
              autoFocus
              aria-invalid={titleError ? true : undefined}
              aria-describedby={titleError ? "new-issue-title-error" : undefined}
              {...form.register("title")}
            />
            <CharacterCounter value={title} max={TITLE_LIMIT} />
            {titleError && (
              <p id="new-issue-title-error" className="text-xs text-destructive">
                {titleError.message}
              </p>
            )}
          </div>
          <div className="grid gap-2">
            <Label htmlFor="new-issue-priority">Priority (optional)</Label>
            <Select
              items={PRIORITY_ITEMS}
              value={priority}
              onValueChange={(value) => {
                if (value !== null) form.setValue("priority", value as PriorityValue);
              }}
            >
              <SelectTrigger id="new-issue-priority" className="w-full">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {PRIORITY_OPTIONS.map((option) => (
                  <SelectItem key={option.value} value={option.value}>
                    {option.label}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          {serverError && (
            <p role="alert" className="text-sm text-destructive">
              {serverError}
            </p>
          )}
          <DialogFooter>
            <DialogClose render={<Button variant="outline" type="button" />}>Cancel</DialogClose>
            <Button type="submit" disabled={createIssue.isPending}>
              {createIssue.isPending && <LoaderCircleIcon className="animate-spin" aria-hidden="true" />}
              Create Issue
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

/** "183/200", shown once the field is within 10% of its limit. */
export function CharacterCounter({ value, max }: { value: string; max: number }) {
  if (value.length < Math.ceil(max * 0.9)) return null;
  return (
    <p className="text-xs text-muted-foreground tabular-nums" aria-live="polite">
      {value.length}/{max}
    </p>
  );
}
