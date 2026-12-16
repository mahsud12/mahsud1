import json
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent
CONFIG_PATH = BASE_DIR / "config.json"
CACHE_DIR = BASE_DIR / "cache"
TRANSLATIONS_DIR = BASE_DIR / "translations"

SUPPORTED_LANGUAGES = ("uz", "ru", "en")

DEFAULT_CONFIG: dict[str, Any] = {
    "api_key": "",
    "language": "uz",
}

POPULAR_LEAGUES: list[dict[str, Any]] = [
    {"id": 39, "slug": "eng.1", "name": "Premier League", "country": "England", "type": "League"},
    {"id": 140, "slug": "esp.1", "name": "La Liga", "country": "Spain", "type": "League"},
    {"id": 135, "slug": "ita.1", "name": "Serie A", "country": "Italy", "type": "League"},
    {"id": 78, "slug": "ger.1", "name": "Bundesliga", "country": "Germany", "type": "League"},
    {"id": 61, "slug": "fra.1", "name": "Ligue 1", "country": "France", "type": "League"},
    {"id": 2, "slug": "uefa.champions", "name": "UEFA Champions League", "country": "Europe", "type": "Cup"},
    {"id": 3, "slug": "uefa.europa", "name": "UEFA Europa League", "country": "Europe", "type": "Cup"},
    {"id": 88, "slug": "ned.1", "name": "Eredivisie", "country": "Netherlands", "type": "League"},
    {"id": 94, "slug": "por.1", "name": "Primeira Liga", "country": "Portugal", "type": "League"},
    {"id": 203, "slug": "tur.1", "name": "Süper Lig", "country": "Turkey", "type": "League"},
    {"id": 253, "slug": "usa.1", "name": "MLS", "country": "USA", "type": "League"},
    {"id": 71, "slug": "bra.1", "name": "Brasileirão", "country": "Brazil", "type": "League"},
    {"id": 307, "slug": "ksa.1", "name": "Saudi Pro League", "country": "Saudi Arabia", "type": "League"},
]

DEFAULT_SEASONS: list[str] = ["2026", "2025", "2024", "2023", "2022", "2021", "2020"]


class ConfigManager:
    """Dastur sozlamalarini config.json faylidan o'qiydi va saqlaydi."""

    def __init__(self, config_path: Path = CONFIG_PATH) -> None:
        self.config_path = config_path
        self.data: dict[str, Any] = dict(DEFAULT_CONFIG)
        self.load()

    def load(self) -> dict[str, Any]:
        if self.config_path.exists():
            try:
                with self.config_path.open("r", encoding="utf-8") as f:
                    loaded = json.load(f)
                if isinstance(loaded, dict):
                    self.data.update(loaded)
            except (OSError, json.JSONDecodeError):
                self.data = dict(DEFAULT_CONFIG)
        else:
            self.save()

        if self.data.get("language") not in SUPPORTED_LANGUAGES:
            self.data["language"] = DEFAULT_CONFIG["language"]
        if not isinstance(self.data.get("api_key"), str):
            self.data["api_key"] = ""
        return self.data

    def save(self) -> None:
        self.config_path.parent.mkdir(parents=True, exist_ok=True)
        with self.config_path.open("w", encoding="utf-8") as f:
            json.dump(self.data, f, ensure_ascii=False, indent=2)

    @property
    def api_key(self) -> str:
        return str(self.data.get("api_key", "")).strip()

    @api_key.setter
    def api_key(self, value: str) -> None:
        self.data["api_key"] = value.strip()
        self.save()

    @property
    def language(self) -> str:
        lang = str(self.data.get("language", "uz"))
        return lang if lang in SUPPORTED_LANGUAGES else "uz"

    @language.setter
    def language(self, value: str) -> None:
        if value in SUPPORTED_LANGUAGES:
            self.data["language"] = value
            self.save()
