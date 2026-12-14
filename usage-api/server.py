#!/usr/bin/env python3
"""Isolated, privacy-minimal launch-frequency endpoint for the Windows trial."""

from __future__ import annotations

import argparse
from contextlib import closing
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import secrets
import sqlite3
from uuid import UUID


ENDPOINT_PATH = "/official/api/v1/trial-usage/launch"
ADMIN_STATS_PATH = "/official/api/v1/trial-usage/stats"
WEB3D_VISIT_PATH = "/official/api/v1/web3d-usage/visit"
MAX_WEB3D_REQUEST_BYTES = 1024
MAX_REQUEST_BYTES = 2048
MAX_ADMIN_REQUEST_BYTES = 256
MAX_ADMIN_PASSWORD_CHARS = 64
VERSION_PATTERN = re.compile(r"^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$")
CHINA_TIMEZONE = timezone(timedelta(hours=8))
WEB3D_FIELDS = {
    "schema_version", "event", "visitor_id", "event_id", "device_type",
    "os_family", "browser_family",
}
WEB3D_CATEGORIES = {
    "device_type": {"desktop", "mobile", "tablet", "unknown"},
    "os_family": {"Windows", "macOS", "Android", "iOS", "Linux", "Other", "Unknown"},
    "browser_family": {"Edge", "Chrome", "Firefox", "Safari", "Opera", "Other", "Unknown"},
}
WEB3D_COUNTING_RULE = (
    "按北京时间统计网页访问与匿名浏览器访客，不代表人数或物理电脑。"
    "同一电脑的不同浏览器、隐私模式或清除浏览器数据可能产生不同编号；"
    "未发送成功的访问不计入。记录保留 90 天，重复事件在 7 天内不重复计数。"
)
LEGACY_ALLOWED_FIELDS = {
    "schema_version",
    "installation_id",
    "app_version",
    "channel",
    "event",
}
DEVICE_INFO_FIELDS = {
    "device_name",
    "os_name",
    "os_release",
    "os_version",
    "architecture",
}
DEVICE_FIELD_LIMITS = {
    "device_name": 64,
    "os_name": 32,
    "os_release": 64,
    "os_version": 128,
    "architecture": 32,
}


def _canonical_installation_id(value: object) -> str | None:
    candidate = str(value or "").strip().lower()
    try:
        parsed = UUID(candidate)
    except (ValueError, TypeError, AttributeError):
        return None
    if parsed.version != 4 or str(parsed) != candidate:
        return None
    return candidate


def _validate_device_text(field: str, value: object) -> str:
    if not isinstance(value, str):
        raise ValueError("invalid device field")
    candidate = value.strip()
    if (
        not candidate
        or len(candidate) > DEVICE_FIELD_LIMITS[field]
        or any(ord(character) < 32 or ord(character) == 127 for character in candidate)
    ):
        raise ValueError("invalid device field")
    return candidate


def _validate_payload(payload: object) -> tuple[str, str, dict[str, str] | None]:
    if not isinstance(payload, dict):
        raise ValueError("invalid fields")
    schema_version = payload.get("schema_version")
    expected_fields = (
        LEGACY_ALLOWED_FIELDS
        if schema_version == 1
        else LEGACY_ALLOWED_FIELDS | DEVICE_INFO_FIELDS
        if schema_version == 2
        else None
    )
    if expected_fields is None or set(payload) != expected_fields:
        raise ValueError("invalid fields")
    if (
        payload.get("channel") != "trial"
        or payload.get("event") != "launch"
    ):
        raise ValueError("invalid contract")
    installation_id = _canonical_installation_id(payload.get("installation_id"))
    app_version = str(payload.get("app_version") or "").strip()
    if installation_id is None or not VERSION_PATTERN.fullmatch(app_version):
        raise ValueError("invalid identity or version")
    if schema_version == 1:
        return installation_id, app_version, None
    device_info = {
        field: _validate_device_text(field, payload.get(field))
        for field in DEVICE_INFO_FIELDS
    }
    if device_info["os_name"] != "Windows":
        raise ValueError("invalid operating system")
    return installation_id, app_version, device_info


def _validate_admin_payload(payload: object) -> str:
    if not isinstance(payload, dict) or set(payload) != {"password"}:
        raise ValueError("invalid fields")
    password = payload.get("password")
    if not isinstance(password, str) or not password or len(password) > MAX_ADMIN_PASSWORD_CHARS:
        raise ValueError("invalid password")
    return password


