# Elektro Izklopi (Home Assistant Custom Integration)

Home Assistant integration for Elektro planned outages feed.

It can:
- fetch outages from EMS regional JSON feed
- match outages to your transformer (`SifraTP` preferred, `ImeTP` fallback)
- expose matching outage data as HA sensors
- send email through Gmail API using Google OAuth2 refresh token

## Requirements

- Home Assistant with support for custom integrations
- Internet access from Home Assistant host
- (Optional, for email) Google Cloud project with Gmail API enabled

## Install

### Option A: HACS (Custom Repository)

1. Open HACS in Home Assistant.
2. Go to **Integrations**.
3. Click 3-dot menu -> **Custom repositories**.
4. Add repository URL:
   - `https://github.com/kocbekju/elektroIzklopi`
   - (for private repos, configure GitHub auth/token in HACS)
5. Category: **Integration**.
6. Install **Elektro Izklopi** from HACS.
7. Restart Home Assistant.

This repository includes `hacs.json`, so HACS can detect it as a custom integration repository.

### Option B: Manual install

1. Copy `custom_components/elektro_izklopi/` into your HA config folder:
   - `<config>/custom_components/elektro_izklopi/`
2. Restart Home Assistant.

## Add Integration (Web UI)

1. Go to **Settings -> Devices & Services**.
2. Click **Add Integration**.
3. Search for **Elektro Izklopi**.
4. Fill the form fields.

### Configuration fields

- `Instance name`: display name for this integration instance
- `Region`: dropdown
  - `Maribormesto`
  - `Mariborokolica`
  - `SlovenskaBistrica`
  - `Ptuj`
  - `GornjaRadgona`
  - `MurskaSobota`
- `Region URL override`: optional custom feed URL
- `Update interval (minutes)`: polling interval (use `1440` for daily)
- `Transformer code (SifraTP)`: recommended matcher
- `Transformer name (ImeTP fallback)`: used if `SifraTP` is not set
- `Recipient email for this transformer`: optional per-transformer recipient
- `Notify on matching outages`: enable/disable notification for this transformer
- `Notify one day before outage`: send reminder one day before outage date
- `Notify on outage day`: send reminder on outage date
- `Notification time (HH:MM)`: local time when reminders are sent (for example `18:00`)

### Gmail fields (optional)

If you want email notifications, set all of these:
- `Gmail sender address`
- `Google OAuth Client ID`
- `Google OAuth Client Secret`
- `Google OAuth Refresh Token`
- `Default recipient email` (optional fallback if transformer recipient is empty)

If Gmail is partially filled, config is rejected until all required fields are provided.

## Google / Gmail API setup

1. Open Google Cloud Console.
2. Create or select a project.
3. Enable **Gmail API**.
4. Configure OAuth consent screen.
5. Create OAuth client credentials.
6. Obtain refresh token with scope:
   - `https://www.googleapis.com/auth/gmail.send`
7. Paste credentials into integration config.

## What gets created in Home Assistant

### Sensors

One sensor per configured transformer.

Sensor state:
- number of matching outages

Sensor attributes include:
- selected `region`
- configured matcher details
- full `matching_outages` payload

### Services

- `elektro_izklopi.send_google_mail`
- `elektro_izklopi.send_matching_alerts`

Service example:

```yaml
service: elektro_izklopi.send_matching_alerts
data:
  force: false
```

Optional `manager` can target a specific integration instance by name.

## Notification behavior

Current behavior:
- reminders are sent at configured `HH:MM` local time
- supports both reminder windows: one day before outage and on outage day
- on each reminder run, integration finds matching outages and sends only unsent reminders
- sent fingerprints are stored persistently to avoid duplicates after restart

## Edit configuration later

Go to:
- **Settings -> Devices & Services -> Elektro Izklopi -> Configure**

## Troubleshooting

- Integration not shown in Add Integration:
  - ensure files exist under `custom_components/elektro_izklopi/`
  - restart Home Assistant
- No emails sent:
  - verify Gmail credentials are complete
  - verify refresh token scope includes `gmail.send`
  - check Home Assistant logs for Gmail API errors
- No matching outages:
  - verify `SifraTP` exactly matches feed value
  - if using `ImeTP`, exact name match is required

## Notes

- The feed source is configured per region and can be overridden by URL.
- `SifraTP` is more stable than `ImeTP` and strongly recommended.

## GitHub Release Checklist (HACS)

Use this before publishing a version for HACS users:

1. Bump integration version in `custom_components/elektro_izklopi/manifest.json`.
2. Verify metadata is correct:
   - `hacs.json`
   - `custom_components/elektro_izklopi/manifest.json`
3. Run local checks:
   - `python3 -m py_compile custom_components/elektro_izklopi/*.py`
   - `python3 -m json.tool hacs.json`
   - `python3 -m json.tool custom_components/elektro_izklopi/manifest.json`
4. Commit and push to `main`.
5. Create a GitHub tag/release (for example `v0.1.1`) with release notes.
6. In Home Assistant/HACS:
   - open the custom repo
   - refresh/reload repository data
   - confirm the new version is visible and installable
