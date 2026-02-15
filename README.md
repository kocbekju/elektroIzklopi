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

### Generate `refresh_token` (OAuth Playground, step-by-step)

1. In Google Cloud Console:
   - open **APIs & Services -> OAuth consent screen**
   - publish/test app as needed and add your Google account as test user (if app is in testing mode)
2. Open **APIs & Services -> Credentials** and create **OAuth client ID** (Web application).
3. Add this redirect URI to that OAuth client:
   - `https://developers.google.com/oauthplayground`
4. Copy `client_id` and `client_secret`.
5. Open OAuth Playground:
   - `https://developers.google.com/oauthplayground`
6. Click gear icon (top-right), enable **Use your own OAuth credentials**.
7. Paste your `client_id` and `client_secret`.
8. In Step 1 scopes, add:
   - `https://www.googleapis.com/auth/gmail.send`
9. Click **Authorize APIs** and sign in with the Gmail account that will send emails.
10. Click **Exchange authorization code for tokens**.
11. Copy the **Refresh token** value.
12. In Home Assistant integration fields set:
   - `sender`: same Gmail account used above
   - `client_id`: from Google Cloud
   - `client_secret`: from Google Cloud
   - `refresh_token`: from OAuth Playground
   - `default_recipient`: your destination email (optional but recommended)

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

## How to find `sifra_tp`

`sifra_tp` is the transformer code in feed field `SifraTP`. Use one of these methods.

### Method A: quick browser check

1. Open region feed URL in browser, for example:
   - `https://emspletnestoritve.azurewebsites.net/Izklopi/Mariborokolica.json`
2. Search for your known transformer name (`ImeTP`) or location text in `RadioObjava`.
3. Read the nearby `SifraTP` value and use it in integration config.

### Method B: command-line filter

If you have `jq` available:

```bash
curl -sS "https://emspletnestoritve.azurewebsites.net/Izklopi/Mariborokolica.json" \
| jq -r '.Izklopi.Izklop[] | [.ImeTP, .SifraTP, .ImeIzvoda, .RadioObjava] | @tsv'
```

Then filter for your area/street/transformer name and copy `SifraTP`.

### Method C: from Home Assistant sensor attributes

1. Configure integration temporarily with `ime_tp`.
2. Open Developer Tools -> States and find your Elektro sensor.
3. In `matching_outages`, inspect entries and copy `SifraTP`.
4. Switch config to `sifra_tp` for reliable matching.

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
