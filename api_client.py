from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any
from urllib.parse import quote_plus
import xml.etree.ElementTree as ET

import requests

from cache import CacheManager
from config import POPULAR_LEAGUES


class APIError(Exception):
    """Umumiy API xatoligi."""


class APIKeyMissingError(APIError):
    """API kaliti ko'rsatilmagan holat."""


class APILimitError(APIError):
    """Kunlik API so'rov limiti tugagan holat."""


class NetworkError(APIError):
    """Internet aloqasi yoki tarmoq xatoligi."""


class FootballAPI:
    """API-Football v3 va kalitsiz ESPN futbol API bilan ishlovchi klass."""

    BASE_URL = "https://v3.football.api-sports.io"
    ESPN_SITE_URL = "https://site.api.espn.com/apis"
    ESPN_CORE_URL = "https://sports.core.api.espn.com/v2/sports/soccer"

    COUNTRY_PREFIXES: dict[str, str] = {
        "eng": "England",
        "esp": "Spain",
        "ita": "Italy",
        "ger": "Germany",
        "fra": "France",
        "ned": "Netherlands",
        "por": "Portugal",
        "tur": "Turkey",
        "rus": "Russia",
        "usa": "USA",
        "bra": "Brazil",
        "arg": "Argentina",
        "mex": "Mexico",
        "ksa": "Saudi Arabia",
        "jpn": "Japan",
        "kor": "South Korea",
        "chn": "China",
        "aus": "Australia",
        "sco": "Scotland",
        "bel": "Belgium",
        "sui": "Switzerland",
        "aut": "Austria",
        "gre": "Greece",
        "den": "Denmark",
        "nor": "Norway",
        "swe": "Sweden",
        "col": "Colombia",
        "chi": "Chile",
        "per": "Peru",
        "uru": "Uruguay",
        "uefa": "Europe",
        "fifa": "World",
        "concacaf": "North America",
        "conmebol": "South America",
        "afc": "Asia",
        "caf": "Africa",
        "club": "International",
    }

    def __init__(self, api_key: str, cache: CacheManager) -> None:
        self.api_key = api_key.strip()
        self.cache = cache
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": "Mozilla/5.0"})
        self._slug_by_id: dict[int, str] = {
            int(lg["id"]): str(lg["slug"])
            for lg in POPULAR_LEAGUES
            if lg.get("slug")
        }

    def set_api_key(self, api_key: str) -> None:
        self.api_key = api_key.strip()

    @property
    def is_keyless(self) -> bool:
        return not bool(self.api_key)

    def register_league_slug(self, league_id: int | str, slug: str) -> None:
        if slug:
            try:
                self._slug_by_id[int(league_id)] = slug
            except (TypeError, ValueError):
                pass

    def _resolve_slug(self, league_id: int, league_slug: str | None = None) -> str | None:
        if league_slug:
            return league_slug
        return self._slug_by_id.get(int(league_id))

    def _request(
        self,
        endpoint: str,
        params: dict[str, Any] | None,
        cache_key: str,
        ttl: int,
        force_refresh: bool = False,
    ) -> tuple[list[Any], bool]:
        if not force_refresh:
            cached = self.cache.get(cache_key, ttl)
            if cached is not None:
                return cached, True

        if not self.api_key:
            raise APIKeyMissingError("API key is missing")

        url = f"{self.BASE_URL}{endpoint}"
        headers = {"x-apisports-key": self.api_key}

        try:
            response = self.session.get(
                url, headers=headers, params=params, timeout=15
            )
        except requests.RequestException as exc:
            raise NetworkError(str(exc)) from exc

        if response.status_code == 429:
            raise APILimitError("Daily request limit reached")
        if response.status_code in (401, 403):
            raise APIError(f"HTTP {response.status_code}: Invalid API key")
        if response.status_code >= 400:
            raise APIError(f"HTTP {response.status_code}")

        try:
            payload = response.json()
        except ValueError as exc:
            raise APIError("Invalid JSON response") from exc

        errors = payload.get("errors")
        if errors:
            error_text = self._format_api_errors(errors)
            lowered = error_text.lower()
            if "limit" in lowered or "requests" in lowered:
                raise APILimitError(error_text)
            raise APIError(error_text)

        data = payload.get("response", [])
        if not isinstance(data, list):
            data = []

        self.cache.set(cache_key, data)
        return data, False

    def _espn_get(
        self,
        url: str,
        cache_key: str,
        ttl: int,
        params: dict[str, Any] | None = None,
        force_refresh: bool = False,
    ) -> tuple[dict[str, Any], bool]:
        if not force_refresh:
            cached = self.cache.get(cache_key, ttl)
            if isinstance(cached, dict):
                return cached, True

        try:
            response = self.session.get(url, params=params, timeout=15)
        except requests.RequestException as exc:
            raise NetworkError(str(exc)) from exc

        if response.status_code == 404:
            return {}, False
        if response.status_code >= 400:
            raise APIError(f"HTTP {response.status_code}")

        try:
            payload = response.json()
        except ValueError as exc:
            raise APIError("Invalid JSON response") from exc

        if isinstance(payload, dict):
            self.cache.set(cache_key, payload)
            return payload, False
        return {}, False

    @staticmethod
    def _format_api_errors(errors: Any) -> str:
        if isinstance(errors, dict):
            return "; ".join(f"{k}: {v}" for k, v in errors.items())
        if isinstance(errors, list):
            return "; ".join(str(item) for item in errors)
        return str(errors)

    # ---------- Public Endpoints ----------

    def get_leagues(self, force_refresh: bool = False) -> tuple[list[dict[str, Any]], bool]:
        """Barcha ligalarni yuklaydi (kesh: 24 soat)."""
        if self.is_keyless:
            return self._espn_get_leagues(force_refresh=force_refresh)

        raw, from_cache = self._request(
            "/leagues",
            params=None,
            cache_key="leagues_all",
            ttl=CacheManager.TTL_LEAGUES,
            force_refresh=force_refresh,
        )
        leagues: list[dict[str, Any]] = []
        for item in raw:
            league = item.get("league") or {}
            country = item.get("country") or {}
            seasons = item.get("seasons") or []
            leagues.append(
                {
                    "id": league.get("id", ""),
                    "name": league.get("name", ""),
                    "type": league.get("type", ""),
                    "country": country.get("name", ""),
                    "seasons": [s.get("year") for s in seasons if s.get("year")],
                }
            )
        return leagues, from_cache

    def get_standings(
        self,
        league_id: int,
        season: int,
        force_refresh: bool = False,
        league_slug: str | None = None,
    ) -> tuple[list[dict[str, Any]], bool]:
        """Liga turnir jadvalini yuklaydi (kesh: 6 soat)."""
        if self.is_keyless:
            slug = self._resolve_slug(league_id, league_slug)
            if not slug:
                return [], False
            return self._espn_get_standings(slug, season, force_refresh=force_refresh)

        raw, from_cache = self._request(
            "/standings",
            params={"league": league_id, "season": season},
            cache_key=f"standings_{league_id}_{season}",
            ttl=CacheManager.TTL_STANDINGS,
            force_refresh=force_refresh,
        )
        rows: list[dict[str, Any]] = []
        if not raw:
            return rows, from_cache

        league_obj = raw[0].get("league") or {}
        standings_groups = league_obj.get("standings") or []
        multi_group = len(standings_groups) > 1

        for group in standings_groups:
            for entry in group:
                team = entry.get("team") or {}
                stats = entry.get("all") or {}
                goals = stats.get("goals") or {}
                team_name = team.get("name", "-")
                if multi_group and entry.get("group"):
                    team_name = f"{team_name} ({entry['group']})"
                rows.append(
                    {
                        "rank": entry.get("rank", "-"),
                        "team": team_name,
                        "played": stats.get("played", 0),
                        "win": stats.get("win", 0),
                        "draw": stats.get("draw", 0),
                        "lose": stats.get("lose", 0),
                        "gf": goals.get("for", 0),
                        "ga": goals.get("against", 0),
                        "gd": entry.get("goalsDiff", 0),
                        "points": entry.get("points", 0),
                    }
                )
        return rows, from_cache

    def get_fixtures(
        self,
        league_id: int,
        season: int,
        force_refresh: bool = False,
        league_slug: str | None = None,
    ) -> tuple[list[dict[str, Any]], bool]:
        """Liga o'yinlarini yuklaydi (kesh: 1 soat)."""
        if self.is_keyless:
            slug = self._resolve_slug(league_id, league_slug)
            if not slug:
                return [], False
            return self._espn_get_fixtures(slug, force_refresh=force_refresh)

        raw, from_cache = self._request(
            "/fixtures",
            params={"league": league_id, "season": season},
            cache_key=f"fixtures_{league_id}_{season}",
            ttl=CacheManager.TTL_FIXTURES,
            force_refresh=force_refresh,
        )
        fixtures: list[dict[str, Any]] = []
        for item in raw:
            fixture = item.get("fixture") or {}
            status = (fixture.get("status") or {}).get("short", "-")
            teams = item.get("teams") or {}
            goals = item.get("goals") or {}
            home_name = (teams.get("home") or {}).get("name", "-")
            away_name = (teams.get("away") or {}).get("name", "-")
            h_goals = goals.get("home")
            a_goals = goals.get("away")
            score = (
                f"{h_goals} : {a_goals}"
                if h_goals is not None and a_goals is not None
                else "- : -"
            )
            iso_date = fixture.get("date", "")
            fixtures.append(
                {
                    "iso_date": iso_date,
                    "date": self._format_iso_date(iso_date),
                    "home": home_name,
                    "score": score,
                    "away": away_name,
                    "status": status,
                }
            )
        return fixtures, from_cache

    def get_teams(
        self,
        league_id: int,
        season: int,
        force_refresh: bool = False,
        league_slug: str | None = None,
    ) -> tuple[list[dict[str, Any]], bool]:
        """Liga jamoalarini yuklaydi (kesh: 24 soat)."""
        if self.is_keyless:
            slug = self._resolve_slug(league_id, league_slug)
            if not slug:
                return [], False
            return self._espn_get_teams(slug, force_refresh=force_refresh)

        raw, from_cache = self._request(
            "/teams",
            params={"league": league_id, "season": season},
            cache_key=f"teams_{league_id}_{season}",
            ttl=CacheManager.TTL_TEAMS,
            force_refresh=force_refresh,
        )
        teams: list[dict[str, Any]] = []
        for item in raw:
            team = item.get("team") or {}
            venue = item.get("venue") or {}
            teams.append(
                {
                    "id": team.get("id", ""),
                    "name": team.get("name", "-"),
                    "country": team.get("country") or "-",
                    "founded": team.get("founded") or "-",
                    "venue": venue.get("name") or "-",
                }
            )
        teams.sort(key=lambda t: str(t["name"]))
        return teams, from_cache

    def get_players(
        self,
        team_id: int,
        season: int,
        force_refresh: bool = False,
        league_id: int | None = None,
        league_slug: str | None = None,
    ) -> tuple[list[dict[str, Any]], bool]:
        """Jamoa futbolchilari tarkibini yuklaydi (kesh: 24 soat)."""
        if self.is_keyless:
            slug = league_slug or (
                self._resolve_slug(league_id, None) if league_id is not None else "eng.1"
            )
            if not slug:
                return [], False
            return self._espn_get_players(slug, team_id, force_refresh=force_refresh)

        raw, from_cache = self._request(
            "/players",
            params={"team": team_id, "season": season},
            cache_key=f"players_{team_id}_{season}",
            ttl=CacheManager.TTL_PLAYERS,
            force_refresh=force_refresh,
        )
        players: list[dict[str, Any]] = []
        for item in raw:
            player = item.get("player") or {}
            stats_list = item.get("statistics") or []
            stats = stats_list[0] if stats_list else {}
            games = stats.get("games") or {}
            goals = stats.get("goals") or {}
            number = games.get("number")
            apps = games.get("appearences")
            if apps is None:
                apps = games.get("appearances")
            total_goals = goals.get("total")
            players.append(
                {
                    "number": number if number is not None else "-",
                    "name": player.get("name") or "-",
                    "position": games.get("position") or "-",
                    "age": player.get("age") if player.get("age") is not None else "-",
                    "apps": apps if apps is not None else 0,
                    "goals": total_goals if total_goals is not None else 0,
                }
            )
        return players, from_cache

    # ---------- Keyless ESPN Fallbacks ----------

    def _espn_get_leagues(
        self, force_refresh: bool = False
    ) -> tuple[list[dict[str, Any]], bool]:
        leagues_by_slug: dict[str, dict[str, Any]] = {}
        for idx, lg in enumerate(POPULAR_LEAGUES):
            slug = str(lg.get("slug", ""))
            if slug:
                leagues_by_slug[slug] = {
                    "id": lg.get("id", 9000 + idx),
                    "slug": slug,
                    "name": lg["name"],
                    "country": lg["country"],
                    "type": lg.get("type", "League"),
                }

        sp_data, sp_cached = self._espn_get(
            f"{self.ESPN_SITE_URL}/site/v2/sports/soccer/scorepanel",
            cache_key="espn_scorepanel_leagues",
            ttl=CacheManager.TTL_LEAGUES,
            force_refresh=force_refresh,
        )
        for sc in sp_data.get("scores", []):
            for lg in sc.get("leagues", []):
                slug = str(lg.get("slug") or "").strip()
                if not slug:
                    continue
                lid = int(lg.get("id")) if str(lg.get("id", "")).isdigit() else abs(hash(slug)) % 100000
                if slug not in leagues_by_slug:
                    leagues_by_slug[slug] = {
                        "id": lid,
                        "slug": slug,
                        "name": lg.get("name") or self._humanize_slug(slug)[0],
                        "country": self._humanize_slug(slug)[1],
                        "type": "Cup" if lg.get("isTournament") else "League",
                    }

        core_data, core_cached = self._espn_get(
            f"{self.ESPN_CORE_URL}/leagues",
            params={"limit": 500},
            cache_key="espn_core_leagues",
            ttl=CacheManager.TTL_LEAGUES,
            force_refresh=force_refresh,
        )
        next_synthetic_id = 10000
        for item in core_data.get("items", []):
            ref = str(item.get("$ref") or "")
            if "/leagues/" not in ref:
                continue
            slug = ref.split("/leagues/")[1].split("?")[0].strip()
            if not slug or slug in leagues_by_slug:
                continue
            name, country, lg_type = self._humanize_slug(slug)
            leagues_by_slug[slug] = {
                "id": next_synthetic_id,
                "slug": slug,
                "name": name,
                "country": country,
                "type": lg_type,
            }
            next_synthetic_id += 1

        leagues = list(leagues_by_slug.values())
        for lg in leagues:
            self.register_league_slug(lg["id"], lg["slug"])

        return leagues, (sp_cached and core_cached)

    def _humanize_slug(self, slug: str) -> tuple[str, str, str]:
        parts = slug.split(".")
        prefix = parts[0].lower()
        country = self.COUNTRY_PREFIXES.get(prefix, prefix.upper())
        rest = " ".join(parts[1:]) if len(parts) > 1 else slug
        rest_clean = rest.replace("_", " ").strip()
        if rest_clean.isdigit():
            name = f"{country} Division {rest_clean}"
        else:
            name = f"{country} {rest_clean.title()}".strip()
        lg_type = "Cup" if any(k in slug.lower() for k in ("cup", "copa", "champions", "europa", "world", "euro", "trophy")) else "League"
        return name, country, lg_type

    def _espn_get_standings(
        self, slug: str, season: int, force_refresh: bool = False
    ) -> tuple[list[dict[str, Any]], bool]:
        url = f"{self.ESPN_SITE_URL}/v2/sports/soccer/{slug}/standings"
        payload, from_cache = self._espn_get(
            url,
            params={"season": season},
            cache_key=f"espn_standings_{slug}_{season}",
            ttl=CacheManager.TTL_STANDINGS,
            force_refresh=force_refresh,
        )
        children = payload.get("children") or []
        if not children:
            payload, from_cache = self._espn_get(
                url,
                params=None,
                cache_key=f"espn_standings_{slug}_current",
                ttl=CacheManager.TTL_STANDINGS,
                force_refresh=force_refresh,
            )
            children = payload.get("children") or []

        rows: list[dict[str, Any]] = []
        multi_group = len(children) > 1
        for group in children:
            group_name = group.get("name") or ""
            entries = (group.get("standings") or {}).get("entries") or []
            for idx, entry in enumerate(entries, start=1):
                team_name = (entry.get("team") or {}).get("displayName", "-")
                if multi_group and group_name:
                    team_name = f"{team_name} ({group_name})"
                stats_map = {
                    str(s.get("name")): s.get("value", 0)
                    for s in (entry.get("stats") or [])
                    if s.get("name")
                }
                rank_val = stats_map.get("rank")
                rows.append(
                    {
                        "rank": int(rank_val) if rank_val else idx,
                        "team": team_name,
                        "played": int(stats_map.get("gamesPlayed", 0)),
                        "win": int(stats_map.get("wins", 0)),
                        "draw": int(stats_map.get("ties", 0)),
                        "lose": int(stats_map.get("losses", 0)),
                        "gf": int(stats_map.get("pointsFor", 0)),
                        "ga": int(stats_map.get("pointsAgainst", 0)),
                        "gd": int(stats_map.get("pointDifferential", 0)),
                        "points": int(stats_map.get("points", 0)),
                    }
                )
        rows.sort(key=lambda r: (r["rank"], -r["points"], -r["gd"]))
        return rows, from_cache

    def _espn_get_fixtures(
        self, slug: str, force_refresh: bool = False
    ) -> tuple[list[dict[str, Any]], bool]:
        base_url = f"{self.ESPN_SITE_URL}/site/v2/sports/soccer/{slug}/scoreboard"
        payload, from_cache = self._espn_get(
            base_url,
            cache_key=f"espn_scoreboard_{slug}",
            ttl=CacheManager.TTL_FIXTURES,
            force_refresh=force_refresh,
        )
        events_by_id: dict[str, dict[str, Any]] = {}
        for ev in payload.get("events", []):
            ev_id = str(ev.get("id") or ev.get("date", ""))
            events_by_id[ev_id] = ev

        leagues_info = payload.get("leagues") or []
        calendar = leagues_info[0].get("calendar", []) if leagues_info else []
        if calendar:
            today_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
            past_dates = sorted({d[:10] for d in calendar if d[:10] <= today_str})[-3:]
            next_dates = sorted({d[:10] for d in calendar if d[:10] > today_str})[:2]
            for date_iso in past_dates + next_dates:
                ymd = date_iso.replace("-", "")
                day_payload, _ = self._espn_get(
                    base_url,
                    params={"dates": ymd},
                    cache_key=f"espn_scoreboard_{slug}_{ymd}",
                    ttl=CacheManager.TTL_FIXTURES,
                    force_refresh=force_refresh,
                )
                for ev in day_payload.get("events", []):
                    ev_id = str(ev.get("id") or ev.get("date", ""))
                    events_by_id[ev_id] = ev

        fixtures: list[dict[str, Any]] = []
        for ev in events_by_id.values():
            comps = ev.get("competitions") or []
            if not comps:
                continue
            comp = comps[0]
            status_type = (comp.get("status") or {}).get("type") or {}
            state = status_type.get("state", "")
            short_status = self._map_espn_status(state, status_type.get("name", ""))

            home_name, away_name = "-", "-"
            home_score, away_score = None, None
            for competitor in comp.get("competitors") or []:
                team_name = (competitor.get("team") or {}).get("displayName", "-")
                raw_score = competitor.get("score")
                if competitor.get("homeAway") == "home":
                    home_name = team_name
                    home_score = raw_score
                else:
                    away_name = team_name
                    away_score = raw_score

            if state == "pre" or home_score is None or away_score is None:
                score = "- : -"
            else:
                score = f"{home_score} : {away_score}"

            iso_date = ev.get("date", "")
            fixtures.append(
                {
                    "iso_date": iso_date,
                    "date": self._format_iso_date(iso_date),
                    "home": home_name,
                    "score": score,
                    "away": away_name,
                    "status": short_status,
                }
            )
        return fixtures, from_cache

    @staticmethod
    def _map_espn_status(state: str, name: str) -> str:
        upper = name.upper()
        if "FULL_TIME" in upper or state == "post":
            return "FT"
        if "HALFTIME" in upper:
            return "HT"
        if "FIRST_HALF" in upper:
            return "1H"
        if "SECOND_HALF" in upper:
            return "2H"
        if state == "in":
            return "LIVE"
        if "POSTPONED" in upper:
            return "PST"
        if "CANCELED" in upper or "CANCELLED" in upper:
            return "CANC"
        return "NS"

    def _espn_get_teams(
        self, slug: str, force_refresh: bool = False
    ) -> tuple[list[dict[str, Any]], bool]:
        url = f"{self.ESPN_SITE_URL}/site/v2/sports/soccer/{slug}/teams"
        payload, from_cache = self._espn_get(
            url,
            cache_key=f"espn_teams_{slug}",
            ttl=CacheManager.TTL_TEAMS,
            force_refresh=force_refresh,
        )
        teams: list[dict[str, Any]] = []
        sports = payload.get("sports") or []
        leagues = sports[0].get("leagues", []) if sports else []
        league_country = self._humanize_slug(slug)[1]
        raw_teams = leagues[0].get("teams", []) if leagues else []

        for entry in raw_teams:
            team = entry.get("team") or {}
            teams.append(
                {
                    "id": team.get("id", ""),
                    "name": team.get("displayName") or team.get("name") or "-",
                    "country": league_country,
                    "founded": team.get("abbreviation") or "-",
                    "venue": team.get("location") or team.get("shortDisplayName") or "-",
                }
            )
        teams.sort(key=lambda t: str(t["name"]))
        return teams, from_cache

    def _espn_get_players(
        self, slug: str, team_id: int, force_refresh: bool = False
    ) -> tuple[list[dict[str, Any]], bool]:
        url = f"{self.ESPN_SITE_URL}/site/v2/sports/soccer/{slug}/teams/{team_id}/roster"
        payload, from_cache = self._espn_get(
            url,
            cache_key=f"espn_roster_{slug}_{team_id}",
            ttl=CacheManager.TTL_PLAYERS,
            force_refresh=force_refresh,
        )
        players: list[dict[str, Any]] = []
        for athlete in payload.get("athletes") or []:
            pos = (athlete.get("position") or {}).get("displayName") or "-"
            cats = ((athlete.get("statistics") or {}).get("splits") or {}).get("categories") or []
            stats_map = {
                str(s.get("name")): s.get("value", 0)
                for cat in cats
                for s in (cat.get("stats") or [])
                if s.get("name")
            }
            apps = int(stats_map.get("appearances", 0) or 0)
            goals = int(stats_map.get("totalGoals", 0) or 0)
            jersey = athlete.get("jersey")
            age = athlete.get("age")
            players.append(
                {
                    "number": jersey if jersey else "-",
                    "name": athlete.get("displayName") or "-",
                    "position": pos,
                    "age": age if age is not None else "-",
                    "apps": apps,
                    "goals": goals,
                }
            )
        return players, from_cache

    @staticmethod
    def _format_iso_date(iso_str: str) -> str:
        if not iso_str:
            return "-"
        try:
            dt = datetime.fromisoformat(iso_str.replace("Z", "+00:00"))
            return dt.astimezone().strftime("%Y-%m-%d %H:%M")
        except ValueError:
            return iso_str[:16].replace("T", " ")


