import os, json, urllib.parse, urllib.request, datetime as dt, re
import boto3

# ===== Settings (overridable via env) =====
STALE_HOURS = 24
TIMEZONE = os.getenv("TIMEZONE", "America/Los_Angeles")
DEFAULT_LOOKBACK_DAYS = int(os.getenv("LOOKBACK_DAYS", "45"))
MAX_TXNS = int(os.getenv("MAX_TXNS", "800"))
SKIP_TRACKING_STATUSES = {"DELIVERED"}

# Skip cancelled/refunded labels entirely
EXCLUDE_TX_STATUSES = {"REFUNDED", "CANCELLED", "CANCELED"}

BUSINESS_NAME = os.getenv("BUSINESS_NAME", "Your Store").strip() or "Your Store"
BUSINESS_WEBSITE = (os.getenv("BUSINESS_WEBSITE", "").strip())

# Suppress email if there are no alerts
SUPPRESS_EMAIL_IF_EMPTY = os.getenv("SUPPRESS_EMAIL_IF_EMPTY", "1").strip().lower() in {"1", "true", "yes"}

# Filter: exclude when Ship-To (or return destination for returns) name/company matches these patterns
FILTER_SHIPTO_NAME_PATTERNS = [p.strip().lower() for p in os.getenv("FILTER_SHIPTO_NAME_PATTERNS", "").split(";") if p.strip()]
FILTER_MATCH_MODE = os.getenv("FILTER_MATCH_MODE", "contains").strip().lower()  # 'contains' or 'equals'

# Keep only in-transit returns; once delivered/returned, drop.
KEEP_IN_TRANSIT_RETURNS = os.getenv("KEEP_IN_TRANSIT_RETURNS", "1").strip().lower() in {"1","true","yes"}

# Carrier close times (in TIMEZONE)
CARRIER_CLOSE_TIMES = {
    "weekday": 17,   # 5:00 PM (5pm)
    "saturday": 13,  # 1:00 PM (1pm)
}

ses = boto3.client("ses")

TRACK_LINK = {
    "usps": "https://tools.usps.com/go/TrackConfirmAction?tLabels={tn}",
    "ups": "https://www.ups.com/track?tracknum={tn}",
    "fedex": "https://www.fedex.com/fedextrack/?trknbr={tn}",
    "dhl_express": "https://www.dhl.com/global-en/home/tracking.html?tracking-id={tn}",
    "canada_post": "https://www.canadapost-postescanada.ca/track-reperage/en#/resultList?searchFor={tn}",
}

# ---------- carrier holiday calculations ----------
def get_mlk_day(year: int) -> dt.date:
    """Martin Luther King Jr. Day: third Monday of January"""
    jan1 = dt.date(year, 1, 1)
    # Find first Monday of January
    days_ahead = (0 - jan1.weekday()) % 7  # Monday is 0
    first_monday = jan1 + dt.timedelta(days=days_ahead)
    return first_monday + dt.timedelta(days=14)  # Third Monday

def get_presidents_day(year: int) -> dt.date:
    """Presidents' Day: third Monday of February"""
    feb1 = dt.date(year, 2, 1)
    days_ahead = (0 - feb1.weekday()) % 7
    first_monday = feb1 + dt.timedelta(days=days_ahead)
    return first_monday + dt.timedelta(days=14)

def get_memorial_day(year: int) -> dt.date:
    """Memorial Day: last Monday of May"""
    may31 = dt.date(year, 5, 31)
    days_back = (may31.weekday() - 0) % 7  # Days back to Monday
    if days_back == 0 and may31.day < 31:
        days_back = 7
    return may31 - dt.timedelta(days=days_back)

def get_labor_day(year: int) -> dt.date:
    """Labor Day: first Monday of September"""
    sep1 = dt.date(year, 9, 1)
    days_ahead = (0 - sep1.weekday()) % 7
    return sep1 + dt.timedelta(days=days_ahead)

def get_columbus_day(year: int) -> dt.date:
    """Columbus Day: second Monday of October"""
    oct1 = dt.date(year, 10, 1)
    days_ahead = (0 - oct1.weekday()) % 7
    first_monday = oct1 + dt.timedelta(days=days_ahead)
    return first_monday + dt.timedelta(days=7)

def get_thanksgiving(year: int) -> dt.date:
    """Thanksgiving: fourth Thursday of November"""
    nov1 = dt.date(year, 11, 1)
    days_ahead = (3 - nov1.weekday()) % 7  # Thursday is 3
    first_thursday = nov1 + dt.timedelta(days=days_ahead)
    return first_thursday + dt.timedelta(days=21)  # Fourth Thursday

