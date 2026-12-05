"""Build (and optionally send) update commands. Everything defaults to dry-run.

NOTE: payload shapes follow Jamf's public Pro API documentation but have not been run against a
live server by the author. Test with --apply on one lab device before using on a real fleet.
"""

from __future__ import annotations

from typing import Any, Dict, List, Tuple

OS_UPDATE_PATH = "/api/v1/managed-software-updates/plans"
MDM_COMMAND_PATH = "/api/v2/mdm/commands"


def build_os_update_payload(device_ids: List[str], target_version: str, action: str = "DOWNLOAD_INSTALL") -> Dict[str, Any]:
    """Managed Software Update plan for specific mobile devices and a specific iOS version."""
    return {
        "devices": [{"objectType": "MOBILE_DEVICE", "deviceId": str(i)} for i in device_ids],
        "config": {
            "updateAction": action,
            "versionType": "SPECIFIC_VERSION",
            "specificVersion": target_version,
        },
    }


def build_app_update_payload(management_ids: List[str], bundle_id: str) -> Dict[str, Any]:
    """MDM InstallApplication for an already-managed app (re-pushing it makes iOS fetch the latest version)."""
    return {
        "clientData": [{"managementId": m, "clientType": "MOBILE_DEVICE"} for m in management_ids],
        "commandData": {"commandType": "INSTALL_APPLICATION", "identifier": bundle_id},
    }


def plan_os_update(device_ids: List[str], target_version: str) -> List[Tuple[str, Dict[str, Any]]]:
    return [(OS_UPDATE_PATH, build_os_update_payload(device_ids, target_version))]


def plan_app_updates(management_ids: List[str], bundle_ids: List[str]) -> List[Tuple[str, Dict[str, Any]]]:
    return [(MDM_COMMAND_PATH, build_app_update_payload(management_ids, b)) for b in bundle_ids]


def run_plan(client, plan: List[Tuple[str, Dict[str, Any]]], dry_run: bool = True) -> List[Dict[str, Any]]:
    """Return one result per request. With dry_run (the default) nothing is sent."""
    results = []
    for path, payload in plan:
        if dry_run:
            results.append({"path": path, "payload": payload, "sent": False})
        else:
            results.append({"path": path, "payload": payload, "sent": True, "response": client.post_json(path, payload)})
    return results
