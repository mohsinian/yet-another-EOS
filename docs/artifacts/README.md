# Failure artifact

`e2e-follow-failure-trace.zip` is a Playwright trace from a real, deliberately failing run of the end-to-end test:

```sh
E2E_DEMO_FAILURE=1 make test
```

With that switch the test asserts that the second browser (Casey) is already in the **IDS** section right after joining, before the facilitator (Blake) has clicked "Next: IDS". It can't be, so the 3-second follow assertion fails, Playwright keeps the trace, and `make test` reports `FAIL e2e` (the API and web suites still pass).

The trace has both browsers (two contexts): every action, DOM snapshots before and after it, console output, and the network, including the `/api/teams/team_lead/events` SSE stream. Open it with

```sh
cd e2e && npx playwright show-trace ../docs/artifacts/e2e-follow-failure-trace.zip
```

or drop the file on <https://trace.playwright.dev> (it stays in your browser).
