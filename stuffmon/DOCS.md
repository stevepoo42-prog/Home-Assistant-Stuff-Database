# StuffMon

Track items with warranties: purchase date, warranty length, price, store, location,
contact details, and printable QR labels. Open it from the **StuffMon** item in the
Home Assistant sidebar.

Data is stored in the add-on's `/data` folder, so it is included in Home Assistant
backups and shared by every phone/computer that opens the panel.

## Sensors

The add-on creates these entities in Home Assistant and refreshes them whenever you save
and every 15 minutes:

| Entity | State | Notes |
|---|---|---|
| `sensor.stuffmon_items` | number of items | attribute `total_price_paid` |
| `sensor.stuffmon_warranties_active` | warranties still running | |
| `sensor.stuffmon_warranties_expiring_soon` | warranties ending within the "soon" window | attribute `items` (name, expires, days_left, location) |
| `sensor.stuffmon_warranties_expired` | expired warranties | attribute `items` |
| `sensor.stuffmon_next_warranty_expiry` | date of the next expiry | attributes `item`, `days_left`, `location` |

The "soon" window is the add-on option **expiring_soon_days** (default 60).

Note: these are created through the states API, so they don't appear under Settings → Entities
for editing and are rebuilt (within 15 minutes, or on the next save) after a Home Assistant restart.

## Notifications (built in)

Once a day at `notify_time`, StuffMon checks for warranties that end in exactly one of the
`notify_days_before` values (default 30, 7 and 1 days) and sends one message listing them.

| Option | Default | Meaning |
|---|---|---|
| `notify_enabled` | `true` | Turn notifications on/off |
| `notify_time` | `09:00` | Time of day (Home Assistant's time zone) |
| `notify_days_before` | `30, 7, 1` | Days before expiry to remind (0 = on the day) |
| `notify_service` | *(empty)* | Notify service to use, e.g. `mobile_app_your_phone`. Empty = a Home Assistant notification in the sidebar bell |

To get alerts on your phone, set `notify_service` to your phone's notify service
(Developer tools → Actions → search "notify.mobile_app"). Each warranty reminds you only on
those exact days, so there is no daily nagging; if Home Assistant is down on a reminder day,
that reminder is skipped. If a send fails it retries within 15 minutes.

You can still build your own automations from the sensors above.