class NewsAPI:
    """Google News RSS orqali kalitsiz futbol yangiliklarini yuklovchi klass."""

    RSS_PARAMS: dict[str, tuple[str, str, str, str]] = {
        "uz": ("futbol", "uz", "UZ", "UZ:uz"),
        "ru": ("футбол", "ru", "RU", "RU:ru"),
        "en": ("football OR soccer -NFL", "en-GB", "GB", "GB:en"),
    }

    def __init__(self) -> None:
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": "Mozilla/5.0"})

    def get_news(self, lang: str = "uz", limit: int = 60) -> list[dict[str, str]]:
        """Tanlangan tildagi futbol yangiliklarini RSS orqali oladi."""
        query, hl, gl, ceid = self.RSS_PARAMS.get(lang, self.RSS_PARAMS["uz"])
        url = (
            f"https://news.google.com/rss/search"
            f"?q={quote_plus(query)}&hl={hl}&gl={gl}&ceid={ceid}"
        )

        try:
            response = self.session.get(url, timeout=15)
            response.raise_for_status()
        except requests.RequestException as exc:
            raise NetworkError(str(exc)) from exc

        try:
            root = ET.fromstring(response.content)
        except ET.ParseError as exc:
            raise APIError(f"RSS parse error: {exc}") from exc

        articles: list[dict[str, str]] = []
        for item in root.findall("./channel/item")[:limit]:
            raw_title = (item.findtext("title") or "").strip()
            link = (item.findtext("link") or "").strip()
            pub_date = (item.findtext("pubDate") or "").strip()
            source = (item.findtext("source") or "").strip()

            title = raw_title
            if source and raw_title.endswith(f" - {source}"):
                title = raw_title[: -len(f" - {source}")].strip()
            elif not source and " - " in raw_title:
                parts = raw_title.rsplit(" - ", 1)
                title, source = parts[0].strip(), parts[1].strip()

            articles.append(
                {
                    "date": self._format_pub_date(pub_date),
                    "title": title or raw_title,
                    "source": source or "-",
                    "link": link,
                }
            )
        return articles

    @staticmethod
    def _format_pub_date(pub_date: str) -> str:
        if not pub_date:
            return "-"
        try:
            dt = parsedate_to_datetime(pub_date)
            return dt.astimezone().strftime("%Y-%m-%d %H:%M")
        except (TypeError, ValueError):
            return pub_date[:22]
