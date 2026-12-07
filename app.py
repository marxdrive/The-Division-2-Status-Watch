from __future__ import annotations

import base64
import ipaddress
import json
import logging
import os
import re
import smtplib
import threading
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from html.parser import HTMLParser
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from urllib.request import Request, urlopen
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO").upper(),
                    format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("division2-watch")

PAGE_URL = "https://www.ubisoft.com/en-us/game/the-division/the-division-2/status"
WIDGET_URL = "https://ubistatic-a.akamaihd.net/0115/tctd2/status.html"
MAINTENANCE_URL = "https://www.ubisoft.com/en-us/help/article/000117826"
DEFAULT_STATUS_API_URL = (
    "https://public-ubiservices.ubi.com/v1/applications/gameStatuses?applicationIds="
    "6c6b8cd7-d901-4cd5-8279-07ba92088f06,6f220906-8a24-4b6a-a356-db5498501572,"
    "7d9bbf16-d76d-43e1-9e82-1e64b4dd5543,42e81559-1fbc-42cd-bd12-e42460f9aaeb"
)
STATUS_API_URL = os.environ.get("UBISOFT_STATUS_API_URL", DEFAULT_STATUS_API_URL).strip()
UBISOFT_API_HEADERS = {"Ubi-AppId": "f612511e-58a2-4e9a-831f-61838b1950bb"}
ACTIVE_POLL_SECONDS = 180
DATA_DIR = Path(os.environ.get("DATA_DIR", "/data"))
SETTINGS_PATH = DATA_DIR / "settings.json"
STATE_PATH = DATA_DIR / "state.json"
BACKGROUND_PATH = Path(__file__).with_name("background.png")
FAVICON_BYTES = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAADAAAAAwCAYAAABXAvmHAAAACXBIWXMAAAsTAAALEwEAmpwYAAAFfElEQVR4nO1ZW2xWRRD+8FaNlygGbyHiBdHIi7cXQaNivPCgEE29xcuDQuTMnJZSiwpoiS8S8RIbnvRBTYgmRixJJRheagIVgzxIAqSxUhK1ll7+3dMimgDNMbP/nt/t+c9/O/3b/sZOcpL9d2dnv9mdndmZH5ihGiHNWIH/CGnCS3mdinFEEx5HjZPy8Ygi/Jw3oBnfa8JfGR+LUKOU8bFIMGrCnrxBRXhHM0LFGB5pxI2oMQp8XK8YA4JRE97OY8gwlprBrBI9oz7moEZo1MccwRThCwgP5TGFK3G2ZvzuKLGvvxnnY5rp1yacpwldES7N6AtbcU4is2JscBjl6wjrcSamicJWnKEI21xMivFawQnBKlyiCMdiSrRhmkgz2mJY+nUjLi46SREejU2SS7MGU0ya0ZyHg/FYWZMV49txx0YYCxj1mCIKGPWyZgz8zlKgn5eLLG1N+DCuvWL8nWEsnmzwGcZiWSth/Q9kXC6wYE1S4FkbjbdqxomE48vGCMKCpIVDH3XKwzJrtxIU/xAgFkyf6WO0CY/wJskYISyQNZLWNpgIWxWhVxGeSb7xjH0FJrtKHDn+Mi6L+ejNiqBLzXVMUkvgHHVijcg0G1h6/R9CYFbi8QUe5mtGUIaQH6MYoQjr3X7FWKcZSwY8XHH0BZwrn7S1h/uFVxH2O4qsz/n67AmVVFwiclEbVB7u0oTRkjtJ+CZsxVmyGwHh1aABtxcV7G4U4Q6ZEwKz7Ml/XcbJndA+7isGfFnUzhDuVIyhMoRuwQRJM7aUceJDgimHj7E0XxChy+xkE2abXfIw331/FPlaJgC+pQzwPYLFYGrCbMEoWJMUWOOYx5+K0C1PCUU4VcIuxwIPT0RyBjxcoAk/KYbSjKZC4GWOyvf1cdmnLIZuwVQ0sMql1IyD5XqS2C6Ju7w7B47xZE5xwsb4WsKb5Ot1ed/Bgo9M1YCrNeNAKiUImSHGTTlZHp5zdiynhPAIb0rwBwRjUbuUSKcJq60JVapE7/EGXC5yhn3cHPVLW/pkTHhSyO0WTAWf0XlK+KiTwKIZa1OYk4kRgY8Hoz5pS5+Mpdj1tYKlUPRONqXYGzzF1xEQVuYUyLY7JiJTEbahEsoQntKMwxNYcDCpneI7LFiQhiRSShlDqgATPJE0G7DfvJAnkhEqQrtifKwYu6ZcAcYuszahPbUC4j3KjMaTpURP5MFSk30pNmvCb1MGnsxazbI2qkWSrQWEByQzsk/iPsU4WYVdPmlkic0T3pc1osywKiRJR4bxdCGhNsXbVEl0FV6ZExYITLKWrFmV4pp4IpMeEo4pD/Pi44rwkSn5EfZqwlua8EoR8M2WZ68tE36aJ8/DPFva6SuYeVVKmvCZ3bnXS/FKXdUBvNN+5nf0LC5GKpvRyVqfVAW8EerjHguiX1LEJJ6Mh4WacG/Gw8PWtk+LB7Ge7LRRQJ4XWZ6FSTJCH3W2ABBKZohqkmbstsDWJY4TNipGp2J8ZZXd4czdYed+KTxJT2whRXjTeqHvUG2SUzAJiNTnPdwSH9eEQ669u4Uwacfc5KG8+T5uNXkFYczNLaqrBGOztc/eIcJVsbFOF+TgalwZjUk75jo7x4FvxDWKcNSObcJkkbFRW+q2+cK10dhIA25wCwGuizQ5xr8udNC9zMPZvCEq6+8u+82floZ9XBTVcCzg5dFYsArXacYX0j/sY64zZ67hJXzuKq0Zy3OVOELXUAsunFTwMSW2O2bRUUldSBNuc/MDRWifMvDjgDBWuEUwW5nbIAUosXsxOfnsHViiGG+4lTmdnfsippPkNKRWU1GiThiRyzpCuBS1QvJylD/fFOM9sWdF+MXUcrI1JmnvUYR3JZhV9ZU5QzP0P6d/AMeB83edFvzHAAAAAElFTkSuQmCC")
WEB_USERNAME = os.environ.get("WEB_USERNAME", "admin")
WEB_PASSWORD = os.environ["WEB_PASSWORD"]
PORT = int(os.environ.get("PORT", "8080"))
STATES = {
    "operational": ("operational", "online", "available", "all systems normal"),
    "maintenance": ("maintenance", "maintaining"),
    "problems": ("problems", "problem", "degraded", "limited service", "partial outage"),
    "outage": ("outage", "outages", "offline", "down", "unavailable"),
}
ALLOWED_INTERVALS = (3, 5, 10, 15, 20, 25, 30, 60)
ALERT_STATES = ("operational", "maintenance", "problems", "outage")
META_GRAPH_VERSION = "v27.0"
STATUS_LABELS = {
    "operational": "Online (Operational)",
    "maintenance": "Maintenance",
    "problems": "Problems",
    "outage": "Outage",
    "verifying": "Verifying / Potentially Extended",
    "unknown": "Unknown / Unverified",
}


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def read_json(path: Path, default: dict) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return default.copy()


def write_json(path: Path, value: dict) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(value, indent=2), encoding="utf-8")
    temporary.replace(path)


def default_settings() -> dict:
    return {
        "interval_minutes": 5, "notify_statuses": ["operational"],
        "method": "none", "email_to": "",
        "smtp_host": "", "smtp_port": 587, "smtp_security": "starttls",
        "smtp_username": "", "smtp_password": "", "email_from": "",
        "whatsapp_to": "", "whatsapp_phone_number_id": "", "whatsapp_access_token": "",
        "whatsapp_template_name": "", "whatsapp_template_language": "en_US",
        "gotify_server": "", "gotify_app_token": "",
        "gotify_priority": 5,
    }


def get_settings() -> dict:
    result = default_settings()
    stored = read_json(SETTINGS_PATH, {})
    result.update(stored)
    result["whatsapp_to"] = result.get("whatsapp_to") or stored.get("phone_to", "")
    legacy_keys = (
        "phone_to", "twilio_account_sid", "twilio_auth_token", "twilio_from",
        "twilio_whatsapp_from", "whatsapp_content_sid",
    )
    had_legacy_settings = any(key in stored for key in legacy_keys)
    if result.get("method") == "sms" or (had_legacy_settings and result.get("method") == "whatsapp"):
        result["method"] = "none"
    for key in legacy_keys:
        result.pop(key, None)
    if had_legacy_settings:
        write_json(SETTINGS_PATH, result)
    result.pop("phone_to", None)
    result.pop("twilio_from", None)
    try:
        interval = int(result["interval_minutes"])
        result["interval_minutes"] = min(ALLOWED_INTERVALS, key=lambda value: abs(value - interval))
    except (TypeError, ValueError):
        result["interval_minutes"] = 5
    selected = result.get("notify_statuses", ["operational"])
    if not isinstance(selected, list):
        selected = ["operational"]
    result["notify_statuses"] = [status for status in ALERT_STATES if status in selected]
    return result


