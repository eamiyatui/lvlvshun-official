#!/usr/bin/env python3
"""Remove one anonymous installation from the aggregate usage database."""

from __future__ import annotations

import argparse
import hashlib
import hmac
from pathlib import Path
import sqlite3
from uuid import UUID


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("installation_id")
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=Path("/var/lib/lvlvshun-official-api"),
    )
    args = parser.parse_args()
    installation_id = str(UUID(args.installation_id.strip().lower()))
    data_dir = args.data_dir.resolve()
    salt = (data_dir / "installation-id.salt").read_bytes()
    installation_hash = hmac.new(
        salt,
        installation_id.encode("ascii"),
        hashlib.sha256,
    ).hexdigest()
    connection = sqlite3.connect(data_dir / "usage.sqlite3")
    with connection:
        removed = connection.execute(
            "DELETE FROM usage_daily WHERE installation_hash = ?",
            (installation_hash,),
        ).rowcount
    connection.close()
    print(removed)


if __name__ == "__main__":
    main()