def get_carrier_holidays(carrier_token: str, year: int) -> set:
    """Get set of dates for carrier holidays for a given year."""
    holidays = set()
    
    # Fixed date holidays
    fixed_holidays = [
        dt.date(year, 1, 1),   # New Year's Day
        dt.date(year, 6, 19),   # Juneteenth
        dt.date(year, 7, 4),    # Independence Day
        dt.date(year, 11, 11),  # Veterans Day
        dt.date(year, 12, 25), # Christmas Day
    ]
    holidays.update(fixed_holidays)
    
    # Calculated holidays
    calculated = [
        get_mlk_day(year),
        get_presidents_day(year),
        get_memorial_day(year),
        get_labor_day(year),
        get_columbus_day(year),
        get_thanksgiving(year),
    ]
    holidays.update(calculated)
    
    # Carrier-specific additions/exclusions
    carrier_token_lower = carrier_token.lower()
    
    if carrier_token_lower == "usps":
        # USPS includes all the above (already added)
        pass
    elif carrier_token_lower == "ups":
        # UPS: Remove Presidents Day, Juneteenth, Columbus Day, Veterans Day
        holidays.discard(get_presidents_day(year))
        holidays.discard(dt.date(year, 6, 19))
        holidays.discard(get_columbus_day(year))
        holidays.discard(dt.date(year, 11, 11))
    elif carrier_token_lower == "fedex":
        # FedEx: Only MLK Day and Presidents Day
        holidays.clear()
        holidays.add(get_mlk_day(year))
        holidays.add(get_presidents_day(year))
    elif carrier_token_lower == "dhl_express":
        # DHL: Remove Presidents Day, Juneteenth, Columbus Day, Veterans Day
        # Add day after Thanksgiving
        holidays.discard(get_presidents_day(year))
        holidays.discard(dt.date(year, 6, 19))
        holidays.discard(get_columbus_day(year))
        holidays.discard(dt.date(year, 11, 11))
        thanksgiving = get_thanksgiving(year)
        holidays.add(thanksgiving + dt.timedelta(days=1))  # Day after Thanksgiving
    
    return holidays

# ---------- utils ----------
def carrier_to_token(provider: str) -> str:
    if not provider: return ""
    p = provider.strip().lower().replace(" ", "_").replace("-", "_")
    xmap = {
        "u_s__postal_service": "usps",
        "united_states_postal_service": "usps",
        "united_parcel_service": "ups",
        "ups": "ups",
        "usps": "usps",
        "dhl": "dhl_express",
        "dhl_express": "dhl_express",
        "fedex": "fedex",
        "canada_post": "canada_post",
        "ups_mail_innovations": "ups_mail_innovations",
    }
    return xmap.get(p, p)

def http(api_token: str, method: str, url: str, data: dict | None = None, qs: dict | None = None, timeout=20):
    if qs:
        sep = "&" if ("?" in url) else "?"
        url = url + sep + urllib.parse.urlencode(qs, doseq=True)
    headers = {"Authorization": f"ShippoToken {api_token}"}
    body = None
    if data is not None:
        headers["Content-Type"] = "application/json"
        body = json.dumps(data).encode("utf-8")
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))

def html_escape(s): return (s or "").replace("&","&amp;").replace("<","&lt;").replace(">","&gt;")

def to_local(ts_iso):
    import zoneinfo
    if not ts_iso: return "—", "—"
    z = zoneinfo.ZoneInfo(TIMEZONE)
    t_utc = dt.datetime.fromisoformat(ts_iso.replace("Z","+00:00"))
    t_local = t_utc.astimezone(z)
    return t_local.strftime("%Y-%m-%d %H:%M"), t_utc.strftime("%Y-%m-%d %H:%M UTC")

# --- placeholder/garbage-name cleanup ---
_PLACEHOLDER_RE = re.compile(r"^\s*[{%]+\s*([a-zA-Z][a-zA-Z _-]{0,40})\s*[}%]+\s*$")

def _clean_name_token(s: str) -> str:
    s = (s or "").strip()
    if not s: return ""
    if _PLACEHOLDER_RE.match(s): return ""
    if s.lower() in {"name", "customer name", "first name last name"}: return ""
    return s

def _join_name(first: str, last: str) -> str:
    first, last = (first or "").strip(), (last or "").strip()
    return (f"{first} {last}").strip()

def _safe_name_from_address(addr: dict) -> tuple[str, str]:
    """Returns (full_name, company) from any address dict with cleanup & fallbacks."""
    first = _clean_name_token(addr.get("first_name") or "")
    last  = _clean_name_token(addr.get("last_name") or "")
    full  = _clean_name_token(addr.get("name") or "") or _join_name(first, last)
    comp  = _clean_name_token(addr.get("company") or "")
    if not full and comp: full = comp
    if not full: full = "(no name)"
    return full, comp

# ---------- caches ----------
_rate_cache: dict[str, dict] = {}
_order_cache: dict[str, dict] = {}
_shipment_cache: dict[str, dict] = {}
_address_cache: dict[str, dict] = {}