def get_initial_state() -> dict:
    result = {
        "status": "unknown", "last_known_status": "unknown",
        "last_checked": None, "last_change": None,
        "error": "Waiting for the first check.", "notification_error": None,
        "pending_notification": None, "source": WIDGET_URL,
        "provenance": "empty_payload", "reason": "Waiting for the first check.",
        "sources": {}, "transitions": [], "scheduled_maintenance": None,
    }
    stored = read_json(STATE_PATH, {})
    result.update(stored)
    if "pending_notification" not in stored and stored.get("pending_recovery"):
        result["pending_notification"] = "operational"
    result.pop("pending_recovery", None)
    if not isinstance(result.get("sources"), dict):
        result["sources"] = {}
    if not isinstance(result.get("transitions"), list):
        result["transitions"] = []
    return result


def state_from_text(value: str) -> list[str]:
    lower = value.lower()
    return [
        state for state, terms in STATES.items()
        if any(re.search(r"(?<![a-z])" + re.escape(term) + r"(?![a-z])", lower) for term in terms)
    ]


class PageSignals(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.text: list[str] = []
        self.attributes: list[str] = []
        self.explicit: list[str] = []
        self.ignored_tags = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "noscript"):
            self.ignored_tags += 1
            return
        values = {key.lower(): value or "" for key, value in attrs}
        self.attributes.append(" ".join(values.values()))
        for key in ("data-status", "data-state"):
            state = _status_value(values.get(key, ""))
            if state:
                self.explicit.append(state)

    def handle_endtag(self, tag):
        if tag in ("script", "style", "noscript") and self.ignored_tags:
            self.ignored_tags -= 1

    def handle_data(self, data):
        if not self.ignored_tags:
            self.text.append(data)


def detect_live_status(document: str) -> str | None:
    parser = PageSignals()
    parser.feed(document)
    explicit = list(dict.fromkeys(parser.explicit))
    if len(explicit) == 1:
        return explicit[0]
    # Visible words, class names, titles, and image labels may be a static
    # legend. Only explicit live state attributes count as confirmation.
    return None


def _status_value(value) -> str | None:
    if not isinstance(value, str):
        return None
    normalized = re.sub(r"[^a-z]+", " ", value.lower()).strip()
    exact = {
        "operational": "operational", "online": "operational", "available": "operational",
        "up": "operational", "normal": "operational", "all systems normal": "operational",
        "all systems operational": "operational", "maintenance": "maintenance",
        "maintaining": "maintenance", "problems": "problems", "problem": "problems",
        "degraded": "problems", "limited service": "problems", "partial outage": "problems",
        "outage": "outage", "outages": "outage", "offline": "outage", "down": "outage",
        "unavailable": "outage", "interrupted": "outage",
    }
    return exact.get(normalized)


def json_payload_shape(value, depth: int = 0):
    if isinstance(value, dict):
        if depth >= 3:
            return {"type": "object", "keys": sorted(str(key) for key in value)[:40]}
        return {str(key): json_payload_shape(item, depth + 1) for key, item in list(value.items())[:40]}
    if isinstance(value, list):
        return {"type": "array", "length": len(value), "item": json_payload_shape(value[0], depth + 1) if value else None}
    return "string" if isinstance(value, str) else "boolean" if isinstance(value, bool) else "number" if isinstance(value, (int, float)) else "null"


def parse_live_api_payload(payload) -> tuple[str | None, dict]:
    """Read status values only from structured status/state fields, never legend text."""
    status_keys = {"status", "state", "currentstatus", "servicestatus", "overallstatus", "healthstatus"}
    platform_keys = {"platform", "platformname", "platformtype", "system", "systemname", "client"}
    found: dict[str, str] = {}

    def contains_interrupted(value) -> bool:
        if isinstance(value, str):
            return re.sub(r"[^a-z]+", " ", value.lower()).strip() == "interrupted"
        if isinstance(value, list):
            return any(contains_interrupted(item) for item in value)
        if isinstance(value, dict):
            return any(contains_interrupted(item) for key, item in value.items()
                       if re.sub(r"[^a-z]", "", str(key).lower()) in status_keys)
        return False

    def statuses_in(value) -> list[str]:
        if isinstance(value, str):
            state = _status_value(value)
            return [state] if state else []
        if isinstance(value, list):
            return [state for item in value for state in statuses_in(item)]
        if isinstance(value, dict):
            result = []
            for key, item in value.items():
                if re.sub(r"[^a-z]", "", str(key).lower()) in status_keys | {"name", "label", "value"}:
                    result.extend(statuses_in(item))
            return result
        return []

    def visit(value, path="root", platform=""):
        if isinstance(value, list):
            for index, item in enumerate(value):
                visit(item, f"{path}[{index}]", platform)
        elif isinstance(value, dict):
            own_platform = platform
            for key, item in value.items():
                if re.sub(r"[^a-z]", "", str(key).lower()) in platform_keys and isinstance(item, str):
                    own_platform = item
                    break
            for key, item in value.items():
                normalized_key = re.sub(r"[^a-z]", "", str(key).lower())
                if normalized_key in status_keys:
                    states = statuses_in(item)
                    if value.get("isMaintenance") is True and contains_interrupted(item):
                        states = ["maintenance"]
                    if states:
                        for state in states:
                            found[own_platform or path] = state
                visit(item, f"{path}.{key}", own_platform)

    visit(payload)
    if not found:
        return None, {"platform_statuses": {}, "payload_shape": json_payload_shape(payload)}
    severity = {"operational": 0, "problems": 1, "maintenance": 2, "outage": 3}
    overall = max(found.values(), key=lambda state: severity[state])
    return overall, {"platform_statuses": found, "payload_shape": json_payload_shape(payload)}


def _timezone_from_token(token: str):
    fixed_offsets = {
        "UTC": 0, "GMT": 0, "CET": 1, "CEST": 2, "EST": -5, "EDT": -4,
        "PST": -8, "PDT": -7, "BST": 1,
    }
    upper = token.upper()
    if upper in fixed_offsets:
        return timezone(timedelta(hours=fixed_offsets[upper])), upper
    match = re.fullmatch(r"([+-])(\d{2}):?(\d{2})", upper)
    if match:
        hours, minutes_part = int(match.group(2)), int(match.group(3))
        if minutes_part > 59 or hours > 14 or (hours == 14 and minutes_part):
            return None, None
        minutes = hours * 60 + minutes_part
        offset = timedelta(minutes=minutes * (1 if match.group(1) == "+" else -1))
        return timezone(offset), upper
    return None, None


