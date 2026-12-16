import queue
import threading
import tkinter as tk
from tkinter import ttk
from typing import Any, Callable
import webbrowser

from api_client import (
    APIError,
    APIKeyMissingError,
    APILimitError,
    FootballAPI,
    NetworkError,
    NewsAPI,
)
from cache import CacheManager
from config import (
    DEFAULT_SEASONS,
    POPULAR_LEAGUES,
    SUPPORTED_LANGUAGES,
    ConfigManager,
)
from i18n import Translator


class App:
    """'Futbol ma'lumotlari' Tkinter ilovasining asosiy klassi."""

    UPCOMING_STATUSES = {
        "TBD", "NS", "1H", "HT", "2H", "ET", "BT", "P", "SUSP", "INT", "LIVE"
    }

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.config = ConfigManager()
        self.cache = CacheManager()
        self.i18n = Translator(self.config.language)
        self.football_api = FootballAPI(self.config.api_key, self.cache)
        self.news_api = NewsAPI()

        self.leagues_catalog: list[dict[str, Any]] = list(POPULAR_LEAGUES)
        self.all_leagues: list[dict[str, Any]] = []
        self.fixtures_data: list[dict[str, Any]] = []
        self.teams_by_iid: dict[str, dict[str, Any]] = {}
        self.news_links_by_iid: dict[str, str] = {}
        self.leagues_by_iid: dict[str, dict[str, Any]] = {}
        self.selected_team_name: str | None = None
        self._last_loaded_team_key: tuple[int, int] | None = None
        self._loaded_keys: dict[str, tuple[int, int] | bool] = {}
        self._ui_queue: queue.Queue[Callable[[], None]] = queue.Queue()

        self.selected_league_label = tk.StringVar()
        self.selected_season = tk.StringVar(value=DEFAULT_SEASONS[0])
        self.fixtures_filter = tk.StringVar()
        self.league_search_var = tk.StringVar()
        self.status_var = tk.StringVar()
        self.lang_info_var = tk.StringVar()

        self._configure_window()
        self._configure_styles()
        self._build_ui()
        self._apply_translations()
        self.root.after(50, self._process_ui_queue)
        self._load_initial_data()

    def _configure_window(self) -> None:
        self.root.title(self.i18n.t("app_title"))
        self.root.geometry("1040x660")
        self.root.minsize(900, 560)
        self.root.configure(bg="#f1f5f9")

    def _configure_styles(self) -> None:
        style = ttk.Style(self.root)
        if "clam" in style.theme_names():
            style.theme_use("clam")

        style.configure("TFrame", background="#f1f5f9")
        style.configure("TLabel", background="#f1f5f9", foreground="#1e293b", font=("Segoe UI", 10))
        style.configure("Hint.TLabel", background="#f1f5f9", foreground="#64748b", font=("Segoe UI", 9, "italic"))
        style.configure("Section.TLabel", background="#f1f5f9", foreground="#0f172a", font=("Segoe UI", 10, "bold"))
        style.configure("TButton", font=("Segoe UI", 9, "bold"), padding=(10, 4))
        style.configure("Accent.TButton", background="#2563eb", foreground="#ffffff", font=("Segoe UI", 9, "bold"), padding=(12, 4))
        style.map("Accent.TButton", background=[("active", "#1d4ed8")])

        style.configure("TNotebook", background="#f1f5f9", borderwidth=0)
        style.configure("TNotebook.Tab", padding=(14, 7), font=("Segoe UI", 10, "bold"))
        style.map(
            "TNotebook.Tab",
            background=[("selected", "#ffffff"), ("!selected", "#e2e8f0")],
            foreground=[("selected", "#1d4ed8"), ("!selected", "#334155")],
        )

        style.configure(
            "Treeview",
            background="#ffffff",
            fieldbackground="#ffffff",
            foreground="#0f172a",
            rowheight=26,
            font=("Segoe UI", 9),
        )
        style.configure(
            "Treeview.Heading",
            background="#e2e8f0",
            foreground="#0f172a",
            font=("Segoe UI", 9, "bold"),
            relief="flat",
        )
        style.map(
            "Treeview",
            background=[("selected", "#2563eb")],
            foreground=[("selected", "#ffffff")],
        )

    def _build_ui(self) -> None:
        self._build_header()

        self.notebook = ttk.Notebook(self.root)
        self.notebook.pack(fill="both", expand=True, padx=12, pady=(4, 6))

        self.tab_standings = ttk.Frame(self.notebook, padding=10)
        self.tab_fixtures = ttk.Frame(self.notebook, padding=10)
        self.tab_teams = ttk.Frame(self.notebook, padding=10)
        self.tab_news = ttk.Frame(self.notebook, padding=10)
        self.tab_leagues = ttk.Frame(self.notebook, padding=10)

        self.notebook.add(self.tab_standings, text="")
        self.notebook.add(self.tab_fixtures, text="")
        self.notebook.add(self.tab_teams, text="")
        self.notebook.add(self.tab_news, text="")
        self.notebook.add(self.tab_leagues, text="")
        self.notebook.bind("<<NotebookTabChanged>>", self._on_tab_changed)

        self._build_standings_tab()
        self._build_fixtures_tab()
        self._build_teams_tab()
        self._build_news_tab()
        self._build_leagues_tab()
        self._build_status_bar()

        self._sync_league_combos()

    def _build_header(self) -> None:
        header = tk.Frame(self.root, bg="#0f172a", height=54)
        header.pack(fill="x")
        header.pack_propagate(False)

        self.header_title_lbl = tk.Label(
            header,
            text="",
            bg="#0f172a",
            fg="#ffffff",
            font=("Segoe UI", 15, "bold"),
        )
        self.header_title_lbl.pack(side="left", padx=16)

        right_box = tk.Frame(header, bg="#0f172a")
        right_box.pack(side="right", padx=14)

        self.lang_buttons: dict[str, tk.Button] = {}
        for idx, code in enumerate(SUPPORTED_LANGUAGES):
            btn = tk.Button(
                right_box,
                text=code.upper(),
                command=lambda c=code: self.change_language(c),
                font=("Segoe UI", 9, "bold"),
                relief="flat",
                bd=0,
                padx=10,
                pady=4,
                cursor="hand2",
            )
            btn.pack(side="left", padx=(0 if idx == 0 else 4, 0))
            self.lang_buttons[code] = btn

        self.api_key_btn = tk.Button(
            right_box,
            text="",
            command=self._open_api_key_dialog,
            bg="#334155",
            fg="#e2e8f0",
            activebackground="#475569",
            activeforeground="#ffffff",
            font=("Segoe UI", 9, "bold"),
            relief="flat",
            bd=0,
            padx=10,
            pady=4,
            cursor="hand2",
        )
        self.api_key_btn.pack(side="left", padx=(14, 0))

    def _create_treeview(
        self,
        parent: tk.Widget,
        columns: list[tuple[str, int, str, bool]],
    ) -> ttk.Treeview:
        container = ttk.Frame(parent)
        container.pack(fill="both", expand=True)

        col_ids = [c[0] for c in columns]
        tree = ttk.Treeview(
            container,
            columns=col_ids,
            show="headings",
            selectmode="browse",
        )
        vsb = ttk.Scrollbar(container, orient="vertical", command=tree.yview)
        hsb = ttk.Scrollbar(container, orient="horizontal", command=tree.xview)
        tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)

        tree.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        hsb.grid(row=1, column=0, sticky="ew")
        container.rowconfigure(0, weight=1)
        container.columnconfigure(0, weight=1)

        for col_id, width, anchor, stretch in columns:
            tree.column(col_id, width=width, minwidth=min(width, 40), anchor=anchor, stretch=stretch)

        tree.tag_configure("evenrow", background="#ffffff")
        tree.tag_configure("oddrow", background="#f1f5f9")
        return tree

    def _build_standings_tab(self) -> None:
        bar = ttk.Frame(self.tab_standings)
        bar.pack(fill="x", pady=(0, 8))

        self.st_league_lbl = ttk.Label(bar)
        self.st_league_lbl.pack(side="left", padx=(0, 6))
        self.st_league_combo = ttk.Combobox(
            bar, textvariable=self.selected_league_label, state="readonly", width=34
        )
        self.st_league_combo.pack(side="left", padx=(0, 14))
        self.st_league_combo.bind("<<ComboboxSelected>>", self._on_filter_changed)

        self.st_season_lbl = ttk.Label(bar)
        self.st_season_lbl.pack(side="left", padx=(0, 6))
        self.st_season_combo = ttk.Combobox(
            bar, textvariable=self.selected_season, values=DEFAULT_SEASONS, state="readonly", width=8
        )
        self.st_season_combo.pack(side="left", padx=(0, 14))
        self.st_season_combo.bind("<<ComboboxSelected>>", self._on_filter_changed)

        self.st_refresh_btn = ttk.Button(
            bar, style="Accent.TButton", command=lambda: self.load_standings(force=True)
        )
        self.st_refresh_btn.pack(side="left")

        self.standings_tree = self._create_treeview(
            self.tab_standings,
            [
                ("rank", 45, "center", False),
                ("team", 280, "w", True),
                ("played", 55, "center", False),
                ("win", 55, "center", False),
                ("draw", 55, "center", False),
                ("loss", 55, "center", False),
                ("gf", 60, "center", False),
                ("ga", 60, "center", False),
                ("gd", 60, "center", False),
                ("points", 75, "center", False),
            ],
        )

    def _build_fixtures_tab(self) -> None:
        bar = ttk.Frame(self.tab_fixtures)
        bar.pack(fill="x", pady=(0, 8))

        self.fx_league_lbl = ttk.Label(bar)
        self.fx_league_lbl.pack(side="left", padx=(0, 6))
        self.fx_league_combo = ttk.Combobox(
            bar, textvariable=self.selected_league_label, state="readonly", width=30
        )
        self.fx_league_combo.pack(side="left", padx=(0, 12))
        self.fx_league_combo.bind("<<ComboboxSelected>>", self._on_filter_changed)

        self.fx_season_lbl = ttk.Label(bar)
        self.fx_season_lbl.pack(side="left", padx=(0, 6))
        self.fx_season_combo = ttk.Combobox(
            bar, textvariable=self.selected_season, values=DEFAULT_SEASONS, state="readonly", width=8
        )
        self.fx_season_combo.pack(side="left", padx=(0, 12))
        self.fx_season_combo.bind("<<ComboboxSelected>>", self._on_filter_changed)

        self.fx_filter_lbl = ttk.Label(bar)
        self.fx_filter_lbl.pack(side="left", padx=(0, 6))
        self.fx_filter_combo = ttk.Combobox(
            bar, textvariable=self.fixtures_filter, state="readonly", width=14
        )
        self.fx_filter_combo.pack(side="left", padx=(0, 12))
        self.fx_filter_combo.bind("<<ComboboxSelected>>", lambda _e: self._render_fixtures())

        self.fx_refresh_btn = ttk.Button(
            bar, style="Accent.TButton", command=lambda: self.load_fixtures(force=True)
        )
        self.fx_refresh_btn.pack(side="left")

        self.fixtures_tree = self._create_treeview(
            self.tab_fixtures,
            [
                ("date", 145, "center", False),
                ("home", 260, "e", True),
                ("score", 85, "center", False),
                ("away", 260, "w", True),
                ("status", 75, "center", False),
            ],
        )

    def _build_teams_tab(self) -> None:
        bar = ttk.Frame(self.tab_teams)
        bar.pack(fill="x", pady=(0, 8))

        self.tm_league_lbl = ttk.Label(bar)
        self.tm_league_lbl.pack(side="left", padx=(0, 6))
        self.tm_league_combo = ttk.Combobox(
            bar, textvariable=self.selected_league_label, state="readonly", width=34
        )
        self.tm_league_combo.pack(side="left", padx=(0, 14))
        self.tm_league_combo.bind("<<ComboboxSelected>>", self._on_filter_changed)

        self.tm_season_lbl = ttk.Label(bar)
        self.tm_season_lbl.pack(side="left", padx=(0, 6))
        self.tm_season_combo = ttk.Combobox(
            bar, textvariable=self.selected_season, values=DEFAULT_SEASONS, state="readonly", width=8
        )
        self.tm_season_combo.pack(side="left", padx=(0, 14))
        self.tm_season_combo.bind("<<ComboboxSelected>>", self._on_filter_changed)

        self.tm_refresh_btn = ttk.Button(
            bar, style="Accent.TButton", command=lambda: self.load_teams(force=True)
        )
        self.tm_refresh_btn.pack(side="left")

        paned = ttk.PanedWindow(self.tab_teams, orient="horizontal")
        paned.pack(fill="both", expand=True)

        left_pane = ttk.Frame(paned, padding=(0, 0, 6, 0))
        right_pane = ttk.Frame(paned, padding=(6, 0, 0, 0))
        paned.add(left_pane, weight=2)
        paned.add(right_pane, weight=3)

        self.teams_list_lbl = ttk.Label(left_pane, style="Section.TLabel")
        self.teams_list_lbl.pack(anchor="w", pady=(0, 4))

        self.teams_tree = self._create_treeview(
            left_pane,
            [
                ("team", 180, "w", True),
                ("country", 95, "w", False),
                ("founded", 65, "center", False),
                ("venue", 150, "w", True),
            ],
        )
        self.teams_tree.bind("<<TreeviewSelect>>", self._on_team_selected)

        self.squad_title_lbl = ttk.Label(right_pane, style="Section.TLabel")
        self.squad_title_lbl.pack(anchor="w", pady=(0, 4))

        self.players_tree = self._create_treeview(
            right_pane,
            [
                ("number", 45, "center", False),
                ("player", 210, "w", True),
                ("position", 105, "center", False),
                ("age", 55, "center", False),
                ("apps", 60, "center", False),
                ("goals", 60, "center", False),
            ],
        )

    def _build_news_tab(self) -> None:
        bar = ttk.Frame(self.tab_news)
        bar.pack(fill="x", pady=(0, 8))

        self.news_refresh_btn = ttk.Button(
            bar, style="Accent.TButton", command=self.load_news
        )
        self.news_refresh_btn.pack(side="left")

        self.news_hint_lbl = ttk.Label(bar, style="Hint.TLabel")
        self.news_hint_lbl.pack(side="left", padx=14)

        self.news_tree = self._create_treeview(
            self.tab_news,
            [
                ("date", 140, "center", False),
                ("title", 590, "w", True),
                ("source", 190, "w", False),
            ],
        )
        self.news_tree.bind("<Double-1>", self._on_news_double_click)

    def _build_leagues_tab(self) -> None:
        bar = ttk.Frame(self.tab_leagues)
        bar.pack(fill="x", pady=(0, 8))

        self.lg_search_lbl = ttk.Label(bar)
        self.lg_search_lbl.pack(side="left", padx=(0, 6))

        search_entry = ttk.Entry(bar, textvariable=self.league_search_var, width=32)
        search_entry.pack(side="left", padx=(0, 12))
        self.league_search_var.trace_add("write", lambda *_args: self._render_leagues())

        self.lg_refresh_btn = ttk.Button(
            bar, style="Accent.TButton", command=lambda: self.load_leagues(force=True)
        )
        self.lg_refresh_btn.pack(side="left")

        self.leagues_hint_lbl = ttk.Label(bar, style="Hint.TLabel")
        self.leagues_hint_lbl.pack(side="left", padx=14)

        self.leagues_tree = self._create_treeview(
            self.tab_leagues,
            [
                ("id", 70, "center", False),
                ("name", 370, "w", True),
                ("country", 220, "w", True),
                ("type", 140, "center", False),
            ],
        )
        self.leagues_tree.bind("<Double-1>", self._on_league_double_click)

    def _build_status_bar(self) -> None:
        bar = tk.Frame(self.root, bg="#e2e8f0")
        bar.pack(fill="x", side="bottom")

        self.status_lbl = tk.Label(
            bar,
            textvariable=self.status_var,
            bg="#e2e8f0",
            fg="#1e293b",
            anchor="w",
            font=("Segoe UI", 9),
        )
        self.status_lbl.pack(side="left", fill="x", expand=True, padx=12, pady=5)

        tk.Label(
            bar,
            textvariable=self.lang_info_var,
            bg="#e2e8f0",
            fg="#475569",
            anchor="e",
            font=("Segoe UI", 9, "bold"),
        ).pack(side="right", padx=12, pady=5)

    # ---------- Translations & Config ----------

    def change_language(self, lang: str) -> None:
        if lang not in SUPPORTED_LANGUAGES or lang == self.i18n.current_lang:
            return
        self.config.language = lang
        self.i18n.set_language(lang)
        self._apply_translations()
        self.load_news()

    def _apply_translations(self) -> None:
        t = self.i18n.t
        self.root.title(t("app_title"))
        self.header_title_lbl.config(text=t("app_title"))
        self.api_key_btn.config(text=t("api_key_btn"))
        self.lang_info_var.set(self.i18n.current_lang.upper())

        for code, btn in self.lang_buttons.items():
            is_active = code == self.i18n.current_lang
            btn.config(
                bg="#2563eb" if is_active else "#1e293b",
                fg="#ffffff" if is_active else "#94a3b8",
                activebackground="#1d4ed8" if is_active else "#334155",
                activeforeground="#ffffff",
            )

        self.notebook.tab(self.tab_standings, text=t("tab_standings"))
        self.notebook.tab(self.tab_fixtures, text=t("tab_fixtures"))
        self.notebook.tab(self.tab_teams, text=t("tab_teams"))
        self.notebook.tab(self.tab_news, text=t("tab_news"))
        self.notebook.tab(self.tab_leagues, text=t("tab_leagues"))

        for lbl in (self.st_league_lbl, self.fx_league_lbl, self.tm_league_lbl):
            lbl.config(text=t("league"))
        for lbl in (self.st_season_lbl, self.fx_season_lbl, self.tm_season_lbl):
            lbl.config(text=t("season"))
        for btn in (
            self.st_refresh_btn,
            self.fx_refresh_btn,
            self.tm_refresh_btn,
            self.news_refresh_btn,
            self.lg_refresh_btn,
        ):
            btn.config(text=t("refresh"))

        self.fx_filter_lbl.config(text=t("filter"))
        current_idx = self.fx_filter_combo.current()
        self.fx_filter_combo["values"] = [t("upcoming"), t("past")]
        self.fx_filter_combo.current(current_idx if current_idx in (0, 1) else 0)

        self.teams_list_lbl.config(text=t("teams_list_title"))
        if self.selected_team_name:
            self.squad_title_lbl.config(
                text=t("squad_for_team", team=self.selected_team_name)
            )
        else:
            self.squad_title_lbl.config(text=t("squad_title"))

        self.news_hint_lbl.config(text=t("news_hint"))
        self.lg_search_lbl.config(text=t("search"))
        self.leagues_hint_lbl.config(text=t("leagues_hint"))

        self._set_headings(
            self.standings_tree,
            {
                "rank": t("col_rank"),
                "team": t("col_team"),
                "played": t("col_played"),
                "win": t("col_win"),
                "draw": t("col_draw"),
                "loss": t("col_loss"),
                "gf": t("col_gf"),
                "ga": t("col_ga"),
                "gd": t("col_gd"),
                "points": t("col_points"),
            },
        )
        self._set_headings(
            self.fixtures_tree,
            {
                "date": t("col_date"),
                "home": t("col_home"),
                "score": t("col_score"),
                "away": t("col_away"),
                "status": t("col_status"),
            },
        )
        self._set_headings(
            self.teams_tree,
            {
                "team": t("col_team"),
                "country": t("col_country"),
                "founded": t("col_founded"),
                "venue": t("col_venue"),
            },
        )
        self._set_headings(
            self.players_tree,
            {
                "number": t("col_number"),
                "player": t("col_player"),
                "position": t("col_position"),
                "age": t("col_age"),
                "apps": t("col_apps"),
                "goals": t("col_goals"),
            },
        )
        self._set_headings(
            self.news_tree,
            {
                "date": t("col_date"),
                "title": t("col_title"),
                "source": t("col_source"),
            },
        )
        self._set_headings(
            self.leagues_tree,
            {
                "id": t("col_league_id"),
                "name": t("col_league_name"),
                "country": t("col_country"),
                "type": t("col_league_type"),
            },
        )

    @staticmethod
    def _set_headings(tree: ttk.Treeview, mapping: dict[str, str]) -> None:
        for col_id, title in mapping.items():
            tree.heading(col_id, text=title)

    def _open_api_key_dialog(self) -> None:
        t = self.i18n.t
        dialog = tk.Toplevel(self.root)
        dialog.title(t("api_key_dialog_title"))
        dialog.geometry("430x145")
        dialog.resizable(False, False)
        dialog.transient(self.root)
        dialog.grab_set()
        dialog.configure(bg="#f1f5f9")

        ttk.Label(dialog, text=t("api_key_prompt")).pack(
            anchor="w", padx=16, pady=(14, 6)
        )
        key_var = tk.StringVar(value=self.config.api_key)
        entry = ttk.Entry(dialog, textvariable=key_var, width=52)
        entry.pack(fill="x", padx=16, pady=(0, 12))
        entry.focus_set()

        btn_row = ttk.Frame(dialog)
        btn_row.pack(fill="x", padx=16)

        def on_save() -> None:
            new_key = key_var.get().strip()
            self.config.api_key = new_key
            self.football_api.set_api_key(new_key)
            self._loaded_keys.clear()
            dialog.destroy()
            if new_key:
                self._set_status(t("status_api_key_saved"), "success")
            else:
                self._set_status(t("status_no_api_key"), "warning")
            self.load_leagues()
            self._load_active_tab_if_needed(force=False)

        ttk.Button(btn_row, text=t("save"), style="Accent.TButton", command=on_save).pack(
            side="right"
        )
        ttk.Button(btn_row, text=t("cancel"), command=dialog.destroy).pack(
            side="right", padx=(0, 8)
        )
        dialog.bind("<Return>", lambda _e: on_save())

    # ---------- Helpers ----------

    @staticmethod
    def _format_league_label(league: dict[str, Any]) -> str:
        country = league.get("country") or ""
        name = league.get("name") or ""
        lid = league.get("id")
        return f"{name} ({country}) [{lid}]" if country else f"{name} [{lid}]"

    def _sync_league_combos(self) -> None:
        labels = [self._format_league_label(lg) for lg in self.leagues_catalog]
        for combo in (self.st_league_combo, self.fx_league_combo, self.tm_league_combo):
            combo["values"] = labels
        if labels and self.selected_league_label.get() not in labels:
            self.selected_league_label.set(labels[0])

    def _get_selected_league(self) -> dict[str, Any] | None:
        label = self.selected_league_label.get()
        for lg in self.leagues_catalog:
            if self._format_league_label(lg) == label:
                return lg
        return None

    def _get_selected_season(self) -> int:
        try:
            return int(self.selected_season.get())
        except ValueError:
            return 2026

    def _set_status(self, message: str, level: str = "info") -> None:
        colors = {
            "info": "#1e293b",
            "success": "#15803d",
            "warning": "#b45309",
            "error": "#b91c1c",
        }
        self.status_var.set(message)
        self.status_lbl.config(fg=colors.get(level, "#1e293b"))

    def _process_ui_queue(self) -> None:
        while True:
            try:
                callback = self._ui_queue.get_nowait()
            except queue.Empty:
                break
            try:
                callback()
            except tk.TclError:
                return
        try:
            if self.root.winfo_exists():
                self.root.after(50, self._process_ui_queue)
        except tk.TclError:
            pass

    def _run_async(
        self,
        worker: Callable[[], Any],
        on_success: Callable[[Any], None],
    ) -> None:
        self._set_status(self.i18n.t("status_loading"), "info")

        def task() -> None:
            try:
                result = worker()
            except Exception as exc:
                self._ui_queue.put(lambda e=exc: self._handle_error(e))
                return
            self._ui_queue.put(lambda r=result: on_success(r))

        threading.Thread(target=task, daemon=True).start()

    def _handle_error(self, exc: Exception) -> None:
        t = self.i18n.t
        if isinstance(exc, APIKeyMissingError):
            self._set_status(t("err_no_key"), "warning")
        elif isinstance(exc, APILimitError):
            self._set_status(t("err_limit"), "error")
        elif isinstance(exc, NetworkError):
            self._set_status(t("err_network"), "error")
        elif isinstance(exc, APIError):
            self._set_status(t("err_api", detail=str(exc)), "error")
        else:
            self._set_status(t("err_api", detail=str(exc)), "error")

    @staticmethod
    def _populate_tree(tree: ttk.Treeview, rows: list[tuple[Any, ...]]) -> list[str]:
        tree.delete(*tree.get_children())
        iids: list[str] = []
        for idx, values in enumerate(rows):
            tag = "evenrow" if idx % 2 == 0 else "oddrow"
            iid = tree.insert("", "end", values=values, tags=(tag,))
            iids.append(iid)
        return iids

    def _source_label(self, from_cache: bool) -> str:
        return self.i18n.t("source_cache" if from_cache else "source_api")

    # ---------- Auto-loading & Navigation ----------

    def _load_initial_data(self) -> None:
        self.load_standings()
        self.load_leagues()
        self.load_news()

    def _on_tab_changed(self, _event: tk.Event) -> None:
        self._load_active_tab_if_needed(force=False)

    def _on_filter_changed(self, _event: tk.Event) -> None:
        for tab_key in ("standings", "fixtures", "teams"):
            self._loaded_keys.pop(tab_key, None)
        self._load_active_tab_if_needed(force=False)

    def _load_active_tab_if_needed(self, force: bool = False) -> None:
        league = self._get_selected_league()
        if not league:
            return
        state_key = (int(league["id"]), self._get_selected_season())
        current_tab = self.notebook.select()

        if current_tab == str(self.tab_standings):
            if force or self._loaded_keys.get("standings") != state_key:
                self.load_standings(force=force)
        elif current_tab == str(self.tab_fixtures):
            if force or self._loaded_keys.get("fixtures") != state_key:
                self.load_fixtures(force=force)
        elif current_tab == str(self.tab_teams):
            if force or self._loaded_keys.get("teams") != state_key:
                self.load_teams(force=force)
        elif current_tab == str(self.tab_news):
            if force or not self._loaded_keys.get("news"):
                self.load_news()
        elif current_tab == str(self.tab_leagues):
            if force or not self._loaded_keys.get("leagues"):
                self.load_leagues(force=force)

    # ---------- Tab Loaders ----------

    def load_standings(self, force: bool = False) -> None:
        league = self._get_selected_league()
        if not league:
            return
        league_id = int(league["id"])
        league_slug = league.get("slug")
        season = self._get_selected_season()
        self._loaded_keys["standings"] = (league_id, season)

        def worker() -> tuple[list[dict[str, Any]], bool]:
            return self.football_api.get_standings(
                league_id, season, force_refresh=force, league_slug=league_slug
            )

        def done(result: tuple[list[dict[str, Any]], bool]) -> None:
            rows, from_cache = result
            values = [
                (
                    r["rank"],
                    r["team"],
                    r["played"],
                    r["win"],
                    r["draw"],
                    r["lose"],
                    r["gf"],
                    r["ga"],
                    r["gd"],
                    r["points"],
                )
                for r in rows
            ]
            self._populate_tree(self.standings_tree, values)
            if rows:
                msg = self.i18n.t(
                    "status_loaded_standings",
                    count=len(rows),
                    source=self._source_label(from_cache),
                )
                if self.football_api.is_keyless:
                    msg = f"{msg} • {self.i18n.t('status_no_api_key')}"
                self._set_status(msg, "success")
            else:
                self._set_status(self.i18n.t("status_no_data"), "warning")

        self._run_async(worker, done)

    def load_fixtures(self, force: bool = False) -> None:
        league = self._get_selected_league()
        if not league:
            return
        league_id = int(league["id"])
        league_slug = league.get("slug")
        season = self._get_selected_season()
        self._loaded_keys["fixtures"] = (league_id, season)

        def worker() -> tuple[list[dict[str, Any]], bool]:
            return self.football_api.get_fixtures(
                league_id, season, force_refresh=force, league_slug=league_slug
            )

        def done(result: tuple[list[dict[str, Any]], bool]) -> None:
            fixtures, from_cache = result
            self.fixtures_data = fixtures
            count = self._render_fixtures()
            if count:
                self._set_status(
                    self.i18n.t(
                        "status_loaded_fixtures",
                        count=count,
                        source=self._source_label(from_cache),
                    ),
                    "success",
                )
            else:
                self._set_status(self.i18n.t("status_no_data"), "warning")

        self._run_async(worker, done)

    def _render_fixtures(self) -> int:
        is_upcoming = self.fx_filter_combo.current() == 0
        if is_upcoming:
            filtered = [
                f for f in self.fixtures_data if f["status"] in self.UPCOMING_STATUSES
            ]
            filtered.sort(key=lambda f: f["iso_date"])
        else:
            filtered = [
                f for f in self.fixtures_data if f["status"] not in self.UPCOMING_STATUSES
            ]
            filtered.sort(key=lambda f: f["iso_date"], reverse=True)

        rows = [
            (f["date"], f["home"], f["score"], f["away"], f["status"])
            for f in filtered
        ]
        self._populate_tree(self.fixtures_tree, rows)
        return len(rows)

    def load_teams(self, force: bool = False) -> None:
        league = self._get_selected_league()
        if not league:
            return
        league_id = int(league["id"])
        league_slug = league.get("slug")
        season = self._get_selected_season()
        self._loaded_keys["teams"] = (league_id, season)

        def worker() -> tuple[list[dict[str, Any]], bool]:
            return self.football_api.get_teams(
                league_id, season, force_refresh=force, league_slug=league_slug
            )

        def done(result: tuple[list[dict[str, Any]], bool]) -> None:
            teams, from_cache = result
            self.selected_team_name = None
            self._last_loaded_team_key = None
            self.squad_title_lbl.config(text=self.i18n.t("squad_title"))
            self.players_tree.delete(*self.players_tree.get_children())

            rows = [
                (tm["name"], tm["country"], tm["founded"], tm["venue"])
                for tm in teams
            ]
            iids = self._populate_tree(self.teams_tree, rows)
            self.teams_by_iid = dict(zip(iids, teams))

            if teams:
                self._set_status(
                    self.i18n.t(
                        "status_loaded_teams",
                        count=len(teams),
                        source=self._source_label(from_cache),
                    ),
                    "success",
                )
                first_iid = iids[0]
                self.teams_tree.selection_set(first_iid)
                self.teams_tree.focus(first_iid)
                self._load_players_for_team(teams[0])
            else:
                self._set_status(self.i18n.t("status_no_data"), "warning")

        self._run_async(worker, done)

    def _on_team_selected(self, _event: tk.Event) -> None:
        selection = self.teams_tree.selection()
        if not selection:
            return
        team = self.teams_by_iid.get(selection[0])
        if team:
            self._load_players_for_team(team)

    def _load_players_for_team(self, team: dict[str, Any]) -> None:
        if not team.get("id"):
            return
        team_id = int(team["id"])
        team_name = str(team["name"])
        season = self._get_selected_season()
        if self._last_loaded_team_key == (team_id, season):
            return
        self._last_loaded_team_key = (team_id, season)
        league = self._get_selected_league()
        league_id = int(league["id"]) if league else None
        league_slug = league.get("slug") if league else None

        self.selected_team_name = team_name
        self.squad_title_lbl.config(
            text=self.i18n.t("squad_for_team", team=team_name)
        )

        def worker() -> tuple[list[dict[str, Any]], bool]:
            return self.football_api.get_players(
                team_id, season, league_id=league_id, league_slug=league_slug
            )

        def done(result: tuple[list[dict[str, Any]], bool]) -> None:
            players, from_cache = result
            rows = [
                (
                    p["number"],
                    p["name"],
                    p["position"],
                    p["age"],
                    p["apps"],
                    p["goals"],
                )
                for p in players
            ]
            self._populate_tree(self.players_tree, rows)
            if players:
                self._set_status(
                    self.i18n.t(
                        "status_loaded_players",
                        count=len(players),
                        source=self._source_label(from_cache),
                    ),
                    "success",
                )
            else:
                self._set_status(self.i18n.t("status_no_data"), "warning")

        self._run_async(worker, done)

    def load_news(self) -> None:
        lang = self.i18n.current_lang
        self._loaded_keys["news"] = True

        def worker() -> list[dict[str, str]]:
            return self.news_api.get_news(lang=lang)

        def done(articles: list[dict[str, str]]) -> None:
            rows = [(a["date"], a["title"], a["source"]) for a in articles]
            iids = self._populate_tree(self.news_tree, rows)
            self.news_links_by_iid = {
                iid: a["link"] for iid, a in zip(iids, articles)
            }
            if articles:
                if self.notebook.select() == str(self.tab_news):
                    self._set_status(
                        self.i18n.t("status_loaded_news", count=len(articles)),
                        "success",
                    )
            elif self.notebook.select() == str(self.tab_news):
                self._set_status(self.i18n.t("status_no_data"), "warning")

        self._run_async(worker, done)

    def _on_news_double_click(self, _event: tk.Event) -> None:
        selection = self.news_tree.selection()
        if not selection:
            return
        link = self.news_links_by_iid.get(selection[0])
        if link:
            webbrowser.open(link)

    def load_leagues(self, force: bool = False) -> None:
        self._loaded_keys["leagues"] = True

        def worker() -> tuple[list[dict[str, Any]], bool]:
            return self.football_api.get_leagues(force_refresh=force)

        def done(result: tuple[list[dict[str, Any]], bool]) -> None:
            leagues, from_cache = result
            self.all_leagues = leagues
            self._render_leagues()
            if leagues and self.notebook.select() == str(self.tab_leagues):
                self._set_status(
                    self.i18n.t(
                        "status_loaded_leagues",
                        count=len(leagues),
                        source=self._source_label(from_cache),
                    ),
                    "success",
                )

        self._run_async(worker, done)

    def _render_leagues(self) -> None:
        query = self.league_search_var.get().strip().lower()
        if query:
            filtered = [
                lg
                for lg in self.all_leagues
                if query in str(lg.get("name", "")).lower()
                or query in str(lg.get("country", "")).lower()
                or query in str(lg.get("id", "")).lower()
            ]
        else:
            filtered = self.all_leagues

        rows = [
            (lg["id"], lg["name"], lg["country"], lg["type"])
            for lg in filtered
        ]
        iids = self._populate_tree(self.leagues_tree, rows)
        self.leagues_by_iid = dict(zip(iids, filtered))

    def _on_league_double_click(self, _event: tk.Event) -> None:
        selection = self.leagues_tree.selection()
        if not selection:
            return
        league = self.leagues_by_iid.get(selection[0])
        if not league:
            return

        league_id = league.get("id")
        if league.get("slug"):
            self.football_api.register_league_slug(league_id, str(league["slug"]))

        if not any(lg.get("id") == league_id for lg in self.leagues_catalog):
            self.leagues_catalog.insert(0, league)
            self._sync_league_combos()

        self.selected_league_label.set(self._format_league_label(league))
        for tab_key in ("standings", "fixtures", "teams"):
            self._loaded_keys.pop(tab_key, None)

        self.notebook.select(self.tab_standings)
        self.load_standings()


def main() -> None:
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
