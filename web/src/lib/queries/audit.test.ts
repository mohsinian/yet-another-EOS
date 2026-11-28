import { describe, expect, it } from "vitest";
import type { components } from "@/lib/api/schema";
import { prependNewEvents, type ActivityData } from "./audit";

type AuditEvent = components["schemas"]["AuditEventOut"];

function event(id: number): AuditEvent {
  return {
    id,
    at: "2026-11-11T15:00:00Z",
    actor: { id: "u2", name: "Blake Brooks" },
    action: "todo.done",
    target_type: "todo",
    target_id: `t${id}`,
    details: { title: `To-Do ${id}` },
    summary: `marked "To-Do ${id}" done`,
  };
}

function ids(data: ActivityData | null) {
  return data?.pages.map((page) => page.events.map((e) => e.id));
}

// Two pages already loaded: ids 10..9 and 8..7 (newest first).
const loaded: ActivityData = {
  pages: [
    { events: [event(10), event(9)], next_before: 9 },
    { events: [event(8), event(7)], next_before: null },
  ],
  pageParams: [undefined, 9],
};

describe("prependNewEvents", () => {
  it("puts only the newer events on top and keeps the older pages as they are", () => {
    const latest = { events: [event(12), event(11), event(10)], next_before: 10 };
    expect(ids(prependNewEvents(loaded, latest))).toEqual([[12, 11, 10, 9], [8, 7]]);
  });

  it("changes nothing when there is nothing new", () => {
    const latest = { events: [event(10), event(9)], next_before: 9 };
    expect(prependNewEvents(loaded, latest)).toBe(loaded);
  });

  it("gives up (null) when a full page is all new, since more may lie beyond it", () => {
    const latest = { events: [event(14), event(13), event(12), event(11)], next_before: 11 };
    expect(prependNewEvents(loaded, latest)).toBeNull();
  });

  it("takes an all-new page that is the whole log", () => {
    const latest = { events: [event(12), event(11)], next_before: null };
    expect(ids(prependNewEvents(loaded, latest))).toEqual([[12, 11, 10, 9], [8, 7]]);
  });
});
