import type { components } from "@/lib/api/schema";

export type Role = components["schemas"]["Role"];
type Goal = components["schemas"]["Goal"];
/** What an Issue was made from (the API's discriminated `IssueSource` union). */
type IssueSource =
  | components["schemas"]["ScorecardIssueSource"]
  | components["schemas"]["RockIssueSource"]
  | components["schemas"]["TodoIssueSource"];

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

/*
 * Times and dates.
 *
 * The trap: `new Date("2026-11-18")` is UTC midnight, which is still Nov 17 in
 * Chicago. A plain calendar date ("2026-11-18") is therefore always parsed by
 * hand and formatted with `timeZone: "UTC"`, never with the company zone or the
 * browser's zone. Instants ("2026-11-09T06:01:00Z") are the opposite: they are
 * formatted in the zone given by the caller — the team's company time.
 */

type PlainDate = { year: number; month: number; day: number };

/** Splits "YYYY-MM-DD"; a RangeError for anything else (API dates are always valid). */
function parsePlainDate(date: string): PlainDate {
  const [year, month, day] = /^(\d{4})-(\d{2})-(\d{2})$/.exec(date)?.slice(1) ?? [];
  if (!year || !month || !day) throw new RangeError(`Not a YYYY-MM-DD date: ${date}`);
  return { year: Number(year), month: Number(month), day: Number(day) };
}

function plainDate(date: PlainDate): Date {
  return new Date(Date.UTC(date.year, date.month - 1, date.day));
}

/** The inverse of `parsePlainDate`, from a UTC Date's calendar fields. */
function toPlainDateString(date: Date): string {
  return [
    String(date.getUTCFullYear()).padStart(4, "0"),
    String(date.getUTCMonth() + 1).padStart(2, "0"),
    String(date.getUTCDate()).padStart(2, "0"),
  ].join("-");
}

// One formatter per option set: building an Intl.DateTimeFormat is the slow part,
// and scorecards ask for the same formats many times per render.
const plainDateFormatters = {
  base: new Intl.DateTimeFormat("en-US", { timeZone: "UTC", month: "short", day: "numeric" }),
  weekday: new Intl.DateTimeFormat("en-US", {
    timeZone: "UTC",
    weekday: "short",
    month: "short",
    day: "numeric",
  }),
  year: new Intl.DateTimeFormat("en-US", {
    timeZone: "UTC",
    month: "short",
    day: "numeric",
    year: "numeric",
  }),
  weekdayYear: new Intl.DateTimeFormat("en-US", {
    timeZone: "UTC",
    weekday: "short",
    month: "short",
    day: "numeric",
    year: "numeric",
  }),
} as const;

const monthFormatter = new Intl.DateTimeFormat("en-US", { timeZone: "UTC", month: "short" });

/**
 * "2026-11-18" -> "Nov 18"; with `{ weekday: true }` -> "Wed, Nov 18". A calendar
 * date: never shifted by a time zone, whatever the browser's zone is.
 */
export function formatPlainDate(date: string, options?: { weekday?: boolean; year?: boolean }): string {
  const formatter = options?.weekday
    ? options.year
      ? plainDateFormatters.weekdayYear
      : plainDateFormatters.weekday
    : options?.year
      ? plainDateFormatters.year
      : plainDateFormatters.base;
  return formatter.format(plainDate(parsePlainDate(date)));
}

/** "2026-11-02" -> "Nov 2" (a week is named by its Monday). */
export function formatWeek(weekStart: string): string {
  return formatPlainDate(weekStart);
}

/** "2026-11-02" -> "Nov 2–8"; "2026-10-26" -> "Oct 26 – Nov 1" (Monday to Sunday). */
export function formatWeekRange(weekStart: string): string {
  const end = addDays(weekStart, 6);
  const start = parsePlainDate(weekStart);
  const last = parsePlainDate(end);
  if (start.year === last.year && start.month === last.month) {
    return `${monthFormatter.format(plainDate(start))} ${start.day}–${last.day}`;
  }
  return `${formatPlainDate(weekStart)} – ${formatPlainDate(end)}`;
}

/** "2026-11-11" + 7 -> "2026-11-18" (calendar arithmetic; months and years roll over). */
export function addDays(date: string, days: number): string {
  const shifted = plainDate(parsePlainDate(date));
  shifted.setUTCDate(shifted.getUTCDate() + days);
  return toPlainDateString(shifted);
}

// Some ICU versions put a narrow no-break space (U+202F) before AM/PM; a normal
// space keeps the UI and the tests stable.
function normalizeSpaces(formatted: string): string {
  return formatted.replaceAll(" ", " ");
}

const instantFormatterCache = new Map<string, Intl.DateTimeFormat>();

/** An "en-US" formatter for instants in `timeZone`; `long` adds the weekday and year. */
function instantFormatter(timeZone: string, long: boolean): Intl.DateTimeFormat {
  const key = `${timeZone}|${long}`;
  const cached = instantFormatterCache.get(key);
  if (cached) return cached;
  const formatter = new Intl.DateTimeFormat("en-US", {
    timeZone,
    ...(long ? { weekday: "short", year: "numeric" } : {}),
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
    timeZoneName: "short",
  });
  instantFormatterCache.set(key, formatter);
  return formatter;
}

