"""public_transport_times smoke: URL building, composer render, station
validation, all with mocked iRail API."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from unittest.mock import patch

import pytest
from flask.testing import FlaskClient


def _load_server():
    spec = importlib.util.spec_from_file_location(
        "ptv_server",
        Path(__file__).resolve().parents[1] / "server.py",
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_liveboard_url_uses_irail_params() -> None:
    server = _load_server()
    url = server._build_url(
        {
            "station": "Gent-Sint-Pieters",
            "format": "json",
            "lang": "en",
            "arrdep": "departure",
            "alerts": "false",
        }
    )
    assert url.startswith("https://api.irail.be/liveboard/?")
    assert "station=Gent-Sint-Pieters" in url
    assert "format=json" in url
    assert "arrdep=departure" in url


def test_missing_station_returns_friendly_error() -> None:
    server = _load_server()
    out = server.fetch(
        {},
        {},
        ctx={"data_dir": "/tmp/test_pt_nope"},
    )
    assert "error" in out
    assert "station" in out["error"].lower()


_FAKE_PAYLOAD = json.dumps(
    {
        "station": "Gent-Sint-Pieters",
        "stationinfo": {
            "id": "BE.NMBS.008892007",
            "name": "Ghent-Saint-Pierre",
            "standardname": "Gent-Sint-Pieters",
        },
        "departures": {
            "number": 2,
            "departure": [
                {
                    "id": 0,
                    "delay": 120,
                    "station": "Antwerp-Central",
                    "time": 1780000000,
                    "vehicle": "BE.NMBS.IC3033",
                    "vehicleinfo": {"shortname": "IC3033"},
                    "platform": "4",
                    "platforminfo": {"name": "4", "normal": "1"},
                    "canceled": 0,
                    "left": 0,
                    "occupancy": {"name": "unknown"},
                },
                {
                    "id": 1,
                    "delay": 0,
                    "station": "Oostende",
                    "time": 1780007200,
                    "vehicle": "BE.NMBS.L782",
                    "vehicleinfo": {"shortname": "L782"},
                    "platform": "2",
                    "platforminfo": {"name": "2", "normal": "0"},
                    "canceled": 1,
                    "left": 0,
                    "occupancy": {"name": "low"},
                },
            ],
        },
    }
).encode()


class _FakeResp:
    def read(self) -> bytes:
        return _FAKE_PAYLOAD

    def __enter__(self):
        return self

    def __exit__(self, *a) -> bool:
        return False


def test_fetch_returns_slim_departures(tmp_path) -> None:
    """fetch() against a mocked iRail response, covering the happy path."""
    server = _load_server()
    with (
        patch("urllib.request.urlopen", return_value=_FakeResp()),
        patch("time.time", return_value=1780000000),
    ):
        out = server.fetch(
            {"station": "Gent-Sint-Pieters", "max_results": 5},
            {},
            ctx={"data_dir": str(tmp_path)},
        )
    assert "error" not in out
    assert out["stop_name"] == "Ghent-Saint-Pierre"
    assert out["stop_id"] == "BE.NMBS.008892007"
    assert out["lang"] == "en"
    assert out["minutes_ahead"] == 60
    assert len(out["departures"]) == 1
    assert out["departures"][0]["direction_name"] == "Antwerp-Central"
    assert out["departures"][0]["route_name"] == "IC3033"
    assert out["departures"][0]["delay_seconds"] == 120


@pytest.mark.parametrize("size", ["xs", "sm", "md", "lg"])
def test_irail_renders_error_state_when_station_missing(client: FlaskClient, size: str) -> None:
    """The composer's test render endpoint doesn't accept cell options,
    so station is empty, but the upstream error path should still produce
    a rendered shell rather than 500ing."""
    resp = client.get(f"/_test/render?plugin=public_transport_times&size={size}")
    assert resp.status_code == 200
    body = resp.get_data(as_text=True)
    assert 'data-plugin="public_transport_times"' in body
    # The plugin returns an error payload when no station is configured;
    # composer escapes the JSON onto data-data, so the literal "error"
    # key appears in the markup.
    assert "error" in body.lower()
