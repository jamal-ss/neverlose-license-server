from __future__ import annotations

import json
import os
import secrets
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


DEFAULT_CONFIG = {
    "bind": "0.0.0.0",
    "port": 8787,
    "appId": "neverlose",
    "adminToken": "",
}


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


@dataclass(slots=True)
class LicenseRecord:
    license_key: str
    note: str
    hwid: str
    machine_name: str
    user_name: str
    created_at: str
    first_seen_at: str
    last_seen_at: str
    last_ip: str
    version: str
    app_id: str
    banned: bool
    banned_reason: str

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> "LicenseRecord":
        return cls(
            license_key=row["license_key"],
            note=row["note"] or "",
            hwid=row["hwid"] or "",
            machine_name=row["machine_name"] or "",
            user_name=row["user_name"] or "",
            created_at=row["created_at"] or "",
            first_seen_at=row["first_seen_at"] or "",
            last_seen_at=row["last_seen_at"] or "",
            last_ip=row["last_ip"] or "",
            version=row["version"] or "",
            app_id=row["app_id"] or "",
            banned=bool(row["banned"]),
            banned_reason=row["banned_reason"] or "",
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "licenseKey": self.license_key,
            "note": self.note,
            "hwid": self.hwid,
            "machineName": self.machine_name,
            "userName": self.user_name,
            "createdAt": self.created_at,
            "firstSeenAt": self.first_seen_at,
            "lastSeenAt": self.last_seen_at,
            "lastIp": self.last_ip,
            "version": self.version,
            "appId": self.app_id,
            "banned": self.banned,
            "bannedReason": self.banned_reason,
        }


