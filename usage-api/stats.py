#!/usr/bin/env python3
"""Print aggregate launch-frequency statistics without exposing installation hashes."""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sqlite3


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--database",
        type=Path,
        default=Path("/var/lib/lvlvshun-official-api/usage.sqlite3"),
    )
    args = parser.parse_args()
    connection = sqlite3.connect(f"file:{args.database.resolve()}?mode=ro", uri=True)
    today = datetime.now(timezone(timedelta(hours=8))).date()
    seven_days = (today - timedelta(days=6)).isoformat()
    thirty_days = (today - timedelta(days=29)).isoformat()
    totals = connection.execute(
        """
        SELECT COUNT(DISTINCT installation_hash), COALESCE(SUM(launch_count), 0)
        FROM usage_daily
        """
    ).fetchone()
    active_7 = connection.execute(
        "SELECT COUNT(DISTINCT installation_hash) FROM usage_daily WHERE usage_date >= ?",
        (seven_days,),
    ).fetchone()[0]
    active_30 = connection.execute(
        "SELECT COUNT(DISTINCT installation_hash) FROM usage_daily WHERE usage_date >= ?",
        (thirty_days,),
    ).fetchone()[0]
    daily = [
        {"date": row[0], "active_installations": row[1], "launches": row[2]}
        for row in connection.execute(
            """
            SELECT usage_date, COUNT(DISTINCT installation_hash), SUM(launch_count)
            FROM usage_daily
            WHERE usage_date >= ?
            GROUP BY usage_date
            ORDER BY usage_date
            """,
            (thirty_days,),
        )
    ]
    versions = [
        {"version": row[0], "active_installations": row[1], "launches": row[2]}
        for row in connection.execute(
            """
            SELECT app_version, COUNT(DISTINCT installation_hash), SUM(launch_count)
            FROM usage_daily
            WHERE usage_date >= ?
            GROUP BY app_version
            ORDER BY app_version
            """,
            (thirty_days,),
        )
    ]
    connection.close()
    print(
        json.dumps(
            {
                "all_time_installations": totals[0],
                "all_time_launches": totals[1],
                "active_installations_7d": active_7,
                "active_installations_30d": active_30,
                "daily_30d": daily,
                "versions_30d": versions,
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