# ---------- Shippo helpers ----------
def get_rate_info(api_token: str, rate_id: str):
    if not rate_id:
        return {"provider": "", "shipment": "", "servicelevel_name": "", "servicelevel_token": "", "is_return": False}
    if rate_id in _rate_cache: return _rate_cache[rate_id]
    url = f"https://api.goshippo.com/rates/{urllib.parse.quote(rate_id)}/"
    try:
        r = http(api_token, "GET", url)
        sl = r.get("servicelevel") or {}
        info = {
            "provider": r.get("provider") or "",
            "shipment": r.get("shipment") or "",
            "servicelevel_name": (sl.get("name") or "").strip(),
            "servicelevel_token": (sl.get("token") or "").strip(),
            "is_return": bool(r.get("is_return", False)),
        }
        _rate_cache[rate_id] = info
        return info
    except Exception:
        info = {"provider": "", "shipment": "", "servicelevel_name": "", "servicelevel_token": "", "is_return": False}
        _rate_cache[rate_id] = info
        return info

def _resolve_address(api_token: str, maybe_addr):
    """Accepts either an address dict or address object_id and returns a dict with fields (name, company, street1, ...)."""
    if isinstance(maybe_addr, dict):
        return maybe_addr or {}
    if isinstance(maybe_addr, str):
        if maybe_addr in _address_cache:
            return _address_cache[maybe_addr]
        url = f"https://api.goshippo.com/addresses/{urllib.parse.quote(maybe_addr)}/"
        try:
            a = http(api_token, "GET", url)
        except Exception:
            a = {}
        _address_cache[maybe_addr] = a
        return a
    return {}

def get_shipment_info(api_token: str, shipment_id: str):
    """Fetches a Shipment and returns a dict with resolved address_to, address_from, address_return, extra."""
    if not shipment_id:
        return {}
    if shipment_id in _shipment_cache:
        return _shipment_cache[shipment_id]
    url = f"https://api.goshippo.com/shipments/{urllib.parse.quote(shipment_id)}/"
    try:
        s = http(api_token, "GET", url)
        # resolve address ids if necessary
        s["address_to"] = _resolve_address(api_token, s.get("address_to"))
        s["address_from"] = _resolve_address(api_token, s.get("address_from"))
        if s.get("address_return"):
            s["address_return"] = _resolve_address(api_token, s.get("address_return"))
        _shipment_cache[shipment_id] = s
        return s
    except Exception:
        _shipment_cache[shipment_id] = {}
        return {}

def get_order_info(api_token: str, order_id: str):
    """Return {'order_number','items','to_address'}; to_address may help fill name/company."""
    out = {"order_number":"", "items":"", "to_address":{}}
    if not order_id: return out
    if order_id in _order_cache and "full_" in _order_cache[order_id]:
        return _order_cache[order_id]["full_"]
    url = f"https://api.goshippo.com/orders/{urllib.parse.quote(order_id)}"
    try:
        o = http(api_token, "GET", url)
        items = o.get("line_items") or []
        parts = []
        for it in items:
            title = (it.get("title") or "").strip() or (it.get("sku") or "").strip()
            qty = it.get("quantity") or 1
            if title: parts.append(f"{title} x{qty}")
        out["order_number"] = o.get("order_number") or ""
        out["items"] = "; ".join(parts)
        out["to_address"] = _resolve_address(api_token, o.get("to_address") or {})
    except Exception:
        pass
    entry = _order_cache.get(order_id, {})
    entry["full_"] = out
    _order_cache[order_id] = entry
    return out

def track_get_with_create(api_token: str, carrier_token: str, tn: str):
    base = "https://api.goshippo.com/tracks"
    get_url = f"{base}/{urllib.parse.quote(carrier_token)}/{urllib.parse.quote(tn)}/"
    try:
        return http(api_token, "GET", get_url)
    except Exception as e:
        code = getattr(e, "code", None)
        if code == 404:
            try:
                http(api_token, "POST", base + "/", data={"carrier": carrier_token, "tracking_number": tn})
                return http(api_token, "GET", get_url)
            except Exception:
                return {"_polling_unsupported": True}
        raise

def parse_last_event(track_json: dict):
    ts = track_json.get("tracking_status") or {}
    date = ts.get("status_date")
    status = ts.get("status") or "UNKNOWN"
    details = ts.get("status_details") or ""
    if date: return status, details, date
    hist = track_json.get("tracking_history") or []
    if hist:
        last = hist[-1]
        return last.get("status") or "UNKNOWN", last.get("status_details") or "", last.get("status_date")
    return status, details, None

