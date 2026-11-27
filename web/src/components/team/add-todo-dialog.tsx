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
import type { components } from "@/lib/api/schema";
import { addDays, formatPlainDate } from "@/lib/format";
import { useAddIssueTodo } from "@/lib/queries/issues";
import { useTeam } from "@/lib/queries/team";
import { revealElement } from "@/lib/change-highlight";
import { CharacterCounter } from "./new-issue-dialog";

type Issue = components["schemas"]["Issue"];

const TITLE_LIMIT = 200;

const addTodoSchema = z.object({
  title: z
    .string()
    .trim()
    .min(1, "Enter a title")
    .max(TITLE_LIMIT, "Keep it under 200 characters"),
  ownerId: z.string().min(1, "Choose an owner"),
});

type AddTodoValues = z.infer<typeof addTodoSchema>;

type AddTodoDialogProps = {
  teamId: string;
  issue: Issue;
  open: boolean;
  onOpenChange: (open: boolean) => void;
};

/** Adds a To-Do due in seven days to the Issue (`POST …/issues/{id}/todos`). */
export function AddTodoDialog({ teamId, issue, open, onOpenChange }: AddTodoDialogProps) {
  const team = useTeam(teamId);
  const addTodo = useAddIssueTodo(teamId);
  const [serverError, setServerError] = useState<string | null>(null);

  const candidates = team.data?.owner_candidates ?? [];
  // The signed-in user owns it unless they cannot own a To-Do here.
  const viewerId = team.data?.viewer.id;
  const defaultOwnerId =
    viewerId !== undefined && candidates.some((candidate) => candidate.id === viewerId)
      ? viewerId
      : "";

  const form = useForm<AddTodoValues>({
    resolver: zodResolver(addTodoSchema),
    defaultValues: { title: "", ownerId: defaultOwnerId },
  });

  const title = useWatch({ control: form.control, name: "title" });
  const ownerId = useWatch({ control: form.control, name: "ownerId" });
  const titleError = form.formState.errors.title;
  const ownerError = form.formState.errors.ownerId;
  const dueDate = team.data ? addDays(team.data.context.today, 7) : null;

  // Closing (cancel, Esc, backdrop, success) starts the next open with a clean form.
  function handleOpenChange(next: boolean) {
    if (!next) {
      form.reset();
      setServerError(null);
    }
    onOpenChange(next);
  }

  function handleSubmit(values: AddTodoValues) {
    setServerError(null);
    addTodo.mutate(
      { issueId: issue.id, title: values.title, ownerId: values.ownerId },
      {
        onSuccess: (todo) => {
          toast.success("To-Do added", {
            action: {
              label: "View",
              onClick: () => revealElement(`todo-${todo.id}`, "todos"),
            },
          });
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
          <DialogTitle>Add To-Do</DialogTitle>
          <DialogDescription className="break-words">From Issue: {issue.title}</DialogDescription>
        </DialogHeader>
        <form onSubmit={form.handleSubmit(handleSubmit)} noValidate className="grid gap-4">
          <div className="grid gap-2">
            <Label htmlFor="add-todo-title">Title</Label>
            <Input
              id="add-todo-title"
              placeholder="What needs to happen?"
              autoFocus
              aria-invalid={titleError ? true : undefined}
              aria-describedby={titleError ? "add-todo-title-error" : undefined}
              {...form.register("title")}
            />
            <CharacterCounter value={title} max={TITLE_LIMIT} />
            {titleError && (
              <p id="add-todo-title-error" className="text-xs text-destructive">
                {titleError.message}
              </p>
            )}
          </div>
          <div className="grid gap-2">
            <Label htmlFor="add-todo-owner">Owner</Label>
            <Select
              items={Object.fromEntries(candidates.map((candidate) => [candidate.id, candidate.name]))}
              value={ownerId === "" ? null : ownerId}
              onValueChange={(value) => {
                form.setValue("ownerId", value ?? "", { shouldValidate: true });
              }}
            >
              <SelectTrigger
                id="add-todo-owner"
                className="w-full"
                aria-invalid={ownerError ? true : undefined}
                aria-describedby={ownerError ? "add-todo-owner-error" : undefined}
              >
                <SelectValue placeholder="Choose an owner" />
              </SelectTrigger>
              <SelectContent>
                {candidates.map((candidate) => (
                  <SelectItem key={candidate.id} value={candidate.id}>
                    {candidate.name}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
            {ownerError && (
              <p id="add-todo-owner-error" className="text-xs text-destructive">
                {ownerError.message}
              </p>
            )}
          </div>
          {/* The server computes the real due date; this is only the preview. */}
          {dueDate && (
            <p className="text-sm text-muted-foreground">
              Due {formatPlainDate(dueDate, { weekday: true })} (in 7 days)
            </p>
          )}
          {serverError && (
            <p role="alert" className="text-sm text-destructive">
              {serverError}
            </p>
          )}
          <DialogFooter>
            <DialogClose render={<Button variant="outline" type="button" />}>Cancel</DialogClose>
            <Button type="submit" disabled={addTodo.isPending}>
              {addTodo.isPending && <LoaderCircleIcon className="animate-spin" aria-hidden="true" />}
              Add To-Do
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
