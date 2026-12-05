# jamf-ios-fleet-tools

A small Python CLI for the day-to-day questions of running an iOS/iPadOS fleet in **Jamf Pro**:

- Which mobile devices are still behind the iOS version I want everyone on?
- What versions of my must-have apps are actually installed across the fleet?
- Send an OS-update or app-update command to the stragglers, **without** accidentally sending it to everyone.

I'm a Jamf Pro administrator for a large iOS fleet and kept re-writing these one-off scripts. This is the clean, generic version. It contains no organization-specific data: the server URL, credentials and app list all come from environment variables and arguments.

> **Safety defaults.** Update commands are **dry-run unless you pass `--apply`**, and are capped at 25 devices per run (`--max-devices`). Reports never include device names or serial numbers; device IDs are added only with `--include-device-ids`.

## Setup

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

cp .env.example .env          # fill in your values; .env is gitignored
set -a; source .env; set +a
```

Create an **API Role and Client** in Jamf Pro (Settings → API roles and clients) using the least privilege you can: *Read Mobile Devices* for the reports, plus the relevant send-command privileges only if you will use `--apply`. The tool authenticates with OAuth client credentials (`POST /api/oauth/token`).

## Usage

```bash
# Devices running something older than 18.2
python -m jamf_fleet behind --target 18.2

# Installed versions of apps (bundle IDs from flags and/or a file)
python -m jamf_fleet apps --bundle-id com.example.clinicalapp --apps-file examples/apps.txt

# One combined, anonymous JSON report (feeds the grok-fleet-advisor project)
python -m jamf_fleet report --target 18.2 --bundle-id com.example.clinicalapp > fleet.json

# Preview an OS update for devices behind 18.2 (nothing is sent)
python -m jamf_fleet update-os --target 18.2

# Really send it, to at most 10 devices
python -m jamf_fleet update-os --target 18.2 --apply --max-devices 10

# Preview / send app updates to devices not on the newest version seen in your fleet
python -m jamf_fleet update-apps --bundle-id com.example.clinicalapp
```

## How it works

| Piece | What it does |
|---|---|
| `client.py` | OAuth token handling (cached until near expiry) and paging through `GET /api/v2/mobile-devices/detail?section=GENERAL&section=APPLICATIONS`. |
| `versions.py` | Version parsing, so `18.10 > 18.9` and `18.1 (a)` (Rapid Security Response) compares as `18.1`. |
| `reports.py` | Pure functions: devices behind a target, OS distribution, per-app version counts, the combined report. |
| `commands.py` | Builds update requests and sends them only when not in dry-run. |
| `cli.py` | The command line. |

## Honest limitations

- The inventory calls (`/api/oauth/token`, `/api/v2/mobile-devices/detail`) follow Jamf's published docs.
- The **update payloads** (`/api/v1/managed-software-updates/plans` for OS updates, `INSTALL_APPLICATION` via `/api/v2/mdm/commands` for apps) also follow the public docs, but I have **not** run `--apply` against a live server from this repository. Try it on one lab device first, and check the payload with the dry run.
- "Newest app version" means the newest version seen in *your* inventory, not the App Store's.
- Jamf Pro's own App Store app auto-update settings are usually the better answer for routine app updates; this tool is for targeted nudges.

## Tests

Unit tests use a fake HTTP session. No network access or Jamf server is needed.

```bash
pytest -q
```

## License

MIT, see [LICENSE](LICENSE).