/** An instant in company time: "2026-11-09T06:01:00Z", "America/Chicago" -> "Nov 9, 12:01 AM CST". */
export function formatDateTime(iso: string, timeZone: string): string {
  return normalizeSpaces(instantFormatter(timeZone, false).format(new Date(iso)));
}

/** Long form for tooltips: "2026-11-09T06:01:00Z", "America/Chicago" -> "Mon, Nov 9, 2026, 12:01 AM CST". */
export function formatDateTimeLong(iso: string, timeZone: string): string {
  return normalizeSpaces(instantFormatter(timeZone, true).format(new Date(iso)));
}

const instantDateFormatterCache = new Map<string, Intl.DateTimeFormat>();

/**
 * The calendar date of an instant in company time: "2026-11-09T05:59:00Z",
 * "America/Chicago" -> "Nov 8" (it is still Sunday evening in Chicago). Never slice
 * the ISO string for this: its UTC date can be a day later.
 */
export function formatInstantDate(iso: string, timeZone: string): string {
  let formatter = instantDateFormatterCache.get(timeZone);
  if (!formatter) {
    formatter = new Intl.DateTimeFormat("en-US", { timeZone, month: "short", day: "numeric" });
    instantDateFormatterCache.set(timeZone, formatter);
  }
  return formatter.format(new Date(iso));
}

const timeFormatterCache = new Map<string, Intl.DateTimeFormat>();

/** Just the clock time in company time: "2026-11-11T15:00:00Z", "America/Chicago" -> "9:00 AM CST". */
export function formatTime(iso: string, timeZone: string): string {
  let formatter = timeFormatterCache.get(timeZone);
  if (!formatter) {
    formatter = new Intl.DateTimeFormat("en-US", {
      timeZone,
      hour: "numeric",
      minute: "2-digit",
      timeZoneName: "short",
    });
    timeFormatterCache.set(timeZone, formatter);
  }
  return normalizeSpaces(formatter.format(new Date(iso)));
}

/*
 * Scores and goals.
 */

const scoreFormatter = new Intl.NumberFormat("en-US", { maximumFractionDigits: 4 });

/** Score values: null -> "", 12 -> "12", 2.5 -> "2.5", 1234.5 -> "1,234.5", at most 4 decimals. */
export function formatScore(value: number | null): string {
  return value === null ? "" : scoreFormatter.format(value);
}

/** Goal text: at_least 10 -> "≥ 10", at_most 3 -> "≤ 3", between 2..4 -> "2–4", exactly 1 -> "= 1". */
export function formatGoal(goal: Goal): string {
  switch (goal.type) {
    case "at_least":
      return `≥ ${formatScore(goal.value ?? null)}`;
    case "at_most":
      return `≤ ${formatScore(goal.value ?? null)}`;
    case "between":
      return `${formatScore(goal.min ?? null)}–${formatScore(goal.max ?? null)}`;
    case "exactly":
      return `= ${formatScore(goal.value ?? null)}`;
  }
}

const SCORE_FORMAT_MESSAGE = "Enter a number (up to 4 decimal places)";
const SCORE_TOO_LARGE_MESSAGE = "That number is too large";

/**
 * What someone may type into a score cell: a plain decimal, optionally comma
 * grouped ("8", "-1.5", ".5", "1,234.5"). Exponent syntax ("1e3"), "NaN" and
 * "Infinity" are rejected even though `Number()` accepts them.
 */
const SCORE_INPUT = /^[+-]?(?:(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d{1,4})?|\.\d{1,4})$/;

/** Parses a score cell's text. "" (after trim) -> null, which clears the score. */
export function parseScoreInput(text: string): { ok: true; value: number | null } | { ok: false; message: string } {
  const trimmed = text.trim();
  if (trimmed === "") return { ok: true, value: null };
  if (!SCORE_INPUT.test(trimmed)) return { ok: false, message: SCORE_FORMAT_MESSAGE };

  const value = Number(trimmed.replaceAll(",", ""));
  // Beyond ±1e12 the 13-week grid has no use for the number, and gigantic digit
  // strings overflow to Infinity.
  if (!Number.isFinite(value) || Math.abs(value) >= 1e12) {
    return { ok: false, message: SCORE_TOO_LARGE_MESSAGE };
  }
  return { ok: true, value };
}

/** "New deals closed · week of Nov 2" / "Rock · Hire VP of Sales" / "To-Do · Publish hiring ad". */
export function issueSourceLabel(source: IssueSource): string {
  switch (source.kind) {
    case "scorecard":
      return `${source.measurable_name} · week of ${formatWeek(source.week_start)}`;
    case "rock":
      return `Rock · ${source.rock_title}`;
    case "todo":
      return `To-Do · ${source.todo_title}`;
  }
}

/** "America/Chicago" -> "Central Time" (the generic name, right in winter and summer). */
export function timeZoneLabel(timeZone: string): string {
  const part = new Intl.DateTimeFormat("en-US", { timeZone, timeZoneName: "longGeneric" })
    .formatToParts(new Date())
    .find((p) => p.type === "timeZoneName");
  return part?.value ?? timeZone;
}