def parse_maintenance_notice(document: str) -> dict:
    """Parse the current Help notice; times without an explicit zone stay unverified."""
    parser = PageSignals()
    parser.feed(document)
    text = re.sub(r"\s+", " ", " ".join(parser.text))
    notice = {
        "found": bool(re.search(r"maintenance|expected downtime", text, re.IGNORECASE)),
        "completed": bool(re.search(
            r"\b(?:the\s+)?maintenance\s+(?:has\s+(?:now\s+)?(?:been\s+)?completed|"
            r"is\s+complete|has\s+concluded|is\s+over)\b|"
            r"\bservers?\s+(?:are|is)\s+back\s+(?:online|up)\b",
            text, re.IGNORECASE,
        )),
        "timezone_unverified": False, "timezone": None, "raw_time": None,
        "start_utc": None, "expected_end_utc": None,
        "expected_downtime_minutes": None, "extension_minutes": 0,
        "scheduled_date": None, "parse_result": "notice_not_found",
    }
    if not notice["found"]:
        return notice
    month = r"January|February|March|April|May|June|July|August|September|October|November|December"
    date_patterns = (
        rf"\b(?P<month>{month})\s+(?P<day>\d{{1,2}}),?\s+(?P<year>\d{{4}})\b",
        rf"\b(?P<day>\d{{1,2}})\s+(?P<month>{month})\s+(?P<year>\d{{4}})\b",
    )
    date_match = min((match for pattern in date_patterns if (match := re.search(pattern, text, re.IGNORECASE))), key=lambda match: match.start(), default=None)
    time_match = None
    if date_match:
        time_match = re.search(
            r"\b(?:from|at)\s+(?P<hour>\d{1,2}):(?P<minute>\d{2})\s*(?P<ampm>AM|PM)?\s*"
            r"(?P<zone>UTC|GMT|CET|CEST|EST|EDT|PST|PDT|BST|[+-]\d{2}:?\d{2})?\b",
            text[date_match.end():], re.IGNORECASE,
        )
    duration_match = re.search(
        r"(?:expected|estimated)\s+downtime\s*(?::|is|of)?\s*(?P<hours>\d+)\s*hours?(?:\(s\))?"
        r"(?:\s*(?:and\s*)?(?P<minutes>\d+)\s*minutes?)?",
        text, re.IGNORECASE,
    )
    explicit_end_match = re.search(
        r"\b(?:expected\s+(?:to\s+)?(?:end|finish|return)(?:\s+time)?|new\s+end\s+time|"
        r"(?:will\s+)?ends?\s+at|until)\s*(?:is|:)?\s*(?:at\s+)?"
        r"(?P<hour>\d{1,2}):(?P<minute>\d{2})\s*(?P<ampm>AM|PM)?\s*"
        r"(?P<zone>UTC|GMT|CET|CEST|EST|EDT|PST|PDT|BST|[+-]\d{2}:?\d{2})\b",
        text, re.IGNORECASE,
    )
    extension_minutes = 0
    for match in re.finditer(
        r"extended\s+by\s+(?:approximately\s+|approx\.?\s*|about\s+)?(?P<hours>\d+)\s*hours?(?:\(s\))?"
        r"(?:\s*(?:and\s*)?(?P<minutes>\d+)\s*minutes?)?",
        text, re.IGNORECASE,
    ):
        extension_minutes += int(match.group("hours")) * 60 + int(match.group("minutes") or 0)
    notice["extension_minutes"] = extension_minutes
    if not date_match or not time_match:
        notice["parse_result"] = "maintenance_notice_without_parseable_start"
        return notice
    zone_token = time_match.group("zone")
    notice["raw_time"] = text[date_match.end():date_match.end() + time_match.end()]
    notice["timezone"] = zone_token.upper() if zone_token else None
    notice["timezone_unverified"] = zone_token is None
    if not duration_match and not explicit_end_match:
        notice["parse_result"] = "maintenance_notice_without_duration"
        return notice
    try:
        date = datetime.strptime(
            f"{date_match.group('month')} {date_match.group('day')} {date_match.group('year')}",
            "%B %d %Y",
        ).date()
        notice["scheduled_date"] = date.isoformat()
        hour = int(time_match.group("hour"))
        minute = int(time_match.group("minute"))
        ampm = time_match.group("ampm")
        if ampm:
            hour %= 12
        if ampm and ampm.upper() == "PM":
            hour += 12
        if hour > 23 or minute > 59:
            raise ValueError("Invalid maintenance time")
        if duration_match:
            notice["expected_downtime_minutes"] = int(duration_match.group("hours")) * 60 + int(duration_match.group("minutes") or 0)
        if zone_token:
            tz, normalized_zone = _timezone_from_token(zone_token)
            if not tz:
                notice["timezone_unverified"] = True
                notice["timezone"] = None
            else:
                local_start = datetime(date.year, date.month, date.day, hour, minute, tzinfo=tz)
                start_utc = local_start.astimezone(timezone.utc)
                expected_ends = []
                duration = (notice["expected_downtime_minutes"] or 0) + notice["extension_minutes"]
                if 0 < duration <= 72 * 60:
                    expected_ends.append(start_utc + timedelta(minutes=duration))
                if explicit_end_match:
                    end_tz, _ = _timezone_from_token(explicit_end_match.group("zone"))
                    end_hour = int(explicit_end_match.group("hour"))
                    end_minute = int(explicit_end_match.group("minute"))
                    end_ampm = explicit_end_match.group("ampm")
                    if end_ampm:
                        end_hour %= 12
                        if end_ampm.upper() == "PM":
                            end_hour += 12
                    if end_hour > 23 or end_minute > 59:
                        raise ValueError("Invalid maintenance end time")
                    local_end = datetime(date.year, date.month, date.day, end_hour, end_minute, tzinfo=end_tz)
                    end_utc = local_end.astimezone(timezone.utc)
                    if end_utc <= start_utc:
                        end_utc += timedelta(days=1)
                    expected_ends.append(end_utc)
                if expected_ends and max(expected_ends) - start_utc <= timedelta(hours=72):
                    notice["start_utc"] = start_utc.isoformat(timespec="seconds")
                    notice["expected_end_utc"] = max(expected_ends).isoformat(timespec="seconds")
        if notice["timezone_unverified"]:
            notice["parse_result"] = "timezone_unverified"
        elif notice["start_utc"]:
            notice["parse_result"] = "scheduled_window_parsed"
        else:
            notice["parse_result"] = "invalid_or_out_of_range_duration"
    except (ValueError, OverflowError):
        notice["parse_result"] = "unparseable_notice"
    return notice


def resolve_observed_status(live_candidates: list[tuple[str, str, str, str]], notice: dict | None,
                            previous_known: str, now: datetime | None = None) -> dict:
    """Apply the conservative precedence rules to live and scheduled signals."""
    now = now or datetime.now(timezone.utc)
    live = next((item for item in live_candidates if item[1] == "live_payload"), None)
    if live:
        status, provenance, source, reason = live
        return {"status": status, "provenance": provenance, "source": source, "reason": reason}
    if notice and notice.get("completed"):
        return {
            "status": "operational", "provenance": "help_notice", "source": MAINTENANCE_URL,
            "reason": "Ubisoft's maintenance notice explicitly says maintenance is complete.",
        }
    if notice and notice.get("start_utc") and notice.get("expected_end_utc"):
        start = datetime.fromisoformat(notice["start_utc"])
        end = datetime.fromisoformat(notice["expected_end_utc"])
        if start <= now < end:
            return {
                "status": "maintenance", "provenance": "help_notice", "source": MAINTENANCE_URL,
                "reason": "Current time falls within Ubisoft's explicitly zoned maintenance window.",
            }
        if previous_known == "maintenance" and now >= end:
            return {
                "status": "verifying", "provenance": "window_elapsed", "source": MAINTENANCE_URL,
                "reason": "Expected maintenance end passed without a confirmed recovery signal.",
            }
    if previous_known == "maintenance":
        return {
            "status": "verifying", "provenance": "window_elapsed", "source": MAINTENANCE_URL,
            "reason": "Recovery has not been confirmed; remaining in verification.",
        }
    if notice and notice.get("timezone_unverified"):
        return {
            "status": "unknown", "provenance": "help_notice", "source": MAINTENANCE_URL,
            "reason": "A maintenance notice was found, but its timestamp has no timezone; schedule is unverified.",
        }
    return {
        "status": "unknown", "provenance": "empty_payload", "source": WIDGET_URL,
        "reason": "No confirmed live status or safely timed maintenance notice was found.",
    }


SAFE_RESPONSE_HEADERS = ("content-type", "date", "last-modified", "etag", "cache-control", "age", "x-cache")


def safe_source_url(url: str | None) -> str | None:
    """Keep source diagnostics useful without exposing credentials or query values."""
    if not url:
        return None
    try:
        parts = urlsplit(url)
        host = parts.hostname or ""
        if ":" in host and not host.startswith("["):
            host = f"[{host}]"
        if parts.port:
            host = f"{host}:{parts.port}"
        query = urlencode([(key, "[redacted]") for key, _ in parse_qsl(parts.query, keep_blank_values=True)])
        return urlunsplit((parts.scheme, host, parts.path, query, ""))
    except (TypeError, ValueError):
        return "[redacted source URL]"


def fetch_source(url: str, extra_headers: dict | None = None) -> tuple[str, dict]:
    request_headers = {
        "User-Agent": "Division2StatusWatch/1.0 (self-hosted status monitor)",
        "Accept": "text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.8",
        "Cache-Control": "no-cache",
    }
    request_headers.update(extra_headers or {})
    request = Request(url, headers=request_headers)
    try:
        with urlopen(request, timeout=25) as response:
            body = response.read(2_000_000)
            headers = {key.lower(): value for key, value in response.headers.items() if key.lower() in SAFE_RESPONSE_HEADERS}
            charset = response.headers.get_content_charset() or "utf-8"
            return body.decode(charset, errors="replace"), {
                "http_status": response.status, "response_headers": headers,
                "content_type": response.headers.get("Content-Type"), "error": None,
            }
    except HTTPError as exc:
        body = exc.read(2_000_000)
        headers = {key.lower(): value for key, value in exc.headers.items() if key.lower() in SAFE_RESPONSE_HEADERS} if exc.headers else {}
        return body.decode("utf-8", errors="replace"), {
            "http_status": exc.code, "response_headers": headers,
            "content_type": exc.headers.get("Content-Type") if exc.headers else None,
            "error": f"HTTP {exc.code} {exc.reason}",
        }
    except (URLError, TimeoutError, OSError, ValueError) as exc:
        return "", {"http_status": None, "response_headers": {}, "content_type": None, "error": str(exc)}