def _admin_password_matches(expected: str, supplied: str) -> bool:
    return bool(expected) and hmac.compare_digest(expected, supplied)


def _validate_web3d_payload(payload: object) -> dict[str, str]:
    if not isinstance(payload, dict) or set(payload) != WEB3D_FIELDS:
        raise ValueError("invalid web visit fields")
    if type(payload["schema_version"]) is not int or payload["schema_version"] != 1:
        raise ValueError("invalid web visit schema")
    if payload["event"] != "pageview":
        raise ValueError("invalid web visit event")
    visitor_id = _canonical_installation_id(payload["visitor_id"])
    event_id = _canonical_installation_id(payload["event_id"])
    if visitor_id is None or event_id is None:
        raise ValueError("invalid anonymous identity")
    for field, allowed in WEB3D_CATEGORIES.items():
        if not isinstance(payload[field], str) or payload[field] not in allowed:
            raise ValueError("invalid coarse device category")
    return {
        "visitor_id": visitor_id,
        "event_id": event_id,
        **{field: payload[field] for field in WEB3D_CATEGORIES},
    }


def _unavailable_web3d_stats() -> dict:
    return {
        "available": False, "today": None, "last_7_days": None, "last_30_days": None,
        "today_visitors": None, "last_7_days_visitors": None, "last_30_days_visitors": None,
        "daily_30d": [], "visitors": [], "visitor_count_90d": None, "last_visit_at": None,
        "retention_days": 90, "counting_rule": WEB3D_COUNTING_RULE,
        "status_message": "暂时无法读取 3D 网页访问记录。",
    }


