"""Pure functions that turn Jamf mobile-device inventory into fleet reports."""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
from typing import Any, Dict, Iterable, List, Optional

from .versions import compare_versions, is_older, parse_version

SCHEMA = "jamf-fleet-report/1"


def device_id(device: Dict[str, Any]) -> str:
    return str(device.get("mobileDeviceId") or device.get("id") or "")


def device_os(device: Dict[str, Any]) -> Optional[str]:
    return (device.get("general") or {}).get("osVersion")


def device_name(device: Dict[str, Any]) -> str:
    return (device.get("general") or {}).get("displayName") or device.get("name") or ""


def management_id(device: Dict[str, Any]) -> Optional[str]:
    return (device.get("general") or {}).get("managementId")


def devices_behind(devices: Iterable[Dict[str, Any]], target: str) -> List[Dict[str, Any]]:
    """Devices whose OS is older than `target`. Devices with no reported OS are skipped."""
    return [d for d in devices if is_older(device_os(d), target)]


def os_distribution(devices: Iterable[Dict[str, Any]]) -> Dict[str, int]:
    counts = Counter(device_os(d) or "unknown" for d in devices)
    return dict(sorted(counts.items(), key=lambda kv: parse_version(kv[0]), reverse=True))


def app_version_report(devices: Iterable[Dict[str, Any]], bundle_ids: Iterable[str]) -> List[Dict[str, Any]]:
    """For each bundle ID: how many devices have it, which versions, and how many lag the newest seen."""
    devices = list(devices)
    report = []
    for bundle in bundle_ids:
        versions: Counter = Counter()
        name = bundle
        not_installed = 0
        for d in devices:
            match = next((a for a in d.get("applications") or [] if a.get("identifier") == bundle), None)
            if match is None:
                not_installed += 1
                continue
            name = match.get("name") or name
            versions[match.get("shortVersion") or match.get("version") or "unknown"] += 1
        latest = None
        for v in versions:
            if latest is None or compare_versions(v, latest) > 0:
                latest = v
        outdated = sum(n for v, n in versions.items() if latest and compare_versions(v, latest) < 0)
        report.append(
            {
                "bundle_id": bundle,
                "name": name,
                "installed": sum(versions.values()),
                "not_installed": not_installed,
                "versions": dict(sorted(versions.items(), key=lambda kv: parse_version(kv[0]), reverse=True)),
                "latest_seen": latest,
                "outdated": outdated,
            }
        )
    return report


def build_report(
    devices: Iterable[Dict[str, Any]],
    target_os: str,
    bundle_ids: Iterable[str],
    include_devices: bool = False,
) -> Dict[str, Any]:
    """Combined, privacy-conscious report. Device names/serials are never included; IDs only on request."""
    devices = list(devices)
    behind = devices_behind(devices, target_os)
    total = len(devices)
    report: Dict[str, Any] = {
        "schema": SCHEMA,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "target_os": target_os,
        "total_devices": total,
        "os_versions": os_distribution(devices),
        "behind_target": {
            "count": len(behind),
            "percent": round(100.0 * len(behind) / total, 1) if total else 0.0,
            "by_version": os_distribution(behind),
        },
        "apps": app_version_report(devices, bundle_ids),
    }
    if include_devices:
        report["behind_target"]["device_ids"] = [device_id(d) for d in behind]
    return report
