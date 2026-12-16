import hashlib
import json
import threading
import time
from pathlib import Path
from typing import Any

from config import CACHE_DIR


class CacheManager:
    """API so'rovlarini diskda keshlovchi klass (TTL bilan)."""

    TTL_LEAGUES = 24 * 60 * 60   # 24 soat
    TTL_STANDINGS = 6 * 60 * 60  # 6 soat
    TTL_FIXTURES = 1 * 60 * 60   # 1 soat
    TTL_TEAMS = 24 * 60 * 60     # 24 soat
    TTL_PLAYERS = 24 * 60 * 60   # 24 soat

    def __init__(self, cache_dir: Path = CACHE_DIR) -> None:
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()

    def _path_for_key(self, key: str) -> Path:
        safe_prefix = "".join(
            ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in key
        )[:48]
        digest = hashlib.sha256(key.encode("utf-8")).hexdigest()[:16]
        return self.cache_dir / f"{safe_prefix}_{digest}.json"

    def get(self, key: str, ttl_seconds: int) -> Any | None:
        """Kesh muddati tugamagan bo'lsa saqlangan ma'lumotni qaytaradi."""
        path = self._path_for_key(key)
        with self._lock:
            if not path.exists():
                return None
            try:
                with path.open("r", encoding="utf-8") as f:
                    payload = json.load(f)
                timestamp = float(payload.get("timestamp", 0))
                if time.time() - timestamp > ttl_seconds:
                    return None
                return payload.get("data")
            except (OSError, ValueError, TypeError, json.JSONDecodeError):
                return None

    def set(self, key: str, data: Any) -> None:
        """Ma'lumotni vaqt belgisi bilan diskka yozadi."""
        path = self._path_for_key(key)
        payload = {
            "key": key,
            "timestamp": time.time(),
            "data": data,
        }
        with self._lock:
            self.cache_dir.mkdir(parents=True, exist_ok=True)
            with path.open("w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=False)

    def clear(self) -> int:
        """Barcha kesh fayllarini o'chiradi va o'chirilgan fayllar sonini qaytaradi."""
        removed = 0
        with self._lock:
            if not self.cache_dir.exists():
                return 0
            for file_path in self.cache_dir.glob("*.json"):
                try:
                    file_path.unlink()
                    removed += 1
                except OSError:
                    pass
        return removed