class UsageStore:
    def __init__(self, data_dir: Path):
        self.data_dir = data_dir.resolve()
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.database_path = self.data_dir / "usage.sqlite3"
        self.salt_path = self.data_dir / "installation-id.salt"
        self.salt = self._load_or_create_salt()
        self._initialize()

    def _load_or_create_salt(self) -> bytes:
        try:
            descriptor = os.open(
                self.salt_path,
                os.O_WRONLY | os.O_CREAT | os.O_EXCL,
                0o600,
            )
        except FileExistsError:
            salt = self.salt_path.read_bytes()
            if len(salt) != 32:
                raise RuntimeError("invalid installation hash salt")
            return salt
        salt = secrets.token_bytes(32)
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(salt)
            stream.flush()
            os.fsync(stream.fileno())
        return salt

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path, timeout=10)
        connection.execute("PRAGMA busy_timeout = 10000")
        connection.execute("PRAGMA journal_mode = WAL")
        return connection

    def _initialize(self) -> None:
        with closing(self._connect()) as connection, connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS usage_daily (
                    installation_hash TEXT NOT NULL,
                    usage_date TEXT NOT NULL,
                    app_version TEXT NOT NULL,
                    launch_count INTEGER NOT NULL DEFAULT 1 CHECK (launch_count > 0),
                    first_seen_at TEXT NOT NULL,
                    last_seen_at TEXT NOT NULL,
                    PRIMARY KEY (installation_hash, usage_date, app_version)
                )
                """
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_usage_daily_date ON usage_daily(usage_date)"
            )

            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS usage_devices (
                    installation_hash TEXT PRIMARY KEY,
                    device_name TEXT,
                    os_name TEXT,
                    os_release TEXT,
                    os_version TEXT,
                    architecture TEXT,
                    first_seen_at TEXT NOT NULL,
                    last_seen_at TEXT NOT NULL,
                    latest_app_version TEXT NOT NULL
                )
                """
            )
            connection.execute(
                """
                INSERT OR IGNORE INTO usage_devices (
                    installation_hash, device_name, os_name, os_release,
                    os_version, architecture, first_seen_at, last_seen_at,
                    latest_app_version
                )
                SELECT
                    daily.installation_hash, NULL, NULL, NULL, NULL, NULL,
                    MIN(daily.first_seen_at), MAX(daily.last_seen_at),
                    (
                        SELECT recent.app_version
                        FROM usage_daily AS recent
                        WHERE recent.installation_hash = daily.installation_hash
                        ORDER BY recent.last_seen_at DESC, recent.app_version DESC
                        LIMIT 1
                    )
                FROM usage_daily AS daily
                GROUP BY daily.installation_hash
                """
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_usage_devices_last_seen "
                "ON usage_devices(last_seen_at)"
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS web3d_visitors (
                    visitor_hash TEXT PRIMARY KEY,
                    device_type TEXT NOT NULL,
                    os_family TEXT NOT NULL,
                    browser_family TEXT NOT NULL,
                    first_seen_at TEXT NOT NULL,
                    last_seen_at TEXT NOT NULL
                )
                """
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS web3d_daily (
                    visitor_hash TEXT NOT NULL,
                    visit_date TEXT NOT NULL,
                    visits INTEGER NOT NULL CHECK (visits > 0),
                    first_seen_at TEXT NOT NULL,
                    last_seen_at TEXT NOT NULL,
                    PRIMARY KEY (visitor_hash, visit_date)
                )
                """
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS web3d_events (
                    event_hash TEXT PRIMARY KEY,
                    received_at TEXT NOT NULL
                )
                """
            )
            connection.execute("CREATE INDEX IF NOT EXISTS idx_web3d_daily_date ON web3d_daily(visit_date)")
            connection.execute("CREATE INDEX IF NOT EXISTS idx_web3d_visitors_seen ON web3d_visitors(last_seen_at)")
            connection.execute("CREATE INDEX IF NOT EXISTS idx_web3d_events_seen ON web3d_events(received_at)")
            self._prune_web3d(connection, datetime.now(CHINA_TIMEZONE))

    @staticmethod
    def _prune_web3d(connection: sqlite3.Connection, now: datetime) -> None:
        first_day = (now.date() - timedelta(days=89)).isoformat()
        connection.execute("DELETE FROM web3d_daily WHERE visit_date < ?", (first_day,))
        connection.execute("DELETE FROM web3d_visitors WHERE last_seen_at < ?", (first_day,))
        connection.execute(
            "DELETE FROM web3d_events WHERE received_at < ?",
            ((now - timedelta(days=7)).isoformat(),),
        )

    def _web3d_hash(self, domain: str, identity: str) -> str:
        return hmac.new(
            self.salt, f"{domain}:{identity}".encode("ascii"), hashlib.sha256,
        ).hexdigest()

    def record_web3d_visit(self, payload: object, now: datetime | None = None) -> None:
        visit = _validate_web3d_payload(payload)
        now = now or datetime.now(CHINA_TIMEZONE)
        if now.tzinfo is None or now.utcoffset() is None:
            raise ValueError("web visit statistics require an aware datetime")
        now = now.astimezone(CHINA_TIMEZONE).replace(microsecond=0)
        timestamp = now.isoformat()
        visitor_hash = self._web3d_hash("web3d-visitor", visit["visitor_id"])
        event_hash = self._web3d_hash("web3d-event", visit["event_id"])
        with closing(self._connect()) as connection, connection:
            connection.execute("BEGIN IMMEDIATE")
            self._prune_web3d(connection, now)
            inserted = connection.execute(
                "INSERT OR IGNORE INTO web3d_events(event_hash, received_at) VALUES (?, ?)",
                (event_hash, timestamp),
            )
            if inserted.rowcount == 0:
                return
            connection.execute(
                """
                INSERT INTO web3d_visitors (
                    visitor_hash, device_type, os_family, browser_family,
                    first_seen_at, last_seen_at
                ) VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(visitor_hash) DO UPDATE SET
                    device_type = excluded.device_type,
                    os_family = excluded.os_family,
                    browser_family = excluded.browser_family,
                    first_seen_at = MIN(web3d_visitors.first_seen_at, excluded.first_seen_at),
                    last_seen_at = MAX(web3d_visitors.last_seen_at, excluded.last_seen_at)
                """,
                (visitor_hash, visit["device_type"], visit["os_family"], visit["browser_family"], timestamp, timestamp),
            )
            connection.execute(
                """
                INSERT INTO web3d_daily(visitor_hash, visit_date, visits, first_seen_at, last_seen_at)
                VALUES (?, ?, 1, ?, ?)
                ON CONFLICT(visitor_hash, visit_date) DO UPDATE SET
                    visits = web3d_daily.visits + 1,
                    first_seen_at = MIN(web3d_daily.first_seen_at, excluded.first_seen_at),
                    last_seen_at = MAX(web3d_daily.last_seen_at, excluded.last_seen_at)
                """,
                (visitor_hash, now.date().isoformat(), timestamp, timestamp),
            )

    def aggregate_web3d_stats(self, now: datetime | None = None) -> dict:
        now = now or datetime.now(CHINA_TIMEZONE)
        if now.tzinfo is None or now.utcoffset() is None:
            raise ValueError("web visit statistics require an aware datetime")
        now = now.astimezone(CHINA_TIMEZONE).replace(microsecond=0)
        today = now.date()
        thirty_start = (today - timedelta(days=29)).isoformat()
        seven_start = (today - timedelta(days=6)).isoformat()
        with closing(self._connect()) as connection, connection:
            self._prune_web3d(connection, now)
            totals = {}
            for key, start in (("today", today.isoformat()), ("last_7_days", seven_start),
                               ("last_30_days", thirty_start)):
                row = connection.execute(
                    "SELECT COALESCE(SUM(visits), 0), COUNT(DISTINCT visitor_hash) "
                    "FROM web3d_daily WHERE visit_date >= ? AND visit_date <= ?",
                    (start, today.isoformat()),
                ).fetchone()
                totals[key] = row[0]
                totals[key + "_visitors"] = row[1]
            day_rows = {
                row[0]: {"date": row[0], "visits": row[1], "visitors": row[2]}
                for row in connection.execute(
                    "SELECT visit_date, SUM(visits), COUNT(DISTINCT visitor_hash) "
                    "FROM web3d_daily WHERE visit_date >= ? AND visit_date <= ? "
                    "GROUP BY visit_date ORDER BY visit_date DESC",
                    (thirty_start, today.isoformat()),
                )
            }
            visitor_rows = connection.execute(
                """
                SELECT visitor.visitor_hash, visitor.device_type, visitor.os_family,
                    visitor.browser_family, MIN(daily.first_seen_at), MAX(daily.last_seen_at),
                    SUM(daily.visits)
                FROM web3d_visitors AS visitor
                JOIN web3d_daily AS daily ON daily.visitor_hash = visitor.visitor_hash
                GROUP BY visitor.visitor_hash
                ORDER BY MAX(daily.last_seen_at) DESC, visitor.visitor_hash
                LIMIT 100
                """
            ).fetchall()
            visitor_count = connection.execute("SELECT COUNT(*) FROM web3d_visitors").fetchone()[0]
            last_visit = connection.execute("SELECT MAX(last_seen_at) FROM web3d_daily").fetchone()[0]
        daily = []
        for offset in range(30):
            day = (today - timedelta(days=offset)).isoformat()
            daily.append(day_rows.get(day, {"date": day, "visits": 0, "visitors": 0}))
        return {
            "available": True,
            **totals,
            "daily_30d": daily,
            "last_visit_at": last_visit,
            "visitor_count_90d": visitor_count,
            "visitors": [
                {
                    "device_code": "访客-" + self._web3d_hash("admin-web3d", row[0])[:10].upper(),
                    "device_type": row[1], "os_family": row[2], "browser_family": row[3],
                    "first_seen_at": row[4], "last_seen_at": row[5], "visits_90d": row[6],
                }
                for row in visitor_rows
            ],
            "retention_days": 90,
            "counting_rule": WEB3D_COUNTING_RULE,
            "status_message": "访问次数与匿名浏览器访客分别统计，不与客户端安装编号关联。",
        }

    def record_launch(
        self,
        installation_id: str,
        app_version: str,
        device_info: dict[str, str] | None = None,
    ) -> None:
        now = datetime.now(CHINA_TIMEZONE).replace(microsecond=0)
        timestamp = now.isoformat()
        installation_hash = hmac.new(
            self.salt,
            installation_id.encode("ascii"),
            hashlib.sha256,
        ).hexdigest()
        details = device_info or {}
        with closing(self._connect()) as connection, connection:
            connection.execute(
                """
                INSERT INTO usage_devices (
                    installation_hash, device_name, os_name, os_release,
                    os_version, architecture, first_seen_at, last_seen_at,
                    latest_app_version
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(installation_hash)
                DO UPDATE SET
                    device_name = COALESCE(excluded.device_name, usage_devices.device_name),
                    os_name = COALESCE(excluded.os_name, usage_devices.os_name),
                    os_release = COALESCE(excluded.os_release, usage_devices.os_release),
                    os_version = COALESCE(excluded.os_version, usage_devices.os_version),
                    architecture = COALESCE(excluded.architecture, usage_devices.architecture),
                    last_seen_at = excluded.last_seen_at,
                    latest_app_version = excluded.latest_app_version
                """,
                (
                    installation_hash,
                    details.get("device_name"),
                    details.get("os_name"),
                    details.get("os_release"),
                    details.get("os_version"),
                    details.get("architecture"),
                    timestamp,
                    timestamp,
                    app_version,
                ),
            )
            connection.execute(
                """
                INSERT INTO usage_daily (
                    installation_hash, usage_date, app_version,
                    launch_count, first_seen_at, last_seen_at
                ) VALUES (?, ?, ?, 1, ?, ?)
                ON CONFLICT(installation_hash, usage_date, app_version)
                DO UPDATE SET
                    launch_count = usage_daily.launch_count + 1,
                    last_seen_at = excluded.last_seen_at
                """,
                (installation_hash, now.date().isoformat(), app_version, timestamp, timestamp),
            )

    def _device_code(self, installation_hash: str) -> str:
        digest = hmac.new(
            self.salt,
            f"admin-device:{installation_hash}".encode("ascii"),
            hashlib.sha256,
        ).hexdigest()
        return f"设备-{digest[:8].upper()}"

    def aggregate_stats(self) -> dict:
        now = datetime.now(CHINA_TIMEZONE).replace(microsecond=0)
        today = now.date()
        seven_days = (today - timedelta(days=6)).isoformat()
        thirty_days = (today - timedelta(days=29)).isoformat()
        with closing(self._connect()) as connection:
            totals = connection.execute(
                """
                SELECT COUNT(DISTINCT installation_hash), COALESCE(SUM(launch_count), 0)
                FROM usage_daily
                """
            ).fetchone()
            today_totals = connection.execute(
                """
                SELECT COUNT(DISTINCT installation_hash), COALESCE(SUM(launch_count), 0)
                FROM usage_daily WHERE usage_date = ?
                """,
                (today.isoformat(),),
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
                    ORDER BY usage_date DESC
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
                    ORDER BY app_version DESC
                    """,
                    (thirty_days,),
                )
            ]
            device_rows = connection.execute(
                """
                SELECT
                    devices.installation_hash,
                    devices.device_name,
                    devices.os_name,
                    devices.os_release,
                    devices.os_version,
                    devices.architecture,
                    devices.first_seen_at,
                    devices.last_seen_at,
                    devices.latest_app_version,
                    COALESCE(SUM(daily.launch_count), 0)
                FROM usage_devices AS devices
                LEFT JOIN usage_daily AS daily
                    ON daily.installation_hash = devices.installation_hash
                GROUP BY
                    devices.installation_hash,
                    devices.device_name,
                    devices.os_name,
                    devices.os_release,
                    devices.os_version,
                    devices.architecture,
                    devices.first_seen_at,
                    devices.last_seen_at,
                    devices.latest_app_version
                ORDER BY devices.last_seen_at DESC, devices.installation_hash
                """
            ).fetchall()
            devices = [
                {
                    "device_code": self._device_code(row[0]),
                    "device_name": row[1],
                    "os_name": row[2],
                    "os_release": row[3],
                    "os_version": row[4],
                    "architecture": row[5],
                    "first_seen_at": row[6],
                    "last_seen_at": row[7],
                    "latest_app_version": row[8],
                    "launches": row[9],
                }
                for row in device_rows
            ]
        return {
            "generated_at": now.isoformat(),
            "all_time_installations": totals[0],
            "all_time_launches": totals[1],
            "today_installations": today_totals[0],
            "today_launches": today_totals[1],
            "active_installations_7d": active_7,
            "active_installations_30d": active_30,
            "daily_30d": daily,
            "versions_30d": versions,
            "devices": devices,
        }


