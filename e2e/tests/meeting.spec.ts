import { expect, test, type BrowserContext, type Page } from "@playwright/test";

/**
 * The one E2E test, in two browsers: Blake Brooks (u2) facilitates a Leadership
 * Level 10 meeting and Casey Cho (u3) joins and follows along live. Runs against
 * the compose project l10-test, on a freshly seeded database with an anchored
 * clock — so no meeting is running and everything below is deterministic.
 */

// A manual context doesn't inherit the project's `use` options: set the same
// viewport (≥ lg, so the full agenda/attendee forms are the visible ones).
const VIEWPORT = { width: 1440, height: 900 };

test(
  "two browsers: the facilitator advances the agenda and the second browser follows",
  async ({ page, browser }) => {
    const contextB: BrowserContext = await browser.newContext({ viewport: VIEWPORT });
    const pageB = await contextB.newPage();
    try {
      // 1. Sign in through the UI: A = Blake Brooks (u2), B = Casey Cho (u3).
      await signIn(page, "Blake Brooks");
      await signIn(pageB, "Casey Cho");

      // 2. A switches teams through the header menu (this caught a real crash once).
      await page.getByRole("button", { name: "Switch team" }).click();
      await page.getByRole("menuitemradio", { name: "Sales" }).click();
      await expect(page).toHaveURL(/\/teams\/team_sales$/);
      await page.getByRole("button", { name: "Switch team" }).click();
      await page.getByRole("menuitemradio", { name: "Leadership" }).click();
      await expect(page).toHaveURL(/\/teams\/team_lead$/);
      // B goes straight to Leadership, where the meeting will run.
      await pageB.goto("/teams/team_lead");

      // 3. The header's "Live" status on both: the SSE stream is up.
      await expectLive(page);
      await expectLive(pageB);

      // 4. A starts the meeting and lands in its first section.
      await page.getByRole("button", { name: "Start meeting" }).click();
      await expect(page).toHaveURL(/\/teams\/team_lead\/meetings\//);
      await expectSection(page, "Scorecard");

      // 5. B sees the banner within 3 s, joins, and lands in the same section.
      await expect(
        pageB.getByRole("status", { name: "Meeting in progress" }),
      ).toBeVisible({ timeout: 3_000 });
      await pageB
        .getByRole("status", { name: "Meeting in progress" })
        .getByRole("link", { name: "Join meeting" })
        .click();
      await expect(pageB).toHaveURL(/\/teams\/team_lead\/meetings\//);
      await expectSection(pageB, "Scorecard");
      // A sees Casey in the room.
      await expect(page.getByRole("list", { name: "Attendees" })).toContainText("Casey Cho");

      // The E2E_DEMO_FAILURE=1 switch produces docs/artifacts/' trace on purpose:
      // it demands the IDS section before the facilitator has advanced, which can't
      // happen, so the test fails and retains its trace.
      if (process.env.E2E_DEMO_FAILURE === "1") {
        await expectSection(pageB, "IDS", 3_000);
      }

      // 6. The section timer is ticking on both.
      await expect(page.getByRole("timer")).toBeVisible();
      await expect(pageB.getByRole("timer")).toBeVisible();

      // 7. A advances; B follows within 3 s (the stream delivers in well under 1 s).
      await page.getByRole("button", { name: "Next: IDS" }).click();
      await expectSection(pageB, "IDS", 3_000);
      await page.getByRole("button", { name: "Next: Conclude" }).click();
      await expectSection(pageB, "Conclude", 3_000);

      // 8. Both rate; the average is computed by the server: (9 + 8) / 2 = 8.5.
      await page.getByRole("radio", { name: "Rate 9" }).click();
      await pageB.getByRole("radio", { name: "Rate 8" }).click();
      await expect(page.getByText("Average 8.5")).toBeVisible();
      await expect(pageB.getByText("Average 8.5")).toBeVisible();

      // 9. A ends the meeting and confirms in the dialog; both land on the frozen
      //    summary with the average it was ended with.
      await page.getByRole("button", { name: "End meeting" }).click();
      await page.getByRole("alertdialog").getByRole("button", { name: "End meeting" }).click();
      await expect(
        page.getByRole("heading", { name: "Meeting summary", level: 1, exact: true }),
      ).toBeVisible({ timeout: 3_000 });
      await expect(
        pageB.getByRole("heading", { name: "Meeting summary", level: 1, exact: true }),
      ).toBeVisible({ timeout: 3_000 });
      await expect(page.getByText("8.5", { exact: true })).toBeVisible();
      await expect(pageB.getByText("8.5", { exact: true })).toBeVisible();
    } finally {
      await contextB.close();
    }
  },
);

/** Sign in as the named seeded user through the login page's user picker. */
async function signIn(page: Page, name: string): Promise<void> {
  await page.goto("/login");
  await page.getByRole("button", { name }).click();
  await page.waitForURL(/\/teams\//);
}

/** The current section's h2: level and exact text, so no other heading can match. */
async function expectSection(page: Page, title: string, timeout?: number): Promise<void> {
  await expect(page.getByRole("heading", { name: title, level: 2, exact: true })).toBeVisible({
    timeout,
  });
}

/**
 * The header's "Live" connection status: the team's SSE stream is up. (The indicator is
 * a `status` region, which takes no accessible name from its text, so match the text.)
 */
async function expectLive(page: Page): Promise<void> {
  await expect(page.getByRole("banner").getByText("Live", { exact: true })).toBeVisible();
}
