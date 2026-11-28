import { describe, expect, it } from "vitest";
import type { components } from "@/lib/api/schema";
import {
  addDays,
  formatDateTime,
  formatDateTimeLong,
  formatGoal,
  formatInstantDate,
  formatPlainDate,
  formatScore,
  formatTime,
  formatWeek,
  formatWeekRange,
  issueSourceLabel,
  parseScoreInput,
} from "@/lib/format";

// The UI runs in whatever zone the browser has, so these helpers must give the
// same answer in every zone. Chicago (UTC-6/-5) already starts its day behind UTC.
process.env.TZ = "America/Chicago";

type Goal = components["schemas"]["Goal"];
type IssueSource =
  | components["schemas"]["ScorecardIssueSource"]
  | components["schemas"]["RockIssueSource"]
  | components["schemas"]["TodoIssueSource"];

const SCORE_FORMAT_MESSAGE = "Enter a number (up to 4 decimal places)";
const SCORE_TOO_LARGE_MESSAGE = "That number is too large";

describe("formatPlainDate", () => {
  it("formats a calendar date without shifting it a day", () => {
    // 2026-11-18 formatted in Chicago instead of UTC would come out "Nov 17".
    expect(formatPlainDate("2026-11-18")).toBe("Nov 18");
  });

  it("is immune to the process time zone, even UTC+14", () => {
    const previous = process.env.TZ;
    process.env.TZ = "Pacific/Kiritimati";
    try {
      expect(formatPlainDate("2026-11-18")).toBe("Nov 18");
      expect(formatWeekRange("2026-11-02")).toBe("Nov 2–8");
    } finally {
      process.env.TZ = previous;
    }
  });

  it("adds the weekday", () => {
    expect(formatPlainDate("2026-11-18", { weekday: true })).toBe("Wed, Nov 18");
  });

  it("adds the year", () => {
    expect(formatPlainDate("2026-11-18", { year: true })).toBe("Nov 18, 2026");
  });
});

describe("formatWeek", () => {
  it("names a week by its Monday", () => {
    expect(formatWeek("2026-11-02")).toBe("Nov 2");
  });
});

describe("formatWeekRange", () => {
  it("joins the days when the week stays inside one month", () => {
    expect(formatWeekRange("2026-11-02")).toBe("Nov 2–8");
  });

  it("names both months when the week spans two", () => {
    expect(formatWeekRange("2026-10-26")).toBe("Oct 26 – Nov 1");
  });

  it("crosses a year boundary by month names alone", () => {
    expect(formatWeekRange("2026-12-28")).toBe("Dec 28 – Jan 3");
  });
});

describe("addDays", () => {
  it("adds within a month", () => {
    expect(addDays("2026-11-11", 7)).toBe("2026-11-18");
  });

  it("rolls over months and years", () => {
    expect(addDays("2026-12-28", 7)).toBe("2027-01-04");
  });

  it("subtracts too", () => {
    expect(addDays("2027-01-04", -7)).toBe("2026-12-28");
  });
});

describe("formatDateTime", () => {
  it("shows an instant in company time", () => {
    expect(formatDateTime("2026-11-09T06:01:00Z", "America/Chicago")).toBe("Nov 9, 12:01 AM CST");
  });

  it("ends the day before the DST switch in CST", () => {
    expect(formatDateTime("2026-11-09T05:59:00Z", "America/Chicago")).toBe("Nov 8, 11:59 PM CST");
  });

  it("shows daylight time before the switch", () => {
    expect(formatDateTime("2026-10-26T05:00:00Z", "America/Chicago")).toBe("Oct 26, 12:00 AM CDT");
  });

  it("picks the side of the switch the instant falls on", () => {
    // 05:30Z on Nov 2 is 23:30 on Nov 1, after DST ended that morning.
    expect(formatDateTime("2026-11-02T05:30:00Z", "America/Chicago")).toBe("Nov 1, 11:30 PM CST");
  });
});

