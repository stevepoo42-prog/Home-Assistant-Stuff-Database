# StuffMon as a Home Assistant add-on

Source of truth for the UI is `../index.html` (in the original StuffMon project folder; not part of this repository). After changing it, run `./sync.sh`
to copy it into `stuffmon/` (Docker can only COPY files inside the add-on folder).

## Install (Home Assistant OS / Supervised)
1. Copy the `stuffmon` folder to the `addons` share on your Home Assistant
   (Samba "addons" share, or `/addons/stuffmon` over SSH).
2. Settings → Add-ons → Add-on store → ⋮ → Check for updates (refresh).
3. Under "Local add-ons" open **StuffMon** → Install → Start.
4. Turn on **Show in sidebar**.

Sensors for expiring warranties are created automatically and daily reminder notifications are built in (see `stuffmon/DOCS.md`; set `notify_service` in the add-on Configuration tab for phone alerts).

Data lives in the add-on's `/data/stuffmon.json` (previous save kept as `.bak`),
so it is included in normal Home Assistant backups.

First run: anything already stored in the browser you open it from is uploaded
to the server automatically.