# ---------- fetch list ----------
def list_transactions(api_token: str, lookback_days: int):
    base = "https://api.goshippo.com/transactions/"
    now = dt.datetime.now(dt.timezone.utc)
    cutoff = now - dt.timedelta(days=lookback_days)
    page, grabbed = 1, 0
    while True:
        data = http(api_token, "GET", base, qs={"page": page})
        results = data.get("results", [])
        if not results: break
        for tx in results:
            created = tx.get("object_created")
            created_dt = dt.datetime.fromisoformat(created.replace("Z", "+00:00")) if created else None
            if created_dt and created_dt < cutoff: return

            status_upper = (tx.get("status") or "").upper()
            if status_upper in EXCLUDE_TX_STATUSES: continue
            if status_upper != "SUCCESS": continue

            tn = tx.get("tracking_number")
            if not tn: continue
            tx_status = (tx.get("tracking_status") or "").upper()
            if tx_status in SKIP_TRACKING_STATUSES: continue

            # prefer explicit shipment on transaction; fallback to rate->shipment
            shipment_id = tx.get("shipment") or ""
            provider = ""; sl_name = ""; sl_token = ""; is_return_rate = False

            rate_field = tx.get("rate")
            def _from_rate_dict(rdict):
                nonlocal provider, shipment_id, sl_name, sl_token, is_return_rate
                provider = rdict.get("provider") or provider
                shipment_id = rdict.get("shipment") or shipment_id
                sl = rdict.get("servicelevel") or {}
                sl_name = (sl.get("name") or sl_name) or ""
                sl_token = (sl.get("token") or sl_token) or ""
                if "is_return" in rdict:
                    is_return_rate = bool(rdict.get("is_return"))

            if isinstance(rate_field, dict):
                _from_rate_dict(rate_field)
            elif isinstance(rate_field, str):
                info = get_rate_info(api_token, rate_field)
                provider = info.get("provider") or provider
                shipment_id = info.get("shipment") or shipment_id
                sl_name = info.get("servicelevel_name") or sl_name
                sl_token = info.get("servicelevel_token") or sl_token
                is_return_rate = info.get("is_return", False) or is_return_rate
            elif isinstance(rate_field, list) and rate_field:
                rf = rate_field[0]
                if isinstance(rf, str):
                    info = get_rate_info(api_token, rf)
                    provider = info.get("provider") or provider
                    shipment_id = info.get("shipment") or shipment_id
                    sl_name = info.get("servicelevel_name") or sl_name
                    sl_token = info.get("servicelevel_token") or sl_token
                    is_return_rate = info.get("is_return", False) or is_return_rate
                elif isinstance(rf, dict):
                    _from_rate_dict(rf)

            token = carrier_to_token(provider or (tx.get("label_file_type") or ""))
            yield {
                "transaction_id": tx.get("object_id"),
                "created_at": created,
                "tracking_number": tn,
                "provider": provider,
                "carrier_token": token,
                "shipment_id": shipment_id,
                "metadata": tx.get("metadata") or "",
                "order_id": tx.get("order") or "",
                "servicelevel_name": sl_name,
                "servicelevel_token": sl_token,
                "is_return_rate": is_return_rate,
                "is_return_tx": bool(tx.get("is_return", False)),  # may not exist; harmless
            }
            grabbed += 1
            if grabbed >= MAX_TXNS: return
        if not data.get("next"): break
        page += 1

# ---------- issue detection ----------
_DEFECT_STATUS = {"EXCEPTION","UNDELIVERABLE","FAILURE","RETURNED","RETURNED_TO_SENDER","CANCELLED"}
_DEFECT_KEYWORDS = [
    "exception","attempt","notice left","door tag","insufficient address","address","bad address","unknown address",
    "no access","business closed","vacant","mail receptacle","delay","delayed","weather","customs","clearance",
    "hold","held","pickup","awaiting pickup","damage","damaged","return","return to sender","forward","forwarded",
    "undeliverable","refused",
]
_ACTION_REQUIRED_SUBSTATUSES = {
    "address_issue","contact_carrier","delivery_attempted","location_inaccessible","notice_left","package_damaged",
    "package_held","pickup_available","reschedule_delivery","package_lost","package_undeliverable","package_unclaimed",
}
_PROBLEM_STATUSES = {"RETURNED","FAILURE","UNKNOWN"}

def _norm_substatus_code(substatus) -> tuple[str, bool]:
    if isinstance(substatus, dict):
        code = (substatus.get("code") or substatus.get("status") or substatus.get("text") or "").strip()
        ar = bool(substatus.get("action_required"))
        return code.lower(), ar
    s = (str(substatus) if substatus is not None else "").strip()
    return s.lower(), False

def is_problem_or_action_required(status: str | None, details: str | None, substatus) -> bool:
    s = (status or "").upper()
    ss_code, ss_ar = _norm_substatus_code(substatus)
    if s in _PROBLEM_STATUSES: return True
    if ss_ar: return True
    if ss_code in _ACTION_REQUIRED_SUBSTATUSES: return True
    d = (details or "").lower()
    if any(kw in d for kw in _DEFECT_KEYWORDS): return True
    return False

def is_stuck_pre_transit(status: str | None, status_date_iso: str | None, now_utc: dt.datetime) -> bool:
    if (status or "").upper() != "PRE_TRANSIT": return False
    if not status_date_iso: return False
    t = dt.datetime.fromisoformat(status_date_iso.replace("Z","+00:00"))
    return (now_utc - t) >= dt.timedelta(hours=STALE_HOURS)

def has_no_movement(track_json: dict) -> bool:
    status = ((track_json.get("tracking_status") or {}).get("status") or "").upper()
    if status != "PRE_TRANSIT": return False
    history = track_json.get("tracking_history") or []
    for h in history:
        hs = (h.get("status") or "").upper()
        if hs in {"TRANSIT","IN_TRANSIT"}: return False
    return True

