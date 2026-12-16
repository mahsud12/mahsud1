import json
from pathlib import Path
from typing import Any

from config import SUPPORTED_LANGUAGES, TRANSLATIONS_DIR


class Translator:
    """Ilova matnlarini tanlangan tilda boshqaruvchi klass."""

    def __init__(
        self,
        lang: str = "uz",
        translations_dir: Path = TRANSLATIONS_DIR,
    ) -> None:
        self.translations_dir = Path(translations_dir)
        self._translations: dict[str, dict[str, str]] = {}
        self.current_lang = lang if lang in SUPPORTED_LANGUAGES else "uz"
        self._load_all()

    def _load_all(self) -> None:
        for code in SUPPORTED_LANGUAGES:
            file_path = self.translations_dir / f"{code}.json"
            if file_path.exists():
                try:
                    with file_path.open("r", encoding="utf-8") as f:
                        data = json.load(f)
                    if isinstance(data, dict):
                        self._translations[code] = {
                            str(k): str(v) for k, v in data.items()
                        }
                except (OSError, json.JSONDecodeError):
                    self._translations[code] = {}
            else:
                self._translations[code] = {}

    def set_language(self, lang: str) -> None:
        if lang in SUPPORTED_LANGUAGES:
            self.current_lang = lang

    def t(self, key: str, **kwargs: Any) -> str:
        """Kalit bo'yicha tarjimani qaytaradi."""
        lang_map = self._translations.get(self.current_lang, {})
        fallback_map = self._translations.get("uz", {})
        text = lang_map.get(key) or fallback_map.get(key) or key
        if kwargs:
            try:
                return text.format(**kwargs)
            except (KeyError, ValueError):
                return text
        return text
