"""Central configuration, NOAA verified endpoints, SMTP presets, and helpers."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent.parent.parent
CONFIG_DIR = Path(__file__).resolve().parent
DOCS_DIR = BASE_DIR / "docs"
DOCS_DATA_DIR = DOCS_DIR / "data"
DATA_DIR = BASE_DIR / "data"
STATE_FILE = DATA_DIR / "state.json"

USER_AGENT = "US-Flood-Ecom-Monitor/1.0 (+https://github.com/public-open-source/us-flood-monitor)"

NOAA_ENDPOINTS = {
    "wpc_ero_base": "https://mapservices.weather.noaa.gov/vector/rest/services/hazards/wpc_precip_hazards/MapServer",
    "cpc_hazards_base": "https://mapservices.weather.noaa.gov/vector/rest/services/hazards/cpc_weather_hazards/MapServer",
    "sig_river_flood": "https://mapservices.weather.noaa.gov/vector/rest/services/outlooks/sig_riv_fld_outlk/MapServer/0/query",
    "wpc_qpf_7d": "https://mapservices.weather.noaa.gov/vector/rest/services/precip/wpc_qpf/MapServer/11/query",
    "nhc_current_storms": "https://www.nhc.noaa.gov/CurrentStorms.json",
    "nhc_mapserver_base": "https://mapservices.weather.noaa.gov/tropical/rest/services/tropical/NHC_tropical_weather/MapServer",
    "nhc_rss_at": "https://www.nhc.noaa.gov/index-at.xml",
    "nhc_rss_ep": "https://www.nhc.noaa.gov/index-ep.xml",
    "nws_alerts": "https://api.weather.gov/alerts/active",
    "wpc_disc_qpf": "https://www.wpc.ncep.noaa.gov/discussions/hpcdiscussions.php?disc=qpfpfd",
    "wpc_disc_ext": "https://www.wpc.ncep.noaa.gov/discussions/hpcdiscussions.php?disc=pmdepd",
}

NHC_LAYER_IDS = {
    "dev_7d": 3,
    "at_cone": [8, 34, 60, 86, 112],
    "at_track": [7, 33, 59, 85, 111],
    "ep_cone": [138, 164, 190, 216, 242],
    "ep_track": [137, 163, 189, 215, 241],
}

SMTP_PRESETS = {
    "qq": {"host": "smtp.qq.com", "port": 465, "use_ssl": True},
    "163": {"host": "smtp.163.com", "port": 465, "use_ssl": True},
    "gmail": {"host": "smtp.gmail.com", "port": 587, "use_ssl": False},
    "outlook": {"host": "smtp.office365.com", "port": 587, "use_ssl": False},
}

SIGNAL_THRESHOLDS = {
    "YELLOW": 30,
    "RED": 60,
}

REGION_LABELS_ZH = {
    "gulf_southeast": "墨西哥湾与东南飓风带",
    "northeast": "东北部超级人口带",
    "west_coast": "西海岸大气河流带",
    "midwest_river": "中西部与河流流域带",
    "other": "西部内陆都市圈",
}

EMAIL_COOLDOWN_HOURS = 24
DEFAULT_GEMINI_MODEL = "gemini-4-hydrogen"
REQUEST_TIMEOUT_SECONDS = 20
MAX_REQUEST_RETRIES = 3


def load_dotenv(path: Path | None = None) -> None:
    """Load simple KEY=VALUE pairs from .env without overriding existing env vars."""
    env_path = path or (BASE_DIR / ".env")
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def load_profile(path: Path | None = None) -> dict[str, Any]:
    """Load customizable business profile JSON."""
    profile_path = path or (CONFIG_DIR / "profile.json")
    return json.loads(profile_path.read_text(encoding="utf-8"))


def load_metros(path: Path | None = None) -> list[dict[str, Any]]:
    """Load the 45 US metros configuration list."""
    metros_path = path or (CONFIG_DIR / "metros.json")
    return json.loads(metros_path.read_text(encoding="utf-8"))
