import type { components } from "@/lib/api/schema";

export type Role = components["schemas"]["Role"];

const ROLE_LABELS: Record<Role, string> = {
  admin: "Admin",
  team_member: "Team member",
  observer: "Observer",
};

/** Human-readable role name, e.g. `team_member` -> "Team member". */
export function roleLabel(role: Role): string {
  return ROLE_LABELS[role] ?? role;
}

/** First character of a word (Unicode-aware, so "Émile" gives "É"). */
function firstLetter(word: string | undefined): string {
  return word ? (Array.from(word)[0] ?? "") : "";
}

/** Initials for an avatar: "Avery Admin" -> "AA", "Madonna" -> "M". */
export function initials(name: string): string {
  const words = name.trim().split(/\s+/).filter(Boolean);
  const first = firstLetter(words[0]);
  const last = words.length > 1 ? firstLetter(words.at(-1)) : "";
  return (first + last).toUpperCase() || "?";
}