class LicenseStore:
    def __init__(self, base_dir: Path | None = None) -> None:
        data_dir = os.environ.get("LICENSE_DATA_DIR") or os.environ.get("DATA_DIR")
        self.base_dir = Path(data_dir or base_dir or Path(__file__).resolve().parent)
        self.db_path = self.base_dir / "licenses.db"
        self.config_path = self.base_dir / "config.json"
        self.base_dir.mkdir(parents=True, exist_ok=True)
        self._config = self._load_or_create_config()
        self._init_db()

    @property
    def config(self) -> dict[str, Any]:
        return self._config

    def _load_or_create_config(self) -> dict[str, Any]:
        if self.config_path.exists():
            with self.config_path.open("r", encoding="utf-8") as handle:
                loaded = json.load(handle)
            config = {**DEFAULT_CONFIG, **loaded}
        else:
            config = DEFAULT_CONFIG.copy()

        if not config.get("adminToken"):
            config["adminToken"] = secrets.token_urlsafe(24)

        env_bind = os.environ.get("BIND") or os.environ.get("HOST")
        env_port = os.environ.get("PORT") or os.environ.get("LICENSE_PORT")
        env_app_id = os.environ.get("APP_ID") or os.environ.get("LICENSE_APP_ID")
        env_admin_token = os.environ.get("ADMIN_TOKEN") or os.environ.get("LICENSE_ADMIN_TOKEN")

        if env_bind:
            config["bind"] = env_bind
        if env_port:
            try:
                config["port"] = int(env_port)
            except ValueError:
                pass
        if env_app_id:
            config["appId"] = env_app_id
        if env_admin_token:
            config["adminToken"] = env_admin_token

        with self.config_path.open("w", encoding="utf-8") as handle:
            json.dump(config, handle, indent=2)

        return config

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.db_path)
        connection.row_factory = sqlite3.Row
        return connection

    def _init_db(self) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS licenses (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    license_key TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL DEFAULT '',
                    hwid TEXT NOT NULL DEFAULT '',
                    machine_name TEXT NOT NULL DEFAULT '',
                    user_name TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    first_seen_at TEXT NOT NULL DEFAULT '',
                    last_seen_at TEXT NOT NULL DEFAULT '',
                    last_ip TEXT NOT NULL DEFAULT '',
                    version TEXT NOT NULL DEFAULT '',
                    app_id TEXT NOT NULL DEFAULT '',
                    banned INTEGER NOT NULL DEFAULT 0,
                    banned_reason TEXT NOT NULL DEFAULT ''
                )
                """
            )
            connection.commit()

    def _make_key(self) -> str:
        parts = [secrets.token_hex(2).upper() for _ in range(4)]
        return "NL-" + "-".join(parts)

    def create_license(self, note: str = "") -> dict[str, Any]:
        created_at = utc_now_iso()
        while True:
            license_key = self._make_key()
            try:
                with self._connect() as connection:
                    connection.execute(
                        """
                        INSERT INTO licenses (
                            license_key,
                            note,
                            created_at
                        ) VALUES (?, ?, ?)
                        """,
                        (license_key, note.strip(), created_at),
                    )
                    connection.commit()
                return {"ok": True, "message": "License created.", "licenseKey": license_key}
            except sqlite3.IntegrityError:
                continue

    def list_licenses(self) -> dict[str, Any]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT *
                FROM licenses
                ORDER BY
                    CASE WHEN last_seen_at = '' THEN 1 ELSE 0 END,
                    last_seen_at DESC,
                    created_at DESC
                """
            ).fetchall()

        licenses = [LicenseRecord.from_row(row).to_dict() for row in rows]
        return {"ok": True, "licenses": licenses}

    def set_ban_state(self, license_key: str, banned: bool, reason: str = "") -> dict[str, Any]:
        clean_key = license_key.strip().upper()
        if not clean_key:
            return {"ok": False, "message": "License key is required."}

        with self._connect() as connection:
            updated = connection.execute(
                """
                UPDATE licenses
                SET banned = ?, banned_reason = ?
                WHERE license_key = ?
                """,
                (1 if banned else 0, reason.strip(), clean_key),
            )
            connection.commit()

        if updated.rowcount == 0:
            return {"ok": False, "message": "License key not found."}

        return {
            "ok": True,
            "message": "License banned." if banned else "License unbanned.",
        }

    def _touch_record(
        self,
        connection: sqlite3.Connection,
        license_key: str,
        hwid: str,
        machine_name: str,
        user_name: str,
        version: str,
        app_id: str,
        client_ip: str,
        first_seen: bool,
    ) -> None:
        now = utc_now_iso()
        if first_seen:
            connection.execute(
                """
                UPDATE licenses
                SET hwid = ?,
                    machine_name = ?,
                    user_name = ?,
                    first_seen_at = ?,
                    last_seen_at = ?,
                    last_ip = ?,
                    version = ?,
                    app_id = ?
                WHERE license_key = ?
                """,
                (hwid, machine_name, user_name, now, now, client_ip, version, app_id, license_key),
            )
        else:
            connection.execute(
                """
                UPDATE licenses
                SET machine_name = ?,
                    user_name = ?,
                    last_seen_at = ?,
                    last_ip = ?,
                    version = ?,
                    app_id = ?
                WHERE license_key = ?
                """,
                (machine_name, user_name, now, client_ip, version, app_id, license_key),
            )

    def _validate_common(
        self,
        license_key: str,
        hwid: str,
        machine_name: str,
        user_name: str,
        version: str,
        app_id: str,
        client_ip: str,
        allow_first_bind: bool,
    ) -> dict[str, Any]:
        clean_key = license_key.strip().upper()
        clean_hwid = hwid.strip().upper()
        if not clean_key:
            return {"ok": False, "message": "License key is required."}
        if not clean_hwid:
            return {"ok": False, "message": "HWID is required."}

        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM licenses WHERE license_key = ?",
                (clean_key,),
            ).fetchone()
            if row is None:
                return {"ok": False, "message": "License key not found."}

            record = LicenseRecord.from_row(row)
            if record.banned:
                return {"ok": False, "message": "License banned.", "banned": True, "license": record.to_dict()}

            stored_hwid = record.hwid.strip().upper()
            if not stored_hwid:
                if not allow_first_bind:
                    return {"ok": False, "message": "License is not activated yet."}
                self._touch_record(connection, clean_key, clean_hwid, machine_name, user_name, version, app_id, client_ip, True)
                connection.commit()
                row = connection.execute(
                    "SELECT * FROM licenses WHERE license_key = ?",
                    (clean_key,),
                ).fetchone()
                return {
                    "ok": True,
                    "message": "License activated.",
                    "license": LicenseRecord.from_row(row).to_dict(),
                }

            if stored_hwid != clean_hwid:
                return {
                    "ok": False,
                    "message": "License is already bound to another device.",
                    "boundHwid": stored_hwid,
                    "license": record.to_dict(),
                }

            self._touch_record(connection, clean_key, clean_hwid, machine_name, user_name, version, app_id, client_ip, False)
            connection.commit()
            row = connection.execute(
                "SELECT * FROM licenses WHERE license_key = ?",
                (clean_key,),
            ).fetchone()
            return {
                "ok": True,
                "message": "License valid.",
                "license": LicenseRecord.from_row(row).to_dict(),
            }

    def activate_license(
        self,
        license_key: str,
        hwid: str,
        machine_name: str,
        user_name: str,
        version: str,
        app_id: str,
        client_ip: str,
    ) -> dict[str, Any]:
        return self._validate_common(license_key, hwid, machine_name, user_name, version, app_id, client_ip, True)

    def check_license(
        self,
        license_key: str,
        hwid: str,
        machine_name: str,
        user_name: str,
        version: str,
        app_id: str,
        client_ip: str,
    ) -> dict[str, Any]:
        return self._validate_common(license_key, hwid, machine_name, user_name, version, app_id, client_ip, False)
