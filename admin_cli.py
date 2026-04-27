from __future__ import annotations

import argparse
from pathlib import Path

from service import LicenseStore


def main() -> None:
    parser = argparse.ArgumentParser(description="NeverLose license admin CLI")
    subparsers = parser.add_subparsers(dest="command", required=True)

    create_parser = subparsers.add_parser("create", help="Create a new license key")
    create_parser.add_argument("--note", default="", help="Optional note")

    subparsers.add_parser("list", help="List license keys")

    ban_parser = subparsers.add_parser("ban", help="Ban a license key")
    ban_parser.add_argument("license_key")
    ban_parser.add_argument("--reason", default="Banned by admin")

    unban_parser = subparsers.add_parser("unban", help="Unban a license key")
    unban_parser.add_argument("license_key")

    args = parser.parse_args()
    store = LicenseStore(Path(__file__).resolve().parent)

    if args.command == "create":
        result = store.create_license(args.note)
        print(result["licenseKey"])
        return

    if args.command == "list":
        result = store.list_licenses()
        for item in result["licenses"]:
            status = "BANNED" if item["banned"] else "ACTIVE"
            print(
                f"{item['licenseKey']} | {status} | machine={item['machineName'] or '--'} | "
                f"user={item['userName'] or '--'} | hwid={item['hwid'] or '--'} | last={item['lastSeenAt'] or '--'}"
            )
        return

    if args.command == "ban":
        result = store.set_ban_state(args.license_key, True, args.reason)
        print(result["message"])
        return

    if args.command == "unban":
        result = store.set_ban_state(args.license_key, False)
        print(result["message"])


if __name__ == "__main__":
    main()
