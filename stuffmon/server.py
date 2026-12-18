"""Tiny StuffMon server: serves index.html and stores one JSON document.

GET  /api/data  -> stored document, or {"empty": true} before the first save
PUT  /api/data  -> replace the document (previous version kept as .bak)
"""
import calendar, datetime as dt, json, os, shutil, sys, tempfile, threading, urllib.request
try:
    import zoneinfo
except ImportError:  # pragma: no cover
    zoneinfo = None
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

HERE = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.environ.get("DATA_DIR", os.path.join(HERE, "data"))
DATA_FILE = os.path.join(DATA_DIR, "stuffmon.json")
PORT = int(os.environ.get("PORT", "8099"))
MAX_BODY = 20 * 1024 * 1024
os.makedirs(DATA_DIR, exist_ok=True)

# ---- Home Assistant sensors (pushed through the Supervisor's Core API proxy) ----
TOKEN = os.environ.get("SUPERVISOR_TOKEN")
HA_API = os.environ.get("HA_API", "http://supervisor/core/api")
try:
    with open(os.environ.get("OPTIONS_FILE", "/data/options.json")) as f:
        OPTS = json.load(f)
except (OSError, ValueError):
    OPTS = {}
SOON = int(OPTS.get("expiring_soon_days", os.environ.get("EXPIRING_SOON_DAYS", 60)))
NOTIFY_ENABLED = bool(OPTS.get("notify_enabled", True))
NOTIFY_TIME = str(OPTS.get("notify_time", "09:00"))[:5]
NOTIFY_SERVICE = str(OPTS.get("notify_service", "") or "").strip().removeprefix("notify.")
NOTIFY_DAYS = sorted({int(d) for d in OPTS.get("notify_days_before", [30, 7, 1])}, reverse=True)
NOTIFY_STATE = os.path.join(DATA_DIR, "notify_state.json")
sync_event = threading.Event()


def log(*a):
    print(*a, file=sys.stderr, flush=True)


