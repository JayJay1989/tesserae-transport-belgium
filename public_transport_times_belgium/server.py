"""Next-departures fetch for the public_transport_times widget.

iRail exposes Belgian NMBS/SNCB liveboards without credentials. We cache for
60 seconds per station/options pair because dashboards can re-render often and
iRail asks clients to avoid unnecessary polling.
"""

from __future__ import annotations

import contextlib
import json
import re
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

CACHE_TTL_S = 60
HTTP_TIMEOUT_S = 10
USER_AGENT = "tesserae/0.1 (+public_transport_times)"
BASE = "https://api.irail.be"


def _build_url(params: dict[str, Any]) -> str:
    query = urllib.parse.urlencode(params)
    return f"{BASE}/liveboard/?{query}"


def _cached(path: Path) -> dict[str, Any] | None:
    if not path.exists():
        return None
    if time.time() - path.stat().st_mtime >= CACHE_TTL_S:
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None


def _as_list(value: Any) -> list[Any]:
    if isinstance(value, list):
        return value
    if value is None:
        return []
    return [value]


def _as_int(value: Any, default: int = 0) -> int:
    with contextlib.suppress(TypeError, ValueError):
        return int(value)
    return default


def _cache_part(value: Any) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", str(value)).strip("_") or "station"


def _epoch_to_iso(value: Any, *, offset_s: int = 0) -> str:
    ts = _as_int(value)
    if ts <= 0:
        return ""
    return datetime.fromtimestamp(ts + offset_s, tz=timezone.utc).isoformat()


def _vehicle_shortname(d: dict[str, Any]) -> str:
    vehicleinfo = d.get("vehicleinfo") or {}
    if vehicleinfo.get("shortname"):
        return str(vehicleinfo["shortname"])
    vehicle = str(d.get("vehicle") or "")
    return vehicle.removeprefix("BE.NMBS.")


def _slim_departure(d: dict[str, Any], *, arrdep: str) -> dict[str, Any]:
    delay_s = _as_int(d.get("delay"))
    destination = str(d.get("station") or "")
    vehicle = _vehicle_shortname(d)
    canceled = bool(_as_int(d.get("canceled")))
    left_or_arrived = bool(_as_int(d.get("arrived" if arrdep == "arrival" else "left")))
    platforminfo = d.get("platforminfo") or {}

    return {
        "scheduled": _epoch_to_iso(d.get("time")),
        "estimated": _epoch_to_iso(d.get("time"), offset_s=delay_s),
        "platform": platforminfo.get("name") or d.get("platform") or "",
        "platform_normal": str(platforminfo.get("normal", "1")) == "1",
        "at_platform": left_or_arrived,
        "route_number": vehicle,
        "route_name": vehicle,
        "direction_name": destination,
        "delay_seconds": delay_s,
        "canceled": canceled,
        "occupancy": (d.get("occupancy") or {}).get("name") or "",
    }


def _within_minutes(d: dict[str, Any], minutes_ahead: int, *, now_s: int | None = None) -> bool:
    if minutes_ahead <= 0:
        return True
    now = int(time.time()) if now_s is None else now_s
    scheduled = _as_int(d.get("time"))
    if scheduled <= 0:
        return True
    estimated = scheduled + _as_int(d.get("delay"))
    return estimated <= now + (minutes_ahead * 60)


def fetch(
    options: dict[str, Any], settings: dict[str, Any], *, ctx: dict[str, Any]
) -> dict[str, Any]:
    station = (options.get("station") or "").strip()
    station_id = (options.get("station_id") or "").strip()
    if not station and not station_id:
        return {"error": "Set a station name or iRail station ID on the cell."}

    max_results = max(1, min(20, _as_int(options.get("max_results"), 5)))
    minutes_ahead = max(0, min(240, _as_int(options.get("minutes_ahead"), 60)))
    stop_label = (options.get("stop_label") or "").strip()
    lang = (options.get("lang") or settings.get("lang") or "en").strip().lower()
    if lang not in {"nl", "fr", "en", "de"}:
        lang = "en"
    arrdep = (options.get("arrdep") or "departure").strip().lower()
    if arrdep not in {"departure", "arrival"}:
        arrdep = "departure"

    data_dir = Path(ctx["data_dir"])
    data_dir.mkdir(parents=True, exist_ok=True)
    station_key = _cache_part(station_id or station)
    cache_key = f"irail_{arrdep}_{lang}_{station_key}_{max_results}_{minutes_ahead}.json"
    cache_path = data_dir / cache_key
    cached = _cached(cache_path)
    if cached is not None:
        return cached

    params: dict[str, Any] = {
        "format": "json",
        "lang": lang,
        "arrdep": arrdep,
        "alerts": "false",
    }
    if station_id:
        params["id"] = station_id
    else:
        params["station"] = station
    url = _build_url(params)

    try:
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT_S) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except Exception as err:
        return {"error": f"{type(err).__name__}: {err}"}

    board_key = "arrivals" if arrdep == "arrival" else "departures"
    item_key = "arrival" if arrdep == "arrival" else "departure"
    board = payload.get(board_key) or {}
    departures = [
        d
        for d in _as_list(board.get(item_key))
        if isinstance(d, dict) and _within_minutes(d, minutes_ahead)
    ][:max_results]
    station_info = payload.get("stationinfo") or {}

    result: dict[str, Any] = {
        "stop_id": station_info.get("id") or station_id or station,
        "stop_name": stop_label or station_info.get("name") or payload.get("station") or station,
        "route_type": 0,
        "arrdep": arrdep,
        "lang": lang,
        "minutes_ahead": minutes_ahead,
        "departures": [_slim_departure(d, arrdep=arrdep) for d in departures],
    }
    with contextlib.suppress(OSError):
        cache_path.write_text(json.dumps(result), encoding="utf-8")
    return result