describe("formatDateTimeLong", () => {
  it("adds the weekday and year", () => {
    expect(formatDateTimeLong("2026-11-09T06:01:00Z", "America/Chicago")).toBe(
      "Mon, Nov 9, 2026, 12:01 AM CST",
    );
  });
});

describe("formatScore", () => {
  it.each<[number | null, string]>([
    [null, ""],
    [12, "12"],
    [2.5, "2.5"],
    [3.0, "3"],
    [1234.5, "1,234.5"],
    [0.0001, "0.0001"],
  ])("formats %s as %s", (value, expected) => {
    expect(formatScore(value)).toBe(expected);
  });
});

describe("formatGoal", () => {
  it("renders all four goal types", () => {
    const goals: Goal[] = [
      { type: "at_least", value: 10 },
      { type: "at_most", value: 3 },
      { type: "between", min: 2, max: 4 },
      { type: "exactly", value: 1 },
    ];
    expect(goals.map(formatGoal)).toEqual(["≥ 10", "≤ 3", "2–4", "= 1"]);
  });
});

describe("parseScoreInput", () => {
  it.each<[string, number | null]>([
    ["", null],
    ["  ", null],
    ["8", 8],
    ["-1.5", -1.5],
    ["1,234.5", 1234.5],
    [".5", 0.5],
    ["999999999999", 999_999_999_999],
  ])("accepts %s", (text, value) => {
    expect(parseScoreInput(text)).toEqual({ ok: true, value });
  });

  it.each<[string]>([["1.23456"], ["abc"], ["NaN"], ["1e3"], ["5."], ["12,34"]])(
    "rejects %s with the format message",
    (text) => {
      expect(parseScoreInput(text)).toEqual({ ok: false, message: SCORE_FORMAT_MESSAGE });
    },
  );

  it.each<[string]>([["1000000000000"], ["99999999999999999999999"]])(
    "rejects %s as too large",
    (text) => {
      expect(parseScoreInput(text)).toEqual({ ok: false, message: SCORE_TOO_LARGE_MESSAGE });
    },
  );
});

describe("issueSourceLabel", () => {
  it("names the measurable and its week", () => {
    const source: IssueSource = {
      kind: "scorecard",
      measurable_id: "m1",
      measurable_name: "New deals closed",
      week_start: "2026-11-02",
    };
    expect(issueSourceLabel(source)).toBe("New deals closed · week of Nov 2");
  });

  it("names the Rock", () => {
    const source: IssueSource = {
      kind: "rock",
      rock_id: "r2",
      rock_title: "Hire VP of Sales",
    };
    expect(issueSourceLabel(source)).toBe("Rock · Hire VP of Sales");
  });

  it("names the To-Do", () => {
    const source: IssueSource = {
      kind: "todo",
      todo_id: "t12",
      todo_title: "Publish hiring ad",
    };
    expect(issueSourceLabel(source)).toBe("To-Do · Publish hiring ad");
  });
});

describe("formatInstantDate", () => {
  it("gives the company-time calendar date, not the UTC one", () => {
    // 05:59Z on Nov 9 is Sun Nov 8, 11:59 PM in Chicago (CST, UTC-6).
    expect(formatInstantDate("2026-11-09T05:59:00Z", "America/Chicago")).toBe("Nov 8");
    expect(formatInstantDate("2026-11-09T06:01:00Z", "America/Chicago")).toBe("Nov 9");
  });

  it("uses daylight time before the switch", () => {
    // 04:30Z on Oct 26 is Sun Oct 25, 11:30 PM CDT (UTC-5).
    expect(formatInstantDate("2026-10-26T04:30:00Z", "America/Chicago")).toBe("Oct 25");
  });
});

describe("formatTime", () => {
  it("gives the company-time clock time with its zone", () => {
    expect(formatTime("2026-11-11T15:00:00Z", "America/Chicago")).toBe("9:00 AM CST");
    expect(formatTime("2026-10-28T16:15:00Z", "America/Chicago")).toBe("11:15 AM CDT");
  });
});