def ha(method, path, body=None):
    req = urllib.request.Request(
        HA_API + path, method=method,
        data=None if body is None else json.dumps(body).encode(),
        headers={"Authorization": "Bearer " + TOKEN, "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read() or b"null")


def local_now():
    try:
        return dt.datetime.now(zoneinfo.ZoneInfo(ha("GET", "/config")["time_zone"]))
    except Exception:
        return dt.datetime.now()


def today():
    return local_now().date()


def expiry(item):
    try:
        months = int(item.get("months") or 0)
        d = dt.date.fromisoformat(item.get("date") or "")
    except ValueError:
        return None
    if months <= 0:
        return None
    y, m = divmod(d.month - 1 + months, 12)
    y, m = d.year + y, m + 1
    return dt.date(y, m, min(d.day, calendar.monthrange(y, m)[1]))


def compute_sensors(doc, now, rows_only=False):
    items = doc.get("items", [])
    rows = []
    for it in items:
        e = expiry(it)
        if e:
            rows.append({"name": it.get("description", "?"), "expires": e.isoformat(),
                         "days_left": (e - now).days, "location": it.get("location") or "", "tag": it.get("tag", "")})
    rows.sort(key=lambda r: r["days_left"])
    if rows_only:
        return rows
    active = [r for r in rows if r["days_left"] >= 0]
    soon = [r for r in active if r["days_left"] <= SOON]
    expired = [r for r in rows if r["days_left"] < 0]
    total = sum(float(i.get("price") or 0) for i in items if str(i.get("price") or "").replace(".", "", 1).isdigit())
    nxt = active[0] if active else None
    keep = lambda lst: lst[:15]  # keep attributes small
    return {
        "sensor.stuffmon_items": (len(items), {"friendly_name": "StuffMon items", "icon": "mdi:package-variant-closed",
                                               "unit_of_measurement": "items", "total_price_paid": round(total, 2)}),
        "sensor.stuffmon_warranties_active": (len(active), {"friendly_name": "StuffMon warranties active", "icon": "mdi:shield-check",
                                                            "unit_of_measurement": "items"}),
        "sensor.stuffmon_warranties_expiring_soon": (len(soon), {"friendly_name": "StuffMon warranties expiring soon", "icon": "mdi:shield-alert",
                                                                 "unit_of_measurement": "items", "within_days": SOON, "items": keep(soon)}),
        "sensor.stuffmon_warranties_expired": (len(expired), {"friendly_name": "StuffMon warranties expired", "icon": "mdi:shield-off",
                                                              "unit_of_measurement": "items", "items": keep(list(reversed(expired)))}),
        "sensor.stuffmon_next_warranty_expiry": (nxt["expires"] if nxt else "unknown",
                                                 {"friendly_name": "StuffMon next warranty expiry", "icon": "mdi:calendar-clock", "device_class": "date",
                                                  **({"item": nxt["name"], "days_left": nxt["days_left"], "location": nxt["location"]} if nxt else {})}),
    }


def push_sensors():
    if not TOKEN:
        return
    try:
        with open(DATA_FILE, "rb") as f:
            doc = json.load(f)
    except (FileNotFoundError, ValueError):
        doc = {"items": []}
    try:
        now = local_now()
        for eid, (state, attrs) in compute_sensors(doc, now.date()).items():
            ha("POST", "/states/" + eid, {"state": state, "attributes": attrs})
        check_notify(doc, now)
    except Exception as e:
        log("sensor/notification update failed:", e)


def when(days):
    return "today" if days == 0 else "tomorrow" if days == 1 else f"in {days} days"


def check_notify(doc, now):
    """Once a day, at/after NOTIFY_TIME, tell the user about warranties that end in exactly N days (N in NOTIFY_DAYS)."""
    if not NOTIFY_ENABLED:
        return
    try:
        hh, mm = (int(x) for x in NOTIFY_TIME.split(":"))
    except ValueError:
        hh, mm = 9, 0
    if (now.hour, now.minute) < (hh, mm):
        return
    try:
        with open(NOTIFY_STATE) as f:
            last = json.load(f).get("last")
    except (OSError, ValueError):
        last = None
    if last == now.date().isoformat():
        return
    rows = [r for r in compute_sensors(doc, now.date(), rows_only=True) if r["days_left"] in NOTIFY_DAYS]
    if not rows:
        return
    lines = [f"• {r['name']} – ends {when(r['days_left'])} ({r['expires']})" + (f" · {r['location']}" if r["location"] else "") for r in rows]
    title = "StuffMon: warranty ending soon"
    message = "\n".join(lines)
    if NOTIFY_SERVICE:
        ha("POST", "/services/notify/" + NOTIFY_SERVICE, {"title": title, "message": message})
    else:
        ha("POST", "/services/persistent_notification/create", {"title": title, "message": message, "notification_id": "stuffmon_warranty"})
    # recorded only after a successful send (an exception above skips this and retries on the next pass)
    with open(NOTIFY_STATE, "w") as f:
        json.dump({"last": now.date().isoformat()}, f)


def sensor_loop():
    push_sensors()
    while True:
        triggered = sync_event.wait(timeout=900)   # refresh at least every 15 min (day rollover, HA restarts)
        if triggered:
            threading.Event().wait(2)               # let rapid edits settle
            sync_event.clear()
        push_sensors()


class Handler(BaseHTTPRequestHandler):
    def _send(self, code, body, ctype="application/json"):
        if isinstance(body, str):
            body = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _path(self):
        return self.path.split("?", 1)[0]

    def do_GET(self):
        path = self._path()
        if path.rstrip("/").endswith("/api/data") or path == "/api/data":
            try:
                with open(DATA_FILE, "rb") as f:
                    self._send(200, f.read())
            except FileNotFoundError:
                self._send(200, '{"empty": true}')
        elif path in ("/", "/index.html"):
            with open(os.path.join(HERE, "index.html"), "rb") as f:
                self._send(200, f.read(), "text/html; charset=utf-8")
        else:
            self._send(404, '{"error": "not found"}')

    def do_PUT(self):
        if not self._path().endswith("/api/data"):
            return self._send(404, '{"error": "not found"}')
        n = int(self.headers.get("Content-Length") or 0)
        if n <= 0 or n > MAX_BODY:
            return self._send(400, '{"error": "bad size"}')
        raw = self.rfile.read(n)
        try:
            doc = json.loads(raw)
            if not isinstance(doc, dict) or not isinstance(doc.get("items"), list):
                raise ValueError("items missing")
        except ValueError:
            return self._send(400, '{"error": "invalid document"}')
        if os.path.exists(DATA_FILE):
            shutil.copyfile(DATA_FILE, DATA_FILE + ".bak")
        fd, tmp = tempfile.mkstemp(dir=DATA_DIR)
        with os.fdopen(fd, "wb") as f:
            f.write(raw)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, DATA_FILE)
        sync_event.set()
        self._send(200, '{"ok": true}')

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    if TOKEN:
        threading.Thread(target=sensor_loop, daemon=True).start()
    else:
        log("No SUPERVISOR_TOKEN: Home Assistant sensors disabled")
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