class UsageRequestHandler(BaseHTTPRequestHandler):
    server_version = "LvLvShunUsage/1"
    sys_version = ""

    @property
    def store(self) -> UsageStore:
        return self.server.usage_store  # type: ignore[attr-defined]

    @property
    def admin_password(self) -> str:
        return self.server.admin_password  # type: ignore[attr-defined]

    def log_message(self, _format: str, *_args) -> None:
        # Do not persist client addresses or request payloads in the service journal.
        return

    def _send_json(self, status: int, payload: dict) -> None:
        body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        if self.path == "/health":
            self._send_json(200, {"ok": True})
        else:
            self._send_json(404, {"accepted": False})

    def do_POST(self) -> None:
        if self.path == ADMIN_STATS_PATH:
            self._handle_admin_stats()
            return
        if self.path == WEB3D_VISIT_PATH:
            self._handle_web3d_visit()
            return
        if self.path != ENDPOINT_PATH:
            self._send_json(404, {"accepted": False})
            return
        if self.headers.get_content_type() != "application/json":
            self._send_json(415, {"accepted": False})
            return
        try:
            content_length = int(self.headers.get("Content-Length", ""))
        except ValueError:
            content_length = -1
        if content_length <= 0 or content_length > MAX_REQUEST_BYTES:
            self._send_json(413, {"accepted": False})
            return
        try:
            raw = self.rfile.read(content_length)
            payload = json.loads(raw.decode("utf-8"))
            installation_id, app_version, device_info = _validate_payload(payload)
        except (UnicodeDecodeError, ValueError, TypeError, json.JSONDecodeError):
            self._send_json(400, {"accepted": False})
            return
        try:
            self.store.record_launch(installation_id, app_version, device_info)
        except sqlite3.Error:
            self._send_json(503, {"accepted": False})
            return
        self._send_json(200, {"accepted": True})

    def _handle_web3d_visit(self) -> None:
        if self.headers.get_content_type() != "application/json":
            self._send_json(415, {"accepted": False})
            return
        try:
            content_length = int(self.headers.get("Content-Length", ""))
        except ValueError:
            content_length = -1
        if content_length <= 0 or content_length > MAX_WEB3D_REQUEST_BYTES:
            self._send_json(413, {"accepted": False})
            return
        try:
            payload = json.loads(self.rfile.read(content_length).decode("utf-8"))
            self.store.record_web3d_visit(payload)
        except (UnicodeDecodeError, ValueError, TypeError, json.JSONDecodeError):
            self._send_json(400, {"accepted": False})
            return
        except sqlite3.Error:
            self._send_json(503, {"accepted": False})
            return
        self._send_json(200, {"accepted": True})

    def _handle_admin_stats(self) -> None:
        if self.headers.get_content_type() != "application/json":
            self._send_json(415, {"authenticated": False})
            return
        try:
            content_length = int(self.headers.get("Content-Length", ""))
        except ValueError:
            content_length = -1
        if content_length <= 0 or content_length > MAX_ADMIN_REQUEST_BYTES:
            self._send_json(413, {"authenticated": False})
            return
        try:
            raw = self.rfile.read(content_length)
            supplied_password = _validate_admin_payload(json.loads(raw.decode("utf-8")))
        except (UnicodeDecodeError, ValueError, TypeError, json.JSONDecodeError):
            self._send_json(400, {"authenticated": False})
            return
        if not _admin_password_matches(self.admin_password, supplied_password):
            self._send_json(403, {"authenticated": False})
            return
        try:
            stats = self.store.aggregate_stats()
        except sqlite3.Error:
            self._send_json(503, {"authenticated": False})
            return
        try:
            stats["web_3d_visits"] = self.store.aggregate_web3d_stats()
        except sqlite3.Error:
            stats["web_3d_visits"] = _unavailable_web3d_stats()
        self._send_json(200, {"authenticated": True, "stats": stats})


class UsageServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, address: tuple[str, int], store: UsageStore, admin_password: str = ""):
        super().__init__(address, UsageRequestHandler)
        self.usage_store = store
        self.admin_password = admin_password


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8310)
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=Path(os.environ.get("LVLVSHUN_OFFICIAL_API_DATA_DIR", "/var/lib/lvlvshun-official-api")),
    )
    args = parser.parse_args()
    if args.host not in {"127.0.0.1", "::1"}:
        raise SystemExit("The usage API must bind to loopback only.")
    admin_password = os.environ.get("LVLVSHUN_USAGE_ADMIN_PASSWORD", "")
    if not admin_password or len(admin_password) > MAX_ADMIN_PASSWORD_CHARS:
        raise SystemExit("LVLVSHUN_USAGE_ADMIN_PASSWORD is not configured correctly.")
    os.umask(0o077)
    server = UsageServer((args.host, args.port), UsageStore(args.data_dir), admin_password)
    server.serve_forever(poll_interval=0.25)


if __name__ == "__main__":
    main()