def check_ubisoft(previous_known: str = "unknown", previous_schedule: dict | None = None) -> dict:
    diagnostics = {}
    candidates = []

    if STATUS_API_URL:
        body, meta = fetch_source(STATUS_API_URL, UBISOFT_API_HEADERS)
        record = {"url": safe_source_url(STATUS_API_URL), "last_poll_utc": now_iso(), **meta}
        if meta["http_status"] and 200 <= meta["http_status"] < 300:
            record["last_successful_poll_utc"] = record["last_poll_utc"]
            try:
                payload = json.loads(body)
                status, structure = parse_live_api_payload(payload)
                record.update({"parse_result": "status_found" if status else "empty_or_unrecognized_payload", **structure})
                record["empty_payload_count"] = 0 if status else 1
                if status:
                    candidates.append((status, "live_payload", safe_source_url(STATUS_API_URL), "Explicit status fields found in the JSON response."))
            except (json.JSONDecodeError, TypeError) as exc:
                record.update({"parse_result": "invalid_json", "parse_error": str(exc), "empty_payload_count": 1})
        else:
            record.update({"parse_result": "http_error", "empty_payload_count": 0})
        diagnostics["live_api"] = record
    else:
        diagnostics["live_api"] = {"url": None, "parse_result": "not_configured", "empty_payload_count": 0}

    for key, url in (("widget", WIDGET_URL), ("status_page", PAGE_URL)):
        body, meta = fetch_source(url)
        record = {"url": safe_source_url(url), "last_poll_utc": now_iso(), **meta}
        if meta["http_status"] and 200 <= meta["http_status"] < 300:
            record["last_successful_poll_utc"] = record["last_poll_utc"]
            status = detect_live_status(body)
            record["parse_result"] = "status_found" if status else "empty_or_legend_only"
            record["empty_payload_count"] = 0 if status else 1
            record["legend_states"] = state_from_text(" ".join(PageSignalsText(body)))
            if status:
                candidates.append((status, "live_payload", safe_source_url(url), "An unambiguous status was found in the Ubisoft status page."))
        else:
            record.update({"parse_result": "http_error", "empty_payload_count": 0})
        diagnostics[key] = record

    notice_body, notice_meta = fetch_source(MAINTENANCE_URL)
    notice_record = {"url": safe_source_url(MAINTENANCE_URL), "last_poll_utc": now_iso(), **notice_meta}
    notice = None
    if notice_meta["http_status"] and 200 <= notice_meta["http_status"] < 300:
        notice_record["last_successful_poll_utc"] = notice_record["last_poll_utc"]
        notice = parse_maintenance_notice(notice_body)
        notice_record.update(notice)
        if notice["completed"]:
            candidates.append(("operational", "help_notice", MAINTENANCE_URL, "Ubisoft's maintenance notice explicitly says maintenance is complete."))
        elif notice["start_utc"] and notice["expected_end_utc"]:
            start = datetime.fromisoformat(notice["start_utc"])
            end = datetime.fromisoformat(notice["expected_end_utc"])
            if previous_schedule and previous_schedule.get("start_utc") == notice["start_utc"]:
                old_end = previous_schedule.get("expected_end_utc")
                if old_end:
                    end = max(end, datetime.fromisoformat(old_end))
                    notice["expected_end_utc"] = end.isoformat(timespec="seconds")
                    notice_record["expected_end_utc"] = notice["expected_end_utc"]
            now = datetime.now(timezone.utc)
            if start <= now < end:
                candidates.append(("maintenance", "help_notice", MAINTENANCE_URL, "Current time falls within Ubisoft's explicitly zoned maintenance window."))
            elif previous_known == "maintenance" and now >= end:
                candidates.append(("verifying", "window_elapsed", MAINTENANCE_URL, "Expected maintenance end passed without a confirmed recovery signal."))
    elif previous_known == "maintenance":
        candidates.append(("verifying", "error", MAINTENANCE_URL, "The maintenance notice is unavailable; recovery is unverified."))
    diagnostics["help_notice"] = notice_record

    resolved = resolve_observed_status(candidates, notice, previous_known)
    status, provenance, source, reason = (
        resolved["status"], resolved["provenance"], resolved["source"], resolved["reason"]
    )
    if status == "unknown" and all(d.get("error") for d in diagnostics.values() if d.get("url")):
        resolved["provenance"] = provenance = "error"
    errors = [f"{key}: {value['error']}" for key, value in diagnostics.items() if value.get("error")]
    error = "; ".join(errors) or None
    return {
        "status": status, "provenance": provenance, "source": source,
        "reason": reason, "error": error, "diagnostics": diagnostics,
        "scheduled_maintenance": notice,
    }


def PageSignalsText(document: str) -> list[str]:
    parser = PageSignals()
    parser.feed(document)
    return parser.text


def send_email(settings: dict, subject: str, body: str) -> None:
    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = settings["email_from"]
    message["To"] = settings["email_to"]
    message.set_content(body)
    security = settings["smtp_security"]
    if security == "ssl":
        with smtplib.SMTP_SSL(settings["smtp_host"], int(settings["smtp_port"]), timeout=20) as smtp:
            if settings["smtp_username"]:
                smtp.login(settings["smtp_username"], settings["smtp_password"])
            smtp.send_message(message)
    else:
        with smtplib.SMTP(settings["smtp_host"], int(settings["smtp_port"]), timeout=20) as smtp:
            smtp.ehlo()
            if security == "starttls":
                smtp.starttls()
                smtp.ehlo()
            if settings["smtp_username"]:
                smtp.login(settings["smtp_username"], settings["smtp_password"])
            smtp.send_message(message)


def send_whatsapp(settings: dict, status_label: str) -> None:
    phone_number_id = settings["whatsapp_phone_number_id"].strip()
    recipient = re.sub(r"\D", "", settings["whatsapp_to"])
    url = f"https://graph.facebook.com/{META_GRAPH_VERSION}/{phone_number_id}/messages"
    payload = {
        "messaging_product": "whatsapp",
        "to": recipient,
        "type": "template",
        "template": {
            "name": settings["whatsapp_template_name"].strip(),
            "language": {"code": settings["whatsapp_template_language"].strip()},
            "components": [{
                "type": "body",
                "parameters": [
                    {"type": "text", "text": status_label},
                    {"type": "text", "text": PAGE_URL},
                ],
            }],
        },
    }
    request = Request(url, data=json.dumps(payload).encode("utf-8"), method="POST", headers={
        "Authorization": f"Bearer {settings['whatsapp_access_token']}",
        "Content-Type": "application/json",
        "Accept": "application/json",
        "User-Agent": "TheDivision2StatusWatch/1.0",
    })
    with urlopen(request, timeout=20) as response:
        response.read(4096)