# ---------- carrier business day helpers ----------
def is_carrier_business_day(carrier_token: str, date: dt.date) -> bool:
    """Check if date is a business day for the carrier (not Sunday, not holiday)."""
    if date.weekday() == 6:  # Sunday
        return False
    holidays = get_carrier_holidays(carrier_token, date.year)
    return date not in holidays

def get_carrier_close_hour(date: dt.date) -> int | None:
    """Get close hour for carrier on given date. Returns None if closed (Sunday/holiday)."""
    if date.weekday() == 6:  # Sunday
        return None
    if date.weekday() == 5:  # Saturday
        return CARRIER_CLOSE_TIMES["saturday"]
    return CARRIER_CLOSE_TIMES["weekday"]

def was_created_during_carrier_hours(created_datetime: dt.datetime, carrier_token: str) -> bool:
    """Check if tracking was created during carrier open hours."""
    import zoneinfo
    z = zoneinfo.ZoneInfo(TIMEZONE)
    # Convert to local timezone
    if created_datetime.tzinfo is None:
        created_datetime = created_datetime.replace(tzinfo=dt.timezone.utc)
    created_local = created_datetime.astimezone(z)
    created_date = created_local.date()
    
    # Check if business day
    if not is_carrier_business_day(carrier_token, created_date):
        return False
    
    close_hour = get_carrier_close_hour(created_date)
    if close_hour is None:
        return False
    
    created_hour = created_local.hour
    # Carrier opens at 8am, closes at close_hour
    return 8 <= created_hour < close_hour

def get_next_business_day(date: dt.date, carrier_token: str) -> dt.date:
    """Get next business day for carrier."""
    next_date = date + dt.timedelta(days=1)
    while not is_carrier_business_day(carrier_token, next_date):
        next_date = next_date + dt.timedelta(days=1)
    return next_date

def get_check_date(created_datetime: dt.datetime, carrier_token: str) -> dt.date:
    """Determine which date to check for stale tracking.
    Returns same day if created during carrier hours, else next business day.
    """
    import zoneinfo
    z = zoneinfo.ZoneInfo(TIMEZONE)
    if created_datetime.tzinfo is None:
        created_datetime = created_datetime.replace(tzinfo=dt.timezone.utc)
    created_local = created_datetime.astimezone(z)
    created_date = created_local.date()
    
    if was_created_during_carrier_hours(created_datetime, carrier_token):
        return created_date
    else:
        return get_next_business_day(created_date, carrier_token)

def is_stale_by_creation_date(track_json: dict, created_at_iso: str, carrier_token: str, now_utc: dt.datetime) -> bool:
    """Check if tracking is stale based on creation date and carrier business rules.
    Returns True if:
    - Tracking was created on a previous day (or created after carrier hours)
    - Current time is past 11:59 PM on the check date
    - Still PRE_TRANSIT with no movement
    """
    import zoneinfo
    z = zoneinfo.ZoneInfo(TIMEZONE)
    
    # Parse creation time
    if not created_at_iso:
        return False
    try:
        created_utc = dt.datetime.fromisoformat(created_at_iso.replace("Z", "+00:00"))
    except Exception:
        return False
    
    # Get check date (same day if created during hours, else next business day)
    check_date = get_check_date(created_utc, carrier_token)
    
    # Check if we're past 11:59 PM on check date
    check_datetime = dt.datetime.combine(check_date, dt.time(23, 59)).replace(tzinfo=z)
    check_utc = check_datetime.astimezone(dt.timezone.utc)
    
    if now_utc < check_utc:
        return False  # Not yet time to check
    
    # Verify still PRE_TRANSIT with no movement
    status = ((track_json.get("tracking_status") or {}).get("status") or "").upper()
    if status != "PRE_TRANSIT":
        return False
    
    # Check for movement
    history = track_json.get("tracking_history") or []
    for h in history:
        hs = (h.get("status") or "").upper()
        if hs in {"TRANSIT", "IN_TRANSIT"}:
            return False  # Has movement
    
    return True

# ---------- filter by name/company ----------
def _norm_space_case(s: str) -> str:
    return " ".join((s or "").lower().split())

def _matches_name_company(address: dict) -> bool:
    if not FILTER_SHIPTO_NAME_PATTERNS: return False
    # Clean first
    name_raw = _clean_name_token(address.get("name") or "")
    comp_raw = _clean_name_token(address.get("company") or "")
    # Derive from first/last if needed
    if not name_raw and (address.get("first_name") or address.get("last_name")):
        name_raw = _clean_name_token(_join_name(address.get("first_name",""), address.get("last_name","")))
    name = _norm_space_case(name_raw)
    comp = _norm_space_case(comp_raw)
    for raw in FILTER_SHIPTO_NAME_PATTERNS:
        pat = _norm_space_case(raw)
        if not pat: continue
        if FILTER_MATCH_MODE == "equals":
            if name == pat or comp == pat:
                return True
        else:
            if pat in name or pat in comp:
                return True
    return False

