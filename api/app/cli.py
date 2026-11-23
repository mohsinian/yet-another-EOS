"""Command-line tools.

    python -m app.cli rules-report [--live] [--now 2026-11-18T15:00:00Z]
    python -m app.cli export-openapi [--out openapi.json]

`rules-report` prints only JSON on stdout. By default it reproduces "a freshly seeded database"
without touching real data: inside one transaction it truncates every table, loads the seed,
computes the report with a clock frozen at APP_NOW, and then rolls everything back. `--live`
reports on the data as it is instead.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from datetime import datetime
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings, get_settings
from app.db import make_engine
from app.domain.report import build_rules_report
from app.seed import apply_seed, read_seed
from app.services.report_data import load_report_dataset

API_DIR = Path(__file__).resolve().parents[1]


async def rules_report(settings: Settings, now: datetime, *, live: bool) -> dict:
    engine = make_engine(settings.database_url)
    try:
        async with engine.connect() as conn:
            transaction = await conn.begin()
            try:
                session = AsyncSession(bind=conn, expire_on_commit=False)
                if not live:
                    await apply_seed(session, read_seed(settings.seed_path), reset=True)
                dataset = await load_report_dataset(session)
                return build_rules_report(dataset, now)
            finally:
                await transaction.rollback()  # never keep anything, even in --live mode
    finally:
        await engine.dispose()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    commands = parser.add_subparsers(dest="command", required=True)

    report = commands.add_parser("rules-report", help="print the rules report JSON")
    report.add_argument("--live", action="store_true", help="use current data, not a fresh seed")
    report.add_argument("--now", help="override APP_NOW (ISO-8601 with a time zone)")

    export = commands.add_parser("export-openapi", help="write the OpenAPI schema")
    export.add_argument("--out", default=str(API_DIR / "openapi.json"))

    args = parser.parse_args(argv)

    if args.command == "rules-report":
        settings = get_settings()
        now = settings.app_now if args.now is None else Settings(app_now=args.now).app_now
        result = asyncio.run(rules_report(settings, now, live=args.live))
        json.dump(result, sys.stdout, indent=2)
        sys.stdout.write("\n")
        return 0

    if args.command == "export-openapi":
        from app.main import create_app

        schema = create_app().openapi()
        Path(args.out).write_text(json.dumps(schema, indent=2) + "\n")
        print(f"wrote {args.out}", file=sys.stderr)
        return 0

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