def send_gotify(
    settings: dict,
    body: str,
    title: str = "The Division 2 is back online",
) -> None:
    server = settings["gotify_server"].strip().rstrip("/")
    if server.endswith("/message"):
        server = server[:-8]
    parsed = urlsplit(server)
    if parsed.scheme not in ("http", "https") or not parsed.netloc or parsed.query or parsed.fragment:
        raise ValueError("Enter a Gotify server URL beginning with http:// or https://.")
    if parsed.username or parsed.password:
        raise ValueError("Do not put credentials in the Gotify server URL.")
    payload = json.dumps({
        "title": title,
        "message": body,
        "priority": int(settings["gotify_priority"]),
    }).encode("utf-8")
    token = settings["gotify_app_token"]

    def post(headers: dict) -> None:
        request = Request(
            server + "/message",
            data=payload,
            method="POST",
            headers={
                **headers,
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
        )
        with urlopen(request, timeout=20) as response:
            if not 200 <= response.status < 300:
                raise RuntimeError(f"Gotify returned HTTP {response.status}.")
            response.read(4096)

    try:
        post({"X-Gotify-Key": token})
    except HTTPError as first_error:
        if first_error.code != 401:
            raise
        first_error.close()
        try:
            # Some reverse proxies or older integrations handle the standard
            # bearer header while dropping Gotify's custom token header.
            post({"Authorization": f"Bearer {token}"})
        except HTTPError as second_error:
            if second_error.code == 401:
                second_error.close()
                raise RuntimeError(
                    "Gotify rejected the token in both documented headers (401). "
                    "Confirm this is an application token for this Gotify server, "
                    "or check whether a reverse proxy is removing authorization headers."
                ) from second_error
            raise


def notify_status(settings: dict, status: str) -> None:
    if status not in STATUS_LABELS:
        raise ValueError("Cannot send a notification for an unknown status.")
    if status == "operational":
        subject = "The Division 2 is back online"
        message = "The Division 2 is back online according to Ubisoft's status page."
    else:
        label = STATUS_LABELS[status]
        subject = f"The Division 2 status: {label}"
        message = f"Ubisoft reports The Division 2 status as {label}."
    body = f"{message}\n\nChecked at {now_iso()} (UTC).\n{PAGE_URL}"
    if settings.get("method") == "email":
        send_email(settings, subject, body)
    elif settings.get("method") == "whatsapp":
        send_whatsapp(settings, STATUS_LABELS[status])
    elif settings.get("method") == "gotify":
        send_gotify(settings, body, title=subject)
    else:
        raise ValueError("Choose an alert method in Settings.")


def effective_poll_interval_minutes(state: dict, user_interval: int, now: datetime | None = None) -> int:
    """Poll rapidly while Ubisoft has a confirmed non-Online state; preserve the saved interval."""
    now = now or datetime.now(timezone.utc)
    status = state.get("status", "unknown")
    last_known = state.get("last_known_status", "unknown")
    if status in ("maintenance", "problems", "outage", "verifying"):
        return 3
    if status != "operational":
        if last_known in ("maintenance", "problems", "outage"):
            return 3
        notice = state.get("scheduled_maintenance") or {}
        if notice.get("scheduled_date") == now.date().isoformat():
            return 3
    return user_interval


class Monitor:
    def __init__(self, start_worker: bool = True):
        self.lock = threading.RLock()
        self.check_lock = threading.Lock()
        self.wake = threading.Event()
        self.state = get_initial_state()
        self.settings = get_settings()
        self.worker = None
        if start_worker:
            self.start()

    def start(self):
        if self.worker is None:
            self.worker = threading.Thread(target=self._run, daemon=True)
            self.worker.start()

    def public_snapshot(self) -> dict:
        with self.lock:
            s = self.settings
            safe = {key: s[key] for key in (
                "interval_minutes", "notify_statuses", "method", "email_to", "smtp_host", "smtp_port",
                "smtp_security", "smtp_username", "email_from", "whatsapp_to",
                "whatsapp_phone_number_id", "whatsapp_template_name", "whatsapp_template_language",
                "gotify_server", "gotify_priority",
            )}
            safe["has_smtp_password"] = bool(s["smtp_password"])
            safe["has_whatsapp_access_token"] = bool(s["whatsapp_access_token"])
            safe["has_gotify_app_token"] = bool(s["gotify_app_token"])
            safe["effective_interval_minutes"] = effective_poll_interval_minutes(
                self.state, s["interval_minutes"]
            )
            return {"state": self.state.copy(), "settings": safe}

    def health_snapshot(self) -> dict:
        with self.lock:
            state = self.state.copy()
            sources = state.get("sources", {}).copy()
            return {
                "ok": True,
                "checked_at_utc": now_iso(),
                "last_poll_utc": state.get("last_checked"),
                "last_successful_poll_utc": max(
                    (item.get("last_successful_poll_utc") for item in sources.values() if item.get("last_successful_poll_utc")),
                    default=None,
                ),
                "current_state": state.get("status", "unknown"),
                "last_confirmed_state": state.get("last_known_status", "unknown"),
                "configured_interval_minutes": self.settings["interval_minutes"],
                "effective_interval_minutes": effective_poll_interval_minutes(
                    state, self.settings["interval_minutes"]
                ),
                "source": state.get("source"),
                "provenance": state.get("provenance"),
                "reason": state.get("reason"),
                "sources": sources,
                "last_error": state.get("error"),
                "empty_payload_count": sum(int(item.get("empty_payload_count", 0)) for item in sources.values()),
                "transitions": state.get("transitions", [])[-25:],
            }

    def save_settings(self, incoming: dict) -> dict:
        with self.lock:
            updated = self.settings.copy()
            ordinary = (
                "method", "email_to", "smtp_host", "smtp_security", "smtp_username",
                "email_from", "whatsapp_to", "whatsapp_phone_number_id",
                "whatsapp_template_name", "whatsapp_template_language",
                "gotify_server",
            )
            for key in ordinary:
                if key in incoming:
                    updated[key] = str(incoming[key]).strip()
            if "notify_statuses" in incoming:
                selected = incoming["notify_statuses"]
                if not isinstance(selected, list) or any(status not in ALERT_STATES for status in selected):
                    raise ValueError("Choose valid status alerts.")
                updated["notify_statuses"] = [status for status in ALERT_STATES if status in selected]
            for key in ("smtp_password", "whatsapp_access_token", "gotify_app_token"):
                value = str(incoming.get(key, "")).strip()
                if value:
                    updated[key] = value
            try:
                interval = int(incoming.get("interval_minutes", updated["interval_minutes"]))
                updated["smtp_port"] = int(incoming.get("smtp_port", updated["smtp_port"]))
                updated["gotify_priority"] = int(incoming.get("gotify_priority", updated["gotify_priority"]))
            except (TypeError, ValueError):
                raise ValueError("Interval, SMTP port, and Gotify priority must be numbers.")
            if interval not in ALLOWED_INTERVALS:
                raise ValueError("Choose a check interval of 3, 5, 10, 15, 20, 25, 30, or 60 minutes.")
            if not 0 <= updated["gotify_priority"] <= 10:
                raise ValueError("Gotify priority must be from 0 to 10.")
            updated["interval_minutes"] = interval
            if updated["method"] not in ("none", "email", "whatsapp", "gotify"):
                raise ValueError("Choose email, WhatsApp, or Gotify notifications.")
            if updated["smtp_security"] not in ("starttls", "ssl", "none"):
                raise ValueError("Choose a valid email connection security setting.")
            if updated["method"] == "email" and not all(updated[k] for k in ("email_to", "smtp_host", "email_from")):
                raise ValueError("Enter the recipient email, SMTP server, and sender email.")
            if updated["method"] == "whatsapp" and not all(updated[k] for k in (
                "whatsapp_to", "whatsapp_phone_number_id", "whatsapp_access_token",
                "whatsapp_template_name", "whatsapp_template_language",
            )):
                raise ValueError("Enter your WhatsApp number, Phone Number ID, access token, template name, and language.")
            if updated["method"] == "gotify" and not all(updated[k] for k in ("gotify_server", "gotify_app_token")):
                raise ValueError("Enter your Gotify server URL and application token.")
            self.settings = updated
            write_json(SETTINGS_PATH, updated)
            self.wake.set()
        return self.public_snapshot()

    def test_gotify(self, incoming: dict) -> None:
        with self.lock:
            settings = self.settings.copy()
        server = str(incoming.get("gotify_server", settings["gotify_server"])).strip()
        token_input = str(incoming.get("gotify_app_token", "")).strip()
        token = token_input or settings["gotify_app_token"]
        try:
            priority = int(incoming.get("gotify_priority", settings["gotify_priority"]))
        except (TypeError, ValueError):
            raise ValueError("Gotify priority must be a number from 0 to 10.")
        if not server:
            raise ValueError("Enter your Gotify server URL.")
        if not token:
            raise ValueError("Enter a Gotify application token.")
        if not 0 <= priority <= 10:
            raise ValueError("Gotify priority must be from 0 to 10.")
        settings.update({
            "gotify_server": server,
            "gotify_app_token": token,
            "gotify_priority": priority,
        })
        send_gotify(
            settings,
            "This is a test push from The Division 2 Status Watch. If you received it, your Gotify setup is working.",
            title="The Division 2 Status Watch test",
        )

    def check_once(self) -> dict:
        if not self.check_lock.acquire(blocking=False):
            return self.public_snapshot()
        try:
            with self.lock:
                previous_known = self.state.get("last_known_status", "unknown")
                previous_schedule = self.state.get("scheduled_maintenance")
            try:
                result = check_ubisoft(previous_known, previous_schedule)
            except Exception as exc:
                log.exception("Status source processing failed")
                fallback_status = "verifying" if previous_known == "maintenance" else "unknown"
                fallback_source = MAINTENANCE_URL if fallback_status == "verifying" else WIDGET_URL
                result = {
                    "status": fallback_status, "provenance": "error", "source": fallback_source,
                    "reason": "Status processing failed; recovery is not confirmed.", "error": str(exc),
                    "diagnostics": self.state.get("sources", {}).copy(),
                    "scheduled_maintenance": previous_schedule,
                }
                result["diagnostics"]["monitor"] = {
                    "url": None, "last_poll_utc": now_iso(), "parse_result": "processor_exception",
                    "error": str(exc), "empty_payload_count": 0,
                }
            status = result["status"]
            with self.lock:
                previous_current = self.state.get("status", "unknown")
                previous_known = self.state.get("last_known_status", "unknown")
                checked = now_iso()
                diagnostics = result["diagnostics"]
                old_sources = self.state.get("sources", {})
                for name, item in diagnostics.items():
                    old_record = old_sources.get(name, {})
                    old_empty = int(old_record.get("empty_payload_count", 0))
                    if (not item.get("last_successful_poll_utc") and old_record.get("url") == item.get("url")
                            and old_record.get("last_successful_poll_utc")):
                        item["last_successful_poll_utc"] = old_record["last_successful_poll_utc"]
                    if item.get("parse_result") in (
                        "empty_or_legend_only", "empty_or_unrecognized_payload", "invalid_json", "notice_not_found",
                    ):
                        item["empty_payload_count"] = old_empty + 1
                    elif item.get("error"):
                        item["empty_payload_count"] = old_empty
                    else:
                        item["empty_payload_count"] = 0
                self.state.update({
                    "status": status, "last_checked": checked,
                    "source": result["source"], "provenance": result["provenance"],
                    "reason": result["reason"], "error": result["error"],
                    "sources": diagnostics, "scheduled_maintenance": result["scheduled_maintenance"],
                })
                if status in ALERT_STATES:
                    if status != previous_known:
                        self.state["last_change"] = checked
                        if previous_known in ALERT_STATES and status in self.settings["notify_statuses"]:
                            self.state["pending_notification"] = status
                        else:
                            self.state["pending_notification"] = None
                        self.state["notification_error"] = None
                    self.state["last_known_status"] = status
                if status != previous_current:
                    transitions = self.state.get("transitions", [])
                    source_diagnostic = next(
                        (item for item in diagnostics.values() if item.get("url") == result["source"]),
                        None,
                    )
                    transitions.append({
                        "previous_state": previous_current,
                        "new_state": status,
                        "source": result["provenance"],
                        "timestamp_utc": checked,
                        "reason": result["reason"],
                        "source_diagnostics": source_diagnostic,
                    })
                    self.state["transitions"] = transitions[-100:]
                    log.info("Status transition %s -> %s via %s", previous_current, status, result["provenance"])
                write_json(STATE_PATH, self.state)
                settings = self.settings.copy()
                pending = self.state.get("pending_notification")
                if pending not in settings["notify_statuses"]:
                    self.state["pending_notification"] = None
                    self.state["notification_error"] = None
                    pending = None
                    write_json(STATE_PATH, self.state)
            if status == pending and pending:
                if settings.get("method") not in ("email", "whatsapp", "gotify"):
                    with self.lock:
                        self.state["notification_error"] = f"{STATUS_LABELS[pending]} alert pending. Choose Email, WhatsApp, or Gotify in settings."
                        write_json(STATE_PATH, self.state)
                else:
                    try:
                        notify_status(settings, pending)
                        log.info("Status notification sent for %s via %s", pending, settings.get("method"))
                        with self.lock:
                            self.state["pending_notification"] = None
                            self.state["notification_error"] = None
                            write_json(STATE_PATH, self.state)
                    except Exception:
                        log.exception("Status notification could not be sent")
                        with self.lock:
                            self.state["notification_error"] = "The status alert could not be sent and will be retried. Check settings and container logs."
                            write_json(STATE_PATH, self.state)
            return self.public_snapshot()
        finally:
            self.check_lock.release()

    def _run(self):
        while True:
            try:
                self.check_once()
            except Exception:
                log.exception("Monitor poll failed unexpectedly")
            with self.lock:
                interval_minutes = effective_poll_interval_minutes(
                    self.state, self.settings["interval_minutes"]
                )
                seconds = interval_minutes * 60
                schedule = self.state.get("scheduled_maintenance") or {}
                if schedule.get("start_utc"):
                    until_start = (datetime.fromisoformat(schedule["start_utc"]) - datetime.now(timezone.utc)).total_seconds()
                    if 0 < until_start <= 24 * 60 * 60:
                        seconds = min(seconds, max(30, until_start - ACTIVE_POLL_SECONDS))
            self.wake.wait(seconds)
            self.wake.clear()


MONITOR = Monitor(start_worker=False)


def health_client_allowed(remote_addr: str) -> bool:
    try:
        address = ipaddress.ip_address(remote_addr)
        if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped:
            address = address.ipv4_mapped
        if address.is_loopback or address.is_private or address.is_link_local:
            return True
        return address in ipaddress.ip_network("100.64.0.0/10")
    except ValueError:
        return False

INDEX_HTML = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="theme-color" content="#10171d"><link rel="icon" type="image/png" href="/favicon.png"><title>The Division 2 Status Watch</title>
<style>
:root{color-scheme:dark;--bg:#10171d;--panel:#19232b;--line:#2a3944;--muted:#9aadb9;--text:#eef4f6;--green:#54d69a;--amber:#ffc86a;--red:#ff7676;--blue:#83b8ff}
*{box-sizing:border-box}body{margin:0;background-color:var(--bg);background-image:radial-gradient(ellipse at 82% -8%,rgba(40,55,70,.48) 0,transparent 38%),linear-gradient(rgba(9,14,19,.58),rgba(9,14,19,.78)),url('/background.png');background-position:center,center,center;background-size:cover,cover,cover;background-attachment:fixed,fixed,fixed;background-repeat:no-repeat;color:var(--text);font:15px/1.5 system-ui,-apple-system,Segoe UI,sans-serif}
main{width:min(960px,calc(100% - 32px));margin:44px auto 72px}header{display:flex;align-items:center;justify-content:space-between;gap:20px;margin-bottom:24px}
.eyebrow{text-transform:uppercase;letter-spacing:.13em;color:var(--blue);font-size:11px;font-weight:750}h1{margin:4px 0 0;font-size:clamp(25px,4vw,36px);line-height:1.16;letter-spacing:-.035em}
.logo{height:44px;width:44px;display:grid;place-items:center;border:1px solid #405361;border-radius:14px;color:var(--blue);font-weight:850;font-size:18px}
.card{background:linear-gradient(145deg,rgba(28,40,49,.91),rgba(23,33,40,.94));border:1px solid var(--line);border-radius:18px;padding:22px;box-shadow:0 12px 34px #0002;backdrop-filter:blur(3px)}
.status-card{display:grid;grid-template-columns:1fr auto;gap:20px;align-items:center;margin-bottom:18px}.label{color:var(--muted);font-size:12px;font-weight:700;text-transform:uppercase;letter-spacing:.09em}
.status-name{font-size:28px;font-weight:760;letter-spacing:-.03em;margin:2px 0}.status-sub{color:var(--muted);font-size:13px}
.status-pill{border:1px solid var(--line);border-radius:999px;padding:8px 12px;font-size:12px;font-weight:750;text-transform:uppercase;letter-spacing:.08em;white-space:nowrap}
.status-pill.operational,.status-pill.online{color:var(--green);border-color:#39795f}.status-pill.maintenance,.status-pill.problems,.status-pill.verifying{color:var(--amber);border-color:#7d673c}.status-pill.outage{color:var(--red);border-color:#7b4242}.status-pill.unknown{color:var(--muted)}
.columns{display:grid;grid-template-columns:1.05fr .95fr;gap:18px;align-items:start}h2{margin:0 0 4px;font-size:19px;letter-spacing:-.02em}.intro{color:var(--muted);margin:0 0 20px;font-size:13px}
.field{margin:0 0 14px}label{display:block;font-size:13px;font-weight:650;margin-bottom:6px}
input,select{width:100%;border:1px solid #3a4a55;border-radius:9px;background:#111a20;color:var(--text);padding:10px 11px;font:inherit;outline:none}
input:focus,select:focus{border-color:var(--blue);box-shadow:0 0 0 3px #83b8ff20}input::placeholder{color:#71838e}
.inline{display:grid;grid-template-columns:1fr 1fr;gap:12px}.radio-row{display:grid;grid-template-columns:repeat(3,1fr);gap:10px;margin:12px 0 16px}
.radio{border:1px solid #354651;background:#141e24;border-radius:10px;padding:11px 12px;display:flex;gap:9px;align-items:center;cursor:pointer}.radio input{width:auto;accent-color:#83b8ff}
 .status-options{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px}.status-option{display:flex;align-items:center;gap:9px;border:1px solid #354651;background:#141e24;border-radius:10px;padding:10px 12px;font-weight:550;cursor:pointer}.status-option input{width:16px;height:16px;margin:0;accent-color:#83b8ff;flex:none}
.section{border-top:1px solid var(--line);padding-top:16px;margin-top:16px}.section-title{font-size:13px;font-weight:750;margin-bottom:12px}.hint{color:var(--muted);font-size:11px;margin-top:5px}
button{border:0;border-radius:9px;background:#88baff;color:#0c1820;font:750 14px system-ui,sans-serif;padding:11px 16px;cursor:pointer}button:hover{background:#a4cbff}button:disabled{opacity:.55;cursor:wait}
.secondary{background:#263641;color:var(--text);border:1px solid #3b4d58}.secondary:hover{background:#30434f}.actions{display:flex;align-items:center;gap:12px;margin-top:20px}
.message{min-height:20px;font-size:12px;color:var(--muted)}.message.error{color:var(--red)}.message.ok{color:var(--green)}
.info-list{display:grid;gap:12px;margin:16px 0 0}.info-row{display:flex;justify-content:space-between;gap:16px;font-size:13px}.info-row span:first-child{color:var(--muted)}
.notice{border-left:2px solid #60798b;padding:2px 0 2px 12px;margin-top:20px;color:var(--muted);font-size:12px}.source{display:inline-block;margin-top:18px;color:var(--blue);font-size:12px;text-decoration:none}.source:hover{text-decoration:underline}[hidden]{display:none!important}
@media(max-width:740px){main{margin-top:24px}.columns{grid-template-columns:1fr}.status-card{grid-template-columns:1fr auto}.card{padding:18px}}
 @media(max-width:520px){.radio-row,.status-options{grid-template-columns:1fr}}
@media(max-width:420px){.status-card{grid-template-columns:1fr}.status-pill{justify-self:start}.inline{grid-template-columns:1fr;gap:0}}
</style></head><body><main>
<header><div><div class="eyebrow">Self-hosted game monitor</div><h1>The Division 2 Status Watch</h1></div><div class="logo" aria-hidden="true">D2</div></header>
<section class="card status-card" aria-live="polite"><div><div class="label">Ubisoft server status</div><div id="status-name" class="status-name">Checking…</div><div id="status-sub" class="status-sub">Waiting for the first check</div></div><div id="status-pill" class="status-pill unknown">Unknown / Unverified</div></section>
<div class="columns"><section class="card"><h2>Monitor settings</h2><p class="intro">Choose how often to check, which statuses to alert for, and where to send notifications.</p>
<form id="settings-form"><div class="field"><label for="interval">Check interval</label><select id="interval" name="interval_minutes">
<option value="3">Every 3 minutes</option><option value="5">Every 5 minutes</option><option value="10">Every 10 minutes</option><option value="15">Every 15 minutes</option><option value="20">Every 20 minutes</option><option value="25">Every 25 minutes</option><option value="30">Every 30 minutes</option><option value="60">Every 60 minutes</option>
</select><div class="hint">This is used while Online. During Maintenance, Problems, or Outage, checks temporarily run every 3 minutes and return to this interval when Online returns.</div></div><div class="field"><div class="section-title">Status change alerts</div><div class="hint">Send a notification when Ubisoft changes to any selected status. Online (Operational) is selected by default.</div><div class="status-options"><label class="status-option"><input type="checkbox" name="notify_statuses" value="operational"> Online (Operational)</label><label class="status-option"><input type="checkbox" name="notify_statuses" value="maintenance"> Maintenance</label><label class="status-option"><input type="checkbox" name="notify_statuses" value="problems"> Problems</label><label class="status-option"><input type="checkbox" name="notify_statuses" value="outage"> Outage</label></div></div><div class="field"><label>Notification delivery</label><div class="radio-row"><label class="radio"><input type="radio" name="method" value="email"> Email</label><label class="radio"><input type="radio" name="method" value="whatsapp"> WhatsApp</label><label class="radio"><input type="radio" name="method" value="gotify"> Gotify push</label></div></div>
<div id="email-settings" class="section" hidden><div class="section-title">Email delivery</div>
<div class="field"><label for="email_to">Send alerts to</label><input id="email_to" name="email_to" type="email" autocomplete="email" placeholder="you@example.com"></div>
<div class="inline"><div class="field"><label for="smtp_host">SMTP server</label><input id="smtp_host" name="smtp_host" placeholder="smtp.example.com"></div><div class="field"><label for="smtp_port">SMTP port</label><input id="smtp_port" name="smtp_port" type="number" min="1" max="65535" placeholder="587"></div></div>
<div class="inline"><div class="field"><label for="smtp_security">Connection security</label><select id="smtp_security" name="smtp_security"><option value="starttls">STARTTLS (usually 587)</option><option value="ssl">SSL/TLS (usually 465)</option><option value="none">None</option></select></div><div class="field"><label for="email_from">Sender email</label><input id="email_from" name="email_from" type="email" placeholder="alerts@example.com"></div></div>
<div class="field"><label for="smtp_username">SMTP username</label><input id="smtp_username" name="smtp_username" autocomplete="username" placeholder="Optional if relay is allowed"></div>
<div class="field"><label for="smtp_password">SMTP password</label><input id="smtp_password" name="smtp_password" type="password" autocomplete="new-password" placeholder="Leave blank to keep saved password"><div class="hint">A mail provider may require an app password. Saved passwords are never shown here.</div></div></div>
<div id="whatsapp-settings" class="section" hidden><div class="section-title">WhatsApp Cloud API (Meta)</div>
<div class="field"><label for="whatsapp_to">Your WhatsApp number</label><input id="whatsapp_to" name="whatsapp_to" type="tel" autocomplete="tel" placeholder="+15551234567"><div class="hint">Use international format, including + and country code.</div></div>
<div class="field"><label for="whatsapp_phone_number_id">WhatsApp Phone Number ID</label><input id="whatsapp_phone_number_id" name="whatsapp_phone_number_id" autocomplete="off" placeholder="Phone Number ID from Meta"></div>
<div class="field"><label for="whatsapp_access_token">Meta access token</label><input id="whatsapp_access_token" name="whatsapp_access_token" type="password" autocomplete="new-password" placeholder="Leave blank to keep saved token"><div class="hint">Use an access token with WhatsApp Business messaging permission. The token is stored privately.</div></div>
<div class="field"><label for="whatsapp_template_name">Approved message template name</label><input id="whatsapp_template_name" name="whatsapp_template_name" autocomplete="off" placeholder="division2_status_alert"></div>
<div class="field"><label for="whatsapp_template_language">Template language code</label><input id="whatsapp_template_language" name="whatsapp_template_language" autocomplete="off" value="en_US" placeholder="en_US"><div class="hint">The template must have two body placeholders: {{1}} for the status and {{2}} for the Ubisoft status page URL.</div></div></div>
<div id="gotify-settings" class="section" hidden><div class="section-title">Gotify push notification</div>
<div class="field"><label for="gotify_server">Gotify server URL</label><input id="gotify_server" name="gotify_server" type="url" placeholder="https://gotify.example.com"><div class="hint">Enter the server address, optionally including a base path. You can also paste the full address ending in /message.</div></div>
<div class="field"><label for="gotify_app_token">Gotify application token</label><input id="gotify_app_token" name="gotify_app_token" type="password" autocomplete="new-password" placeholder="Leave blank to keep saved token"><div class="hint">Create an application in Gotify and copy its application token. The token is stored privately and never shown again here.</div></div>
<div class="field"><label for="gotify_priority">Notification priority</label><select id="gotify_priority" name="gotify_priority"><option value="0">0 — No notification</option><option value="1">1 — Quiet</option><option value="2">2 — Quiet</option><option value="3">3 — Quiet</option><option value="4">4 — Sound</option><option value="5">5 — Sound (default)</option><option value="6">6 — Sound</option><option value="7">7 — Sound</option><option value="8">8 — Sound and vibration</option><option value="9">9 — Sound and vibration</option><option value="10">10 — Sound and vibration</option></select></div>
<div class="actions"><button id="test-gotify-button" class="secondary" type="button">Send test push</button><div id="gotify-test-message" class="message" role="status"></div></div></div>
<div class="actions"><button id="save-button" type="submit">Save settings</button><div id="message" class="message" role="status"></div></div></form></section>
<aside class="card"><h2>Monitor details</h2><p class="intro">Alerts are sent once when Ubisoft changes to a status you selected.</p>
<div class="info-list"><div class="info-row"><span>Last checked</span><strong id="last-checked">—</strong></div><div class="info-row"><span>Last status change</span><strong id="last-change">—</strong></div><div class="info-row"><span>Current check interval</span><strong id="effective-interval">—</strong></div><div class="info-row"><span>Alert method</span><strong id="alert-method">Not set</strong></div></div>
<div id="monitor-note" class="notice">The monitor never treats the status legend or an expected maintenance end time as proof that servers are Online. A notice without a timezone is marked unverified. After the expected end, the status remains Verifying until Ubisoft confirms recovery.</div>
<a class="source" href="https://www.ubisoft.com/en-us/game/the-division/the-division-2/status" target="_blank" rel="noreferrer">Open Ubisoft status page ↗</a>
<div class="actions"><button id="check-button" class="secondary" type="button">Check now</button></div></aside></div></main>
<script>
const form=document.getElementById('settings-form'),message=document.getElementById('message');
const labels={operational:'Online (Operational)',online:'Online',maintenance:'Maintenance',problems:'Problems',outage:'Outage',verifying:'Verifying / Potentially Extended',unknown:'Unknown / Unverified'};
function time(v){if(!v)return '—';const d=new Date(v);return Number.isNaN(d.getTime())?v:d.toLocaleString()}
function method(v){document.getElementById('email-settings').hidden=v!=='email';document.getElementById('whatsapp-settings').hidden=v!=='whatsapp';document.getElementById('gotify-settings').hidden=v!=='gotify';for(const r of document.querySelectorAll('input[name="method"]'))r.checked=r.value===v}
function render(data,syncSettings=true){
  const s=data.state||{},c=data.settings||{},st=s.status||'unknown';
  const shownStatus=st;
  document.getElementById('status-name').textContent=labels[shownStatus]||'Unknown';
  document.getElementById('status-pill').textContent=labels[shownStatus]||'Unknown';
  document.getElementById('status-pill').className='status-pill '+shownStatus;
  const detail=s.reason||s.error||'No confirmed status is available.';
  document.getElementById('status-sub').textContent=s.last_checked?(s.notification_error?detail+' '+s.notification_error:detail+' Checked '+time(s.last_checked)):detail;
  document.getElementById('last-checked').textContent=time(s.last_checked);
  document.getElementById('last-change').textContent=time(s.last_change);
  const configuredInterval=Number(c.interval_minutes||5),effectiveInterval=Number(c.effective_interval_minutes||configuredInterval);
  document.getElementById('effective-interval').textContent=`Every ${effectiveInterval} minutes${effectiveInterval<configuredInterval?' (temporary)':''}`;
  if(!syncSettings)return;
  document.getElementById('alert-method').textContent=c.method==='email'?'Email':c.method==='whatsapp'?'WhatsApp':c.method==='gotify'?'Gotify push':'Not set';
  document.getElementById('interval').value=String(c.interval_minutes||5);
  method(c.method||'none');
  for(const k of ['email_to','smtp_host','smtp_port','smtp_security','smtp_username','email_from','whatsapp_to','whatsapp_phone_number_id','whatsapp_template_name','whatsapp_template_language','gotify_server','gotify_priority'])if(c[k]!==undefined)document.getElementById(k).value=c[k];
  const selected=Array.isArray(c.notify_statuses)?c.notify_statuses:['operational'];
  for(const input of document.querySelectorAll('input[name="notify_statuses"]'))input.checked=selected.includes(input.value);
  if(c.has_smtp_password)document.getElementById('smtp_password').placeholder='Saved; leave blank to keep';
  if(c.has_whatsapp_access_token)document.getElementById('whatsapp_access_token').placeholder='Saved; leave blank to keep';
  if(c.has_gotify_app_token)document.getElementById('gotify_app_token').placeholder='Saved; leave blank to keep';
}
for(const radio of document.querySelectorAll('input[name="method"]'))radio.addEventListener('change',()=>method(radio.value));
let settingsLoaded=false;
async function refresh(){const r=await fetch('/api/status');if(!r.ok)throw Error('Could not load status');render(await r.json(),!settingsLoaded);settingsLoaded=true}
form.addEventListener('submit',async e=>{e.preventDefault();const data=Object.fromEntries(new FormData(form).entries());data.notify_statuses=[...form.querySelectorAll('input[name="notify_statuses"]:checked')].map(input=>input.value);data.method=form.querySelector('input[name="method"]:checked')?.value||'none';if(data.method!=='email')for(const k of ['email_to','smtp_host','smtp_port','smtp_security','smtp_username','smtp_password','email_from'])delete data[k];if(data.method!=='whatsapp')for(const k of ['whatsapp_to','whatsapp_phone_number_id','whatsapp_access_token','whatsapp_template_name','whatsapp_template_language'])delete data[k];if(data.method!=='gotify')for(const k of ['gotify_server','gotify_app_token','gotify_priority'])delete data[k];const b=document.getElementById('save-button');b.disabled=true;message.className='message';message.textContent='Saving…';try{const r=await fetch('/api/settings',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});const v=await r.json();if(!r.ok)throw Error(v.error||'Could not save settings');render(v);message.className='message ok';message.textContent='Settings saved.';document.getElementById('smtp_password').value='';document.getElementById('whatsapp_access_token').value='';document.getElementById('gotify_app_token').value=''}catch(err){message.className='message error';message.textContent=err.message}finally{b.disabled=false}});
document.getElementById('check-button').addEventListener('click',async e=>{const b=e.currentTarget;b.disabled=true;b.textContent='Checking…';try{const r=await fetch('/api/check',{method:'POST'});render(await r.json(),false)}catch(err){message.className='message error';message.textContent=err.message}finally{b.disabled=false;b.textContent='Check now'}});
document.getElementById('test-gotify-button').addEventListener('click',async e=>{const b=e.currentTarget,result=document.getElementById('gotify-test-message'),data=Object.fromEntries(new FormData(form).entries());b.disabled=true;b.textContent='Sending…';result.className='message';result.textContent='Sending test push…';try{const r=await fetch('/api/test-gotify',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});const v=await r.json();if(!r.ok)throw Error(v.error||'Gotify test failed');result.className='message ok';result.textContent=v.message||'Test push accepted by Gotify.'}catch(err){result.className='message error';result.textContent=err.message}finally{b.disabled=false;b.textContent='Send test push'}});
refresh().catch(err=>document.getElementById('status-sub').textContent=err.message);setInterval(()=>refresh().catch(()=>{}),15000);
</script></body></html>"""


class Handler(BaseHTTPRequestHandler):
    server_version = "Division2StatusWatch/1.0"

    def log_message(self, fmt, *args):
        log.info("%s - %s", self.client_address[0], fmt % args)

    def authorized(self) -> bool:
        supplied = self.headers.get("Authorization", "")
        expected = "Basic " + base64.b64encode(f"{WEB_USERNAME}:{WEB_PASSWORD}".encode()).decode("ascii")
        if supplied == expected:
            return True
        self.send_response(401)
        self.send_header("WWW-Authenticate", 'Basic realm="The Division 2 Status Watch"')
        self.send_header("Content-Length", "0")
        self.end_headers()
        return False

    def json_response(self, code: int, value: dict):
        body = json.dumps(value).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/health":
            if not health_client_allowed(self.client_address[0]):
                self.send_error(403, "Health endpoint is restricted to local and Tailscale clients")
                return
            if not self.authorized():
                return
            self.json_response(200, MONITOR.health_snapshot())
            return
        if not self.authorized():
            return
        if self.path == "/api/status":
            self.json_response(200, MONITOR.public_snapshot())
        elif self.path == "/favicon.png":
            self.send_response(200)
            self.send_header("Content-Type", "image/png")
            self.send_header("Cache-Control", "public, max-age=86400")
            self.send_header("Content-Length", str(len(FAVICON_BYTES)))
            self.end_headers()
            self.wfile.write(FAVICON_BYTES)
        elif self.path == "/background.png":
            body = BACKGROUND_PATH.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "image/png")
            self.send_header("Cache-Control", "public, max-age=86400")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif self.path in ("/", "/index.html"):
            body = INDEX_HTML.encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_error(404)

    def do_POST(self):
        if not self.authorized():
            return
        if self.path not in ("/api/settings", "/api/check", "/api/test-gotify"):
            self.send_error(404)
            return
        try:
            if self.path == "/api/check":
                self.json_response(200, MONITOR.check_once())
                return
            length = min(int(self.headers.get("Content-Length", "0")), 65536)
            incoming = json.loads(self.rfile.read(length).decode())
            if self.path == "/api/settings":
                self.json_response(200, MONITOR.save_settings(incoming))
            else:
                try:
                    MONITOR.test_gotify(incoming)
                    self.json_response(200, {"message": "Gotify accepted the test push. Check your phone."})
                except ValueError as exc:
                    self.json_response(400, {"error": str(exc)})
                except Exception as exc:
                    log.warning("Gotify test push failed: %s", exc)
                    self.json_response(502, {"error": f"Gotify test failed: {exc}"})
        except (ValueError, json.JSONDecodeError) as exc:
            self.json_response(400, {"error": str(exc)})
        except Exception:
            log.exception("Request failed")
            self.json_response(500, {"error": "The request failed. Check the container logs."})


def main():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    MONITOR.start()
    server = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    log.info("The Division 2 Status Watch listening on port %s", PORT)
    server.serve_forever()


if __name__ == "__main__":
    main()