# ---------- email rendering (grouped + single carrier badge) ----------
_CARRIER_COLOR = {"usps": "#1b3c88", "ups": "#5f3b1b", "fedex": "#4b2d7f", "dhl_express": "#8a6a00", "canada_post": "#8a1a1a"}
_STATUS_CLASS = {"PRE_TRANSIT":"warn","TRANSIT":"info","IN_TRANSIT":"info","OUT_FOR_DELIVERY":"info","DELIVERED":"ok","EXCEPTION":"bad","FAILURE":"bad","UNDELIVERABLE":"bad"}
def _status_class(s: str) -> str:
    su = (s or "").upper().replace(" ", "_")
    if su.startswith("RETURN"): return "muted"
    return _STATUS_CLASS.get(su, "muted")

def _carrier_badge(token: str, provider: str) -> str:
    color = _CARRIER_COLOR.get((token or "").lower(), "#2a344a")
    label = (provider or token or "Carrier").upper()
    return f'<span style="display:inline-block;background:{color};color:#fff;padding:6px 12px;border-radius:999px;font-size:12px;letter-spacing:.04em">{html_escape(label)}</span>'

def render_email_grouped(groups, checked_local, business_website: str | None):
    styles = """
      :root{--bg:#0b0d12;--card:#131721;--stroke:#232a3a;--fg:#e7e9ee;--muted:#9aa3b7;--link:#7db4ff;--ok:#20c997;--info:#4dabf7;--warn:#f0ad4e;--bad:#f03e3e}
      body{margin:0;background:var(--bg);font-family:Inter,system-ui,-apple-system,Segoe UI,Roboto,Arial;color:var(--fg)}
      .wrap{max-width:760px;margin:auto;padding:16px}
      .card{background:var(--card);border:1px solid var(--stroke);border-radius:14px;padding:14px;margin-bottom:12px}
      h1{font-size:18px;margin:0 0 8px}
      h2{font-size:15px;margin:12px 0 8px;color:var(--muted);display:flex;align-items:center;gap:10px;flex-wrap:wrap}
      .sub{color:var(--muted);margin:0 0 16px;line-height:1.5}
      a{color:var(--link);text-decoration:none;word-break:break-word}
      .kv{display:flex;gap:10px;margin:6px 0}
      .k{min-width:112px;color:var(--muted);font-size:12px;text-transform:uppercase;letter-spacing:.04em}
      .v{flex:1;word-break:break-word}
      .pill{display:inline-block;padding:3px 8px;border-radius:999px;font-size:12px;border:1px solid transparent}
      .ok{background:#12352c;color:#7ce2c1;border-color:#1e6a53}
      .info{background:#102a44;color:#9bd0ff;border-color:#1f5b8f}
      .warn{background:#3a2a0f;color:#ffd08a;border-color:#8a6d3b}
      .bad{background:#3a1212;color:#ff9aa0;border-color:#8a1f1f}
      .muted{background:#1a2130;color:#b6c0d4;border-color:#2a344a}
      @media (max-width:520px){.k{min-width:96px}}
    """
    website_html = ""
    if business_website:
        disp = business_website.replace("https://","").replace("http://","")
        href = business_website if business_website.startswith(("http://","https://")) else f"https://{business_website}"
        website_html = f'<p><a href="{html_escape(href)}">{html_escape(disp)}</a></p>'

    head = f"""
      <div class="wrap">
        <div class="card">
          <h1>Tracking Stagnation &amp; Issue Alerts</h1>
          <p class="sub">Checked at {html_escape(checked_local)} ({html_escape(TIMEZONE)}). Grouped by carrier, newest first.</p>
          {website_html}
        </div>
      </div>
    """

    def card(row):
        link_tpl = TRACK_LINK.get(row.get("carrier_token",""))
        tn = row.get("tracking_number","")
        trk = f'<a href="{link_tpl.format(tn=urllib.parse.quote(tn))}">{html_escape(tn)}</a>' if link_tpl else html_escape(tn)
        addr = ", ".join([x for x in [row.get("address1"), row.get("address2"), row.get("city"), row.get("state"), row.get("zip"), row.get("country")] if x])
        sclass = _status_class(row.get("last_status",""))
        full_name = (row.get("customer_name") or "").strip()
        company = (row.get("customer_company") or "").strip()
        if not full_name and company:
            name_line = html_escape(company)
        elif full_name and company and company.lower() != full_name.lower():
            name_line = f"{html_escape(full_name)} — {html_escape(company)}"
        else:
            name_line = html_escape(full_name) if full_name else "(no name)"
        return f"""
        <div class="card">
          <div class="kv"><div class="k">Flag</div><div class="v"><span class="pill {sclass}">{html_escape(row.get("flag",""))}</span></div></div>
          <div class="kv"><div class="k">Tracking</div><div class="v">{trk}</div></div>
          <div class="kv"><div class="k">Order #</div><div class="v">{html_escape(row.get("order_number",""))}</div></div>
          <div class="kv"><div class="k">Items</div><div class="v">{html_escape(row.get("items",""))}</div></div>
          <div class="kv"><div class="k">Customer</div><div class="v">{name_line}</div></div>
          <div class="kv"><div class="k">Address</div><div class="v">{html_escape(addr)}</div></div>
          <div class="kv"><div class="k">Label Date</div><div class="v">{html_escape(row.get("order_date",""))}</div></div>
          <div class="kv"><div class="k">Last Event</div><div class="v">{html_escape(row.get("last_status",""))} — <small>{html_escape(row.get("last_details",""))}</small></div></div>
          <div class="kv"><div class="k">Event Time</div><div class="v">{html_escape(row.get("last_local",""))} <small>({html_escape(row.get("last_utc",""))})</small></div></div>
        </div>
        """

    out = [head, '<div class="wrap">']
    for carrier, rows in groups.items():
        token = rows[0].get("carrier_token","")
        provider = rows[0].get("provider","Carrier")
        out.append(f'<h2>{_carrier_badge(token, provider)}</h2>')
        out.extend(card(r) for r in rows)
    if not groups:
        out.append('<div class="card"><span class="pill muted">No Alerts</span> Nothing requiring attention.</div>')
    out.append('</div>')
    html = f"<html><head><meta name='viewport' content='width=device-width, initial-scale=1' /><style>{styles}</style></head><body>{''.join(out)}</body></html>"
    return html

