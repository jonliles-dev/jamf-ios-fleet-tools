"""Command line entry point:  python -m jamf_fleet <command> --help"""

from __future__ import annotations

import argparse
import json
import sys
from typing import List, Optional

from . import commands, reports
from .client import JamfClient, JamfError

def _load_bundle_ids(args) -> List[str]:
    ids = list(args.bundle_id or [])
    if args.apps_file:
        with open(args.apps_file) as fh:
            ids += [line.strip() for line in fh if line.strip() and not line.startswith("#")]
    if not ids:
        raise JamfError("Give at least one app with --bundle-id or --apps-file")
    return ids


def _add_common(p: argparse.ArgumentParser) -> None:
    p.add_argument("--bundle-id", action="append", help="App bundle ID (repeatable)")
    p.add_argument("--apps-file", help="Text file with one bundle ID per line (# comments allowed)")


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="jamf-fleet", description="iOS fleet reporting and update helper for Jamf Pro")
    sub = ap.add_subparsers(dest="cmd", required=True)

    b = sub.add_parser("behind", help="List mobile devices running an OS older than --target")
    b.add_argument("--target", required=True, help="Target iOS/iPadOS version, e.g. 18.2")
    b.add_argument("--json", action="store_true")

    a = sub.add_parser("apps", help="Installed versions of must-have apps across devices")
    _add_common(a)
    a.add_argument("--json", action="store_true")

    r = sub.add_parser("report", help="Combined JSON report (input for grok-fleet-advisor)")
    r.add_argument("--target", required=True)
    _add_common(r)
    r.add_argument("--include-device-ids", action="store_true", help="Include IDs of devices behind target")

    for name, helptext in (("update-os", "Send an OS update plan to devices behind --target"),
                           ("update-apps", "Push app updates to devices missing the newest app version")):
        u = sub.add_parser(name, help=helptext + " (dry-run unless --apply)")
        if name == "update-os":
            u.add_argument("--target", required=True)
        else:
            _add_common(u)
        u.add_argument("--apply", action="store_true", help="Actually send. Default is dry-run.")
        u.add_argument("--dry-run", action="store_true", help="Explicit dry-run (already the default)")
        u.add_argument("--max-devices", type=int, default=25, help="Safety cap per run (default 25)")
    return ap


def _print_behind(devices, target, as_json):
    rows = [{"id": reports.device_id(d), "name": reports.device_name(d), "os": reports.device_os(d)} for d in devices]
    if as_json:
        print(json.dumps(rows, indent=2))
    else:
        print(f"{len(rows)} device(s) older than {target}")
        for r in rows:
            print(f"  {r['id']:>8}  {r['os'] or '?':<8}  {r['name']}")


def run(argv: Optional[List[str]] = None, client: Optional[JamfClient] = None, out=None) -> int:
    args = build_parser().parse_args(argv)
    client = client or JamfClient.from_env()
    devices = client.get_mobile_devices()

    if args.cmd == "behind":
        _print_behind(reports.devices_behind(devices, args.target), args.target, args.json)
    elif args.cmd == "apps":
        data = reports.app_version_report(devices, _load_bundle_ids(args))
        if args.json:
            print(json.dumps(data, indent=2))
        else:
            for app in data:
                print(f"{app['name']} ({app['bundle_id']}): {app['installed']} installed, "
                      f"{app['not_installed']} without, {app['outdated']} behind {app['latest_seen']}")
                for v, n in app["versions"].items():
                    print(f"    {v}: {n}")
    elif args.cmd == "report":
        print(json.dumps(reports.build_report(devices, args.target, _load_bundle_ids(args), args.include_device_ids), indent=2))
    elif args.cmd in ("update-os", "update-apps"):
        dry = not args.apply or args.dry_run
        if args.cmd == "update-os":
            targets = reports.devices_behind(devices, args.target)[: args.max_devices]
            plan = commands.plan_os_update([reports.device_id(d) for d in targets], args.target) if targets else []
        else:
            bundles = _load_bundle_ids(args)
            plan, targets = [], []
            for app in reports.app_version_report(devices, bundles):
                lagging = [d for d in devices if any(
                    a.get("identifier") == app["bundle_id"]
                    and (a.get("shortVersion") or a.get("version")) not in (None, app["latest_seen"])
                    for a in d.get("applications") or [])]
                lagging = [d for d in lagging if reports.management_id(d)][: args.max_devices]
                targets += lagging
                if lagging:
                    plan += commands.plan_app_updates([reports.management_id(d) for d in lagging], [app["bundle_id"]])
        print(f"{'DRY RUN - nothing sent' if dry else 'APPLYING'}: {len(targets)} device target(s), {len(plan)} request(s)")
        for res in commands.run_plan(client, plan, dry_run=dry):
            print(json.dumps(res, indent=2))
    return 0


def main() -> None:
    try:
        sys.exit(run())
    except JamfError as exc:
        print(f"error: {exc}", file=sys.stderr)
        sys.exit(2)
