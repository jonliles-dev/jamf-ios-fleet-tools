import json

import pytest

from jamf_fleet import cli, commands, reports
from jamf_fleet.client import JamfClient, JamfError
from jamf_fleet.versions import compare_versions, is_older, parse_version

from fakes import FakeSession, device

APP = "com.example.clinicalapp"


def fleet():
    return [
        device(1, "18.2", {APP: "10.2"}),
        device(2, "17.6.1", {APP: "10.1"}),
        device(3, "18.1 (a)", {APP: "10.2"}),
        device(4, "16.7", {}),
        device(5, None, {APP: "10.1"}),
    ]


def test_version_parsing_and_comparison():
    assert parse_version("17.6.1") == (17, 6, 1)
    assert parse_version("18.1 (a)") == (18, 1)
    assert parse_version(None) == ()
    assert compare_versions("18.2", "18.2.0") == 0
    assert compare_versions("18.10", "18.9") == 1
    assert is_older("17.6.1", "18.0") and not is_older("18.2", "18.2") and not is_older(None, "18.0")


def test_devices_behind_skips_unknown_os():
    ids = [reports.device_id(d) for d in reports.devices_behind(fleet(), "18.2")]
    assert ids == ["2", "3", "4"]


def test_app_report_counts_versions_and_outdated():
    (app,) = reports.app_version_report(fleet(), [APP])
    assert app["installed"] == 4 and app["not_installed"] == 1
    assert app["versions"] == {"10.2": 2, "10.1": 2}
    assert app["latest_seen"] == "10.2" and app["outdated"] == 2


def test_report_has_no_names_by_default():
    rep = reports.build_report(fleet(), "18.2", [APP])
    text = json.dumps(rep)
    assert "device-1" not in text and "mgmt-" not in text
    assert rep["behind_target"]["count"] == 3 and rep["total_devices"] == 5
    assert "device_ids" not in rep["behind_target"]
    assert reports.build_report(fleet(), "18.2", [APP], include_devices=True)["behind_target"]["device_ids"] == ["2", "3", "4"]


def test_client_authenticates_and_pages():
    sess = FakeSession(pages=[[device(1, "18.2"), device(2, "18.2")], [device(3, "18.2")]])
    client = JamfClient("https://yourorg.jamfcloud.com/", "id", "secret", session=sess)
    got = client.get_mobile_devices(page_size=2)
    assert [d["mobileDeviceId"] for d in got] == ["1", "2", "3"]
    token_call = sess.calls[0]
    assert token_call[1] == "https://yourorg.jamfcloud.com/api/oauth/token"
    assert token_call[2]["data"]["grant_type"] == "client_credentials"
    assert sess.calls[1][2]["headers"]["Authorization"] == "Bearer tok"
    assert sum(1 for c in sess.calls if c[1].endswith("/oauth/token")) == 1  # token reused


def test_client_requires_credentials_and_reports_auth_failure():
    with pytest.raises(JamfError):
        JamfClient("", "a", "b")
    with pytest.raises(JamfError):
        JamfClient("https://x", "", "")
    bad = JamfClient("https://x", "a", "b", session=FakeSession(token_status=401))
    with pytest.raises(JamfError):
        bad.get_mobile_devices()


def test_payload_shapes():
    p = commands.build_os_update_payload(["1", "2"], "18.2")
    assert p["config"]["specificVersion"] == "18.2" and len(p["devices"]) == 2
    a = commands.build_app_update_payload(["m1"], APP)
    assert a["clientData"] == [{"managementId": "m1", "clientType": "MOBILE_DEVICE"}]
    assert a["commandData"]["identifier"] == APP


def post_calls(sess):
    return [c for c in sess.calls if c[0] == "POST" and "oauth" not in c[1]]


def test_update_os_is_dry_run_by_default(capsys):
    sess = FakeSession(pages=[fleet()])
    client = JamfClient("https://x", "a", "b", session=sess)
    cli.run(["update-os", "--target", "18.2"], client=client)
    assert "DRY RUN" in capsys.readouterr().out
    assert post_calls(sess) == []


def test_update_os_apply_sends_only_devices_behind(capsys):
    sess = FakeSession(pages=[fleet()])
    client = JamfClient("https://x", "a", "b", session=sess)
    cli.run(["update-os", "--target", "18.2", "--apply"], client=client)
    (call,) = post_calls(sess)
    assert call[1].endswith("/api/v1/managed-software-updates/plans")
    assert [d["deviceId"] for d in call[2]["json"]["devices"]] == ["2", "3", "4"]


def test_dry_run_flag_wins_over_apply(capsys):
    sess = FakeSession(pages=[fleet()])
    client = JamfClient("https://x", "a", "b", session=sess)
    cli.run(["update-os", "--target", "18.2", "--apply", "--dry-run"], client=client)
    assert post_calls(sess) == []


def test_max_devices_cap():
    sess = FakeSession(pages=[fleet()])
    client = JamfClient("https://x", "a", "b", session=sess)
    cli.run(["update-os", "--target", "18.2", "--apply", "--max-devices", "1"], client=client)
    assert len(post_calls(sess)[0][2]["json"]["devices"]) == 1


def test_update_apps_targets_lagging_devices_only():
    sess = FakeSession(pages=[fleet()])
    client = JamfClient("https://x", "a", "b", session=sess)
    cli.run(["update-apps", "--bundle-id", APP, "--apply"], client=client)
    (call,) = post_calls(sess)
    assert call[1].endswith("/api/v2/mdm/commands")
    assert [c["managementId"] for c in call[2]["json"]["clientData"]] == ["mgmt-2", "mgmt-5"]


def test_report_command_outputs_json(capsys):
    sess = FakeSession(pages=[fleet()])
    cli.run(["report", "--target", "18.2", "--bundle-id", APP], client=JamfClient("https://x", "a", "b", session=sess))
    data = json.loads(capsys.readouterr().out)
    assert data["schema"] == "jamf-fleet-report/1" and data["apps"][0]["bundle_id"] == APP


def test_apps_requires_bundle_ids():
    sess = FakeSession(pages=[fleet()])
    with pytest.raises(JamfError):
        cli.run(["apps"], client=JamfClient("https://x", "a", "b", session=sess))