def send_email_html(from_addr, to_addrs, subject, html):
    # Format sender with display name
    source = f"Shipping Alerts <{from_addr}>"
    ses.send_email(
        Source=source,
        Destination={"ToAddresses": to_addrs},
        Message={"Subject": {"Data": subject}, "Body": {"Html": {"Data": html}}},
    )

def _best_effort_failure_mail(from_addr, to_addrs, subject, body_html):
    try:
        send_email_html(from_addr, to_addrs, subject, body_html)
    except Exception:
        return

# ================= Lambda entry =================
def lambda_handler(event, context):
    # Check for URL parameter authentication (for Function URL invocations)
    URL_SECRET = os.environ.get("URL_SECRET", "").strip()
    if URL_SECRET:
        # Handle Function URL invocation (has queryStringParameters)
        if isinstance(event, dict) and event.get("requestContext", {}).get("http"):
            query_params = event.get("queryStringParameters") or {}
            secret_param = query_params.get("secret", "")
            if secret_param != URL_SECRET:
                return {
                    "statusCode": 403,
                    "headers": {"Content-Type": "application/json"},
                    "body": json.dumps({"error": "Unauthorized - Invalid secret parameter"})
                }
        # Handle direct Lambda invocation (check event directly)
        elif isinstance(event, dict) and "secret" in event:
            if event.get("secret") != URL_SECRET:
                return {
                    "statusCode": 403,
                    "headers": {"Content-Type": "application/json"},
                    "body": json.dumps({"error": "Unauthorized - Invalid secret parameter"})
                }
    
    FROM = os.environ["SES_FROM"]
    TO = [x.strip() for x in os.environ["SES_TO"].split(",") if x.strip()]
    SHIPPO = os.environ["SHIPPO_API_TOKEN"].strip()

    import zoneinfo
    Z = zoneinfo.ZoneInfo(TIMEZONE)

    try:
        # -------- Gather candidates --------
        candidates = []
        for tx in list_transactions(SHIPPO, DEFAULT_LOOKBACK_DAYS):
            if not (tx.get("carrier_token") or ""): continue
            created_at_iso = tx.get("created_at") or ""
            candidates.append({**tx, "order_date": (created_at_iso or "")[:16].replace("T"," ")})

        alerts, seen = [], set()
        for r in candidates:
            key = (r["carrier_token"], r["tracking_number"])
            if key in seen: continue
            seen.add(key)

            # --- Shipment & return signals ---
            shipment = get_shipment_info(SHIPPO, r.get("shipment_id"))
            is_return = bool((shipment.get("extra") or {}).get("is_return", False)) \
                        or bool(r.get("is_return_rate")) \
                        or bool(r.get("is_return_tx"))

            # --- Tracking for status/time ---
            tjson = track_get_with_create(SHIPPO, r["carrier_token"], r["tracking_number"])
            if tjson.get("_polling_unsupported"):
                continue

            status, details, status_date = parse_last_event(tjson)
            status_u = (status or "").upper()
            details_l = (details or "").lower()

            # --- Drop ALL labels whose last event is a final return (regardless of is_return flag) ---
            final_return_event = (
                status_u in {"RETURNED", "RETURNED_TO_SENDER", "DELIVERED"}  # carriers vary on naming
                or status_u.startswith("RETURN")
                or "returned to the sender" in details_l
                or "returned your package to the sender" in details_l
                or "to original sender" in details_l
            )
            if final_return_event:
                continue

            # --- For shipments explicitly marked as returns: keep only if still in transit (and allowed by env) ---
            if is_return:
                if not KEEP_IN_TRANSIT_RETURNS:
                    continue
                if status_u not in {"TRANSIT", "IN_TRANSIT", "OUT_FOR_DELIVERY"}:
                    continue

            # --- Ship-To pattern filter (applies to non-returns' customer dest) ---
            addr_to = shipment.get("address_to") or {}
            if FILTER_SHIPTO_NAME_PATTERNS and not is_return:
                if _matches_name_company(addr_to):
                    # If you ever re-enable keeping some returns, you can mirror logic for addr_return/addr_from here.
                    continue

            # Items & order info (also provides order.to_address for name fallback)
            order_info = get_order_info(SHIPPO, r.get("order_id"))
            items = {"order_number": order_info.get("order_number",""),
                     "items": order_info.get("items","")}

            # Build customer line from Shipment.address_to (authoritative for recipient)
            full_name, company = _safe_name_from_address(addr_to)
            if full_name == "(no name)":
                # Fallback to Order.to_address if Shipment lacked a name
                oa = order_info.get("to_address") or {}
                full_name, company = _safe_name_from_address(oa)

            # Stagnation flags
            no_move = has_no_movement(tjson)
            stuck_pre = is_stuck_pre_transit(status, status_date, dt.datetime.now(dt.timezone.utc))
            stale_by_creation = is_stale_by_creation_date(tjson, r.get("created_at"), r.get("carrier_token", ""), dt.datetime.now(dt.timezone.utc))

            flag_parts = []
            if (status or "").upper() not in SKIP_TRACKING_STATUSES:
                if is_problem_or_action_required(status, details, (tjson.get("tracking_status") or {}).get("substatus")):
                    flag_parts.append("Delivery issue / Action required")
                if no_move and (stuck_pre or stale_by_creation):
                    if stale_by_creation:
                        flag_parts.append("No movement (PRE_TRANSIT) - created previous day")
                    else:
                        flag_parts.append(f"No movement ≥{STALE_HOURS}h (PRE_TRANSIT)")

            if flag_parts:
                local, utc_fmt = to_local(status_date)
                alerts.append({
                    **r, **items,
                    "customer_name": full_name,
                    "customer_company": company,
                    # Address display (customer Ship-To; fallback to order address)
                    "address1": (addr_to.get("street1") or "") or (order_info.get("to_address") or {}).get("street1",""),
                    "address2": (addr_to.get("street2") or "") or (order_info.get("to_address") or {}).get("street2",""),
                    "city":    (addr_to.get("city") or "")    or (order_info.get("to_address") or {}).get("city",""),
                    "state":   (addr_to.get("state") or "")   or (order_info.get("to_address") or {}).get("state",""),
                    "zip":     (addr_to.get("zip") or "")     or (order_info.get("to_address") or {}).get("zip",""),
                    "country": (addr_to.get("country") or "") or (order_info.get("to_address") or {}).get("country",""),
                    "last_status": status,
                    "last_details": details,
                    "last_local": local,
                    "last_utc": utc_fmt,
                    "flag": ", ".join(flag_parts)
                })

        # ---- Sort newest->oldest, group by carrier ----
        def _dt(s):
            try: return dt.datetime.fromisoformat((s or "").replace("Z","+00:00"))
            except Exception: return dt.datetime.min.replace(tzinfo=dt.timezone.utc)
        alerts.sort(key=lambda x: _dt(x.get("created_at")), reverse=True)

        groups = {}
        for row in alerts:
            name = (row.get("provider") or row.get("carrier_token") or "Carrier").strip() or "Carrier"
            groups.setdefault(name, []).append(row)

        checked_local = dt.datetime.now(dt.timezone.utc).astimezone(Z).strftime("%Y-%m-%d %H:%M")
        html = render_email_grouped(groups, checked_local, BUSINESS_WEBSITE)

        if SUPPRESS_EMAIL_IF_EMPTY and not alerts:
            result = {"ok": True, "alerts": 0, "scanned": len(candidates), "skipped": "no_results"}
        else:
            subject = (f"{len(alerts)} Shipments Need Attention - {BUSINESS_NAME}"
                       if alerts else f"No Tracking Alerts Today - {BUSINESS_NAME}")
            send_email_html(FROM, TO, subject, html)
            result = {"ok": True, "alerts": len(alerts), "scanned": len(candidates),
                    "groups": {k: len(v) for k,v in groups.items()}}
        
        # Return proper format for Function URLs or direct invocation
        if isinstance(event, dict) and event.get("requestContext", {}).get("http"):
            # Function URL invocation - return HTTP response
            return {
                "statusCode": 200,
                "headers": {"Content-Type": "application/json"},
                "body": json.dumps(result)
            }
        else:
            # Direct Lambda invocation - return dict
            return result

    except Exception as e:
        _best_effort_failure_mail(os.environ.get("SES_FROM","noreply@example.com"), [os.environ.get("SES_TO","me@example.com")],
                                  f"Tracking Alert Job FAILED - {BUSINESS_NAME}", f"<pre>{html_escape(repr(e))}</pre>")
        error_result = {"ok": False, "error": str(e)}
        # Return proper format for Function URLs or direct invocation
        if isinstance(event, dict) and event.get("requestContext", {}).get("http"):
            return {
                "statusCode": 500,
                "headers": {"Content-Type": "application/json"},
                "body": json.dumps(error_result)
            }
        else:
            raise
