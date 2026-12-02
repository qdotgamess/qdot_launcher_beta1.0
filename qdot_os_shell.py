"""
QDot Launcher OS — Complete Mobile-First Cloud Game OS Shell (Flet 1.1.4)
© 2026 QDot Games. All Rights Reserved.
Support & Diamond Top-Up Verification: contact.qdotgames@gmail.com
"""

import asyncio
import json
import os
import uuid
from typing import Any

import flet as ft
import httpx

from qdot_boot_cinema import play_permanent_launcher_intro
from qdot_obsidian_ui import (
    BG_ELEVATED,
    BG_OBSIDIAN,
    BG_SURFACE,
    BORDER_SUBTLE,
    BRAND_COPYRIGHT,
    DANGER_RED,
    DIAMOND_CYAN,
    ELECTRIC_CYAN,
    GOLD_ACCENT,
    NEON_EMERALD,
    SUPPORT_EMAIL,
    TEXT_MUTED,
    TEXT_PRIMARY,
    currency_pill,
    glass_card,
    safe_border,
    safe_dialog_close,
    safe_dialog_open,
    safe_icon_lookup,
    safe_padding,
    safe_view_wrapper,
)
from qdot_ota_bridge import launch_ota_game


class QDotOSApp:
    """
    Mobile-first 30-feature Cloud Game OS for QDot Games.
    Zero hardcoded games, zero default badges, 100% online.
    """

    def __init__(self, page: ft.Page) -> None:
        self.page = page
        self.api_base = (os.getenv("QDOT_API_URL") or (f"http://127.0.0.1:{os.getenv('PORT')}" if os.getenv("PORT") else "https://onrender.com")).rstrip("/")
        self.player: dict[str, Any] | None = None
        self.equipped_badge: dict[str, Any] | None = None
        self.owned_games: list[dict[str, Any]] = []
        self.active_tab: int = 0
        self.in_game_mode: bool = False

        # Comms state
        self.comms_channel: str = "GLOBAL"
        self.comms_peer: str | None = None

        # Root containers
        self.root_host = ft.Container(expand=True, bgcolor=BG_OBSIDIAN)
        self.game_host = ft.Container(expand=True, bgcolor=BG_OBSIDIAN, visible=False)
        self.main_stack = ft.Stack(expand=True, controls=[self.root_host, self.game_host])

        self._configure_page()

    def _configure_page(self) -> None:
        self.page.title = "QDot Launcher OS"
        self.page.bgcolor = BG_OBSIDIAN
        self.page.theme_mode = ft.ThemeMode.DARK
        self.page.padding = 0
        self.page.add(self.main_stack)

    # ========================================================================
    # HTTP & SESSION HELPERS
    # ========================================================================

    async def _api_get(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        try:
            async with httpx.AsyncClient(timeout=12.0) as client:
                r = await client.get(f"{self.api_base}{path}", params=params)
                return r.json()
        except Exception as exc:
            return {"ok": False, "error": f"NETWORK_ERROR: {exc}"}

    async def _api_post(self, path: str, payload: dict[str, Any]) -> dict[str, Any]:
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                r = await client.post(f"{self.api_base}{path}", json=payload)
                return r.json()
        except Exception as exc:
            return {"ok": False, "error": f"NETWORK_ERROR: {exc}"}

    def _notify(self, msg: str, color: str = NEON_EMERALD) -> None:
        try:
            snack = ft.SnackBar(
                content=ft.Text(msg, color=BG_OBSIDIAN if color == NEON_EMERALD else TEXT_PRIMARY, weight=ft.FontWeight.W_600),
                bgcolor=color,
                duration=3000,
            )
            self.page.overlay.append(snack)
            snack.open = True
            self.page.update()
        except Exception:
            pass

    def _copy_text(self, value: str, label: str = "Copied to clipboard") -> None:
        try:
            self.page.set_clipboard(value)
            self._notify(label, NEON_EMERALD)
        except Exception:
            self._notify(f"Value: {value}", ELECTRIC_CYAN)

    async def _refresh_profile(self) -> None:
        if not self.player:
            return
        res = await self._api_get(f"/api/v2/ledger/{self.player['username']}")
        if res.get("ok"):
            self.player["diamonds"] = res.get("diamonds", self.player.get("diamonds", 0))
            self.player["gold_coins"] = res.get("gold_coins", self.player.get("gold_coins", 0))
        lib_res = await self._api_get(f"/api/v2/library/{self.player['username']}")
        if lib_res.get("ok"):
            self.owned_games = lib_res.get("library", [])

    # ========================================================================
    # STARTUP & BOOT SEQUENCE
    # ========================================================================

    def start(self) -> None:
        async def _preload_session() -> None:
            try:
                saved_user = await self.page.client_storage.get_async("qdot_username")
                saved_pass = await self.page.client_storage.get_async("qdot_session_key")
                if saved_user and saved_pass:
                    res = await self._api_post("/api/v2/auth/login", {"username": saved_user, "password": saved_pass})
                    if res.get("ok"):
                        self.player = res["player"]
                        self.equipped_badge = res.get("equipped_badge")
                        self.owned_games = res.get("owned_games", [])
            except Exception:
                pass

        def _after_intro() -> None:
            if self.player:
                self.render_shell()
            else:
                self.render_auth_screen()

        play_permanent_launcher_intro(
            page=self.page,
            on_complete=_after_intro,
            sync_tasks=[_preload_session],
        )

    # ========================================================================
    # AUTHENTICATION & 3-TIER RECOVERY FLOW
    # ========================================================================

    def render_auth_screen(self) -> None:
        mode = {"tab": "LOGIN"}
        username_field = ft.TextField(
            label="Username",
            hint_text="3-24 chars (letters, numbers, _)",
            border_color=BORDER_SUBTLE,
            focused_border_color=NEON_EMERALD,
            bgcolor=BG_SURFACE,
            color=TEXT_PRIMARY,
        )
        password_field = ft.TextField(
            label="Password",
            password=True,
            can_reveal_password=True,
            border_color=BORDER_SUBTLE,
            focused_border_color=NEON_EMERALD,
            bgcolor=BG_SURFACE,
            color=TEXT_PRIMARY,
        )
        email_field = ft.TextField(
            label="Recovery Email (Optional)",
            hint_text="player@example.com",
            border_color=BORDER_SUBTLE,
            focused_border_color=ELECTRIC_CYAN,
            bgcolor=BG_SURFACE,
            color=TEXT_PRIMARY,
            visible=False,
        )
        status_lbl = ft.Text("", size=12, color=DANGER_RED)

        login_btn = ft.Button("Sign In", bgcolor=NEON_EMERALD, color=BG_OBSIDIAN, expand=True)
        reg_btn = ft.Button("Create Account", bgcolor=BG_ELEVATED, color=TEXT_PRIMARY, expand=True)
        submit_btn = ft.Button(
            "Enter QDot OS",
            icon=ft.Icons.LOGIN_ROUNDED,
            bgcolor=NEON_EMERALD,
            color=BG_OBSIDIAN,
            height=44,
        )

        def _switch_mode(target: str) -> None:
            mode["tab"] = target
            is_reg = target == "REGISTER"
            email_field.visible = is_reg
            login_btn.bgcolor = BG_ELEVATED if is_reg else NEON_EMERALD
            login_btn.color = TEXT_PRIMARY if is_reg else BG_OBSIDIAN
            reg_btn.bgcolor = NEON_EMERALD if is_reg else BG_ELEVATED
            reg_btn.color = BG_OBSIDIAN if is_reg else TEXT_PRIMARY
            submit_btn.text = "Register & Generate Key" if is_reg else "Enter QDot OS"
            status_lbl.value = ""
            self.page.update()

        login_btn.on_click = lambda _e: _switch_mode("LOGIN")
        reg_btn.on_click = lambda _e: _switch_mode("REGISTER")

        def _show_recovery_modal(_e: Any) -> None:
            r_user = ft.TextField(label="Username", border_color=BORDER_SUBTLE, bgcolor=BG_OBSIDIAN)
            r_code = ft.TextField(label="16-Char Secret Code (XXXX-XXXX-XXXX-XXXX)", border_color=BORDER_SUBTLE, bgcolor=BG_OBSIDIAN)
            r_new_pw = ft.TextField(label="New Password", password=True, can_reveal_password=True, border_color=BORDER_SUBTLE, bgcolor=BG_OBSIDIAN)
            r_email = ft.TextField(label="Bound Recovery Email (Tier 2 Ticket)", border_color=BORDER_SUBTLE, bgcolor=BG_OBSIDIAN)
            r_msg = ft.Text("", size=12, color=ELECTRIC_CYAN)

            async def _tier1_recover() -> None:
                res = await self._api_post(
                    "/api/v2/auth/recover-code",
                    {"username": r_user.value or "", "secret_code": r_code.value or "", "new_password": r_new_pw.value or ""},
                )
                r_msg.value = "Password reset! You can sign in now." if res.get("ok") else f"Error: {res.get('error')}"
                r_msg.color = NEON_EMERALD if res.get("ok") else DANGER_RED
                self.page.update()

            async def _tier2_ticket() -> None:
                res = await self._api_post(
                    "/api/v2/auth/recover-ticket",
                    {"username": r_user.value or "", "recovery_email": r_email.value or ""},
                )
                r_msg.value = "Recovery ticket submitted for Operator review." if res.get("ok") else f"Error: {res.get('error')}"
                r_msg.color = ELECTRIC_CYAN if res.get("ok") else DANGER_RED
                self.page.update()

            dlg = ft.AlertDialog(
                modal=True,
                bgcolor=BG_SURFACE,
                title=ft.Text("Account Recovery", color=TEXT_PRIMARY, weight=ft.FontWeight.BOLD),
                content=ft.Column(
                    tight=True,
                    spacing=8,
                    scroll=ft.ScrollMode.AUTO,
                    controls=[
                        ft.Text("Tier 1: Instant Reset via Secret Code", size=12, color=NEON_EMERALD, weight=ft.FontWeight.W_600),
                        r_user,
                        r_code,
                        r_new_pw,
                        ft.Button("Reset with Secret Code", bgcolor=NEON_EMERALD, color=BG_OBSIDIAN, on_click=lambda _e: self.page.run_task(_tier1_recover)),
                        ft.Divider(color=BORDER_SUBTLE),
                        ft.Text("Tier 2: Forgot Secret Code? Submit Operator Ticket", size=12, color=ELECTRIC_CYAN, weight=ft.FontWeight.W_600),
                        r_email,
                        ft.Button("Submit Recovery Ticket", bgcolor=BG_ELEVATED, color=TEXT_PRIMARY, on_click=lambda _e: self.page.run_task(_tier2_ticket)),
                        r_msg,
                    ],
                ),
                actions=[ft.TextButton("Close", on_click=lambda _e: safe_dialog_close(self.page))],
            )
            safe_dialog_open(self.page, dlg)

        def _show_one_time_code_modal(code: str, username: str, password: str) -> None:
            bind_email_tf = ft.TextField(label="Bind Recovery Email (Optional)", border_color=BORDER_SUBTLE, bgcolor=BG_OBSIDIAN)

            async def _save_email_and_enter() -> None:
                try:
                    if bind_email_tf.value and bind_email_tf.value.strip():
                        await self._api_post(
                            "/api/v2/auth/bind-email",
                            {"username": username, "password": password, "recovery_email": bind_email_tf.value.strip()},
                        )
                except Exception:
                    pass
                safe_dialog_close(self.page)
                self.render_shell()
                self.page.update()

            def _skip_and_enter(_e: Any) -> None:
                safe_dialog_close(self.page)
                self.render_shell()
                self.page.update()

            dlg = ft.AlertDialog(
                modal=True,
                bgcolor=BG_SURFACE,
                title=ft.Row([ft.Icon(ft.Icons.VPN_KEY_ROUNDED, color=GOLD_ACCENT), ft.Text("Secret Recovery Code", color=TEXT_PRIMARY)]),
                content=ft.Column(
                    tight=True,
                    spacing=10,
                    controls=[
                        ft.Text("Save this 16-character code offline. It is shown only once.", size=12, color=TEXT_MUTED),
                        ft.Container(
                            padding=safe_padding(all_val=12),
                            bgcolor=BG_OBSIDIAN,
                            border=safe_border(GOLD_ACCENT),
                            border_radius=8,
                            content=ft.Row(
                                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                                controls=[
                                    ft.Text(code, size=15, weight=ft.FontWeight.BOLD, color=GOLD_ACCENT, selectable=True),
                                    ft.IconButton(ft.Icons.COPY_ROUNDED, icon_color=ELECTRIC_CYAN, on_click=lambda _e: self._copy_text(code, "Secret Code copied")),
                                ],
                            ),
                        ),
                        bind_email_tf,
                    ],
                ),
                actions=[
                    ft.TextButton("Skip for Now", on_click=_skip_and_enter),
                    ft.Button("Save Email & Continue", bgcolor=NEON_EMERALD, color=BG_OBSIDIAN, on_click=lambda _e: self.page.run_task(_save_email_and_enter)),
                ],
            )
            safe_dialog_open(self.page, dlg)

        async def _submit_auth() -> None:
            uname = (username_field.value or "").strip()
            pw = password_field.value or ""
            if not uname or not pw:
                status_lbl.value = "Username and Password are required."
                self.page.update()
                return

            if mode["tab"] == "REGISTER":
                res = await self._api_post(
                    "/api/v2/auth/register",
                    {"username": uname, "password": pw, "recovery_email": (email_field.value or "").strip() or None},
                )
                if not res.get("ok"):
                    status_lbl.value = f"Registration failed: {res.get('error')}"
                    self.page.update()
                    return
                self.player = res["player"]
                try:
                    await self.page.client_storage.set_async("qdot_username", self.player["username"])
                    await self.page.client_storage.set_async("qdot_session_key", pw)
                except Exception:
                    pass
                _show_one_time_code_modal(res["one_time_secret_code"], uname, pw)
            else:
                res = await self._api_post("/api/v2/auth/login", {"username": uname, "password": pw})
                if not res.get("ok"):
                    status_lbl.value = f"Login failed: {res.get('error')}"
                    self.page.update()
                    return
                self.player = res["player"]
                self.equipped_badge = res.get("equipped_badge")
                self.owned_games = res.get("owned_games", [])
                try:
                    await self.page.client_storage.set_async("qdot_username", self.player["username"])
                    await self.page.client_storage.set_async("qdot_session_key", pw)
                except Exception:
                    pass
                self.render_shell()

        submit_btn.on_click = lambda _e: self.page.run_task(_submit_auth)

        self.root_host.content = ft.Container(
            expand=True,
            alignment=ft.Alignment(0, 0),
            padding=safe_padding(all_val=16),
            content=glass_card(
                glow=True,
                glow_color=NEON_EMERALD,
                width=400,
                padding=20,
                content=ft.Column(
                    tight=True,
                    spacing=12,
                    horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                    controls=[
                        ft.Row(
                            alignment=ft.MainAxisAlignment.CENTER,
                            controls=[
                                ft.Icon(ft.Icons.BOLT_ROUNDED, color=NEON_EMERALD, size=26),
                                ft.Text("QDOT GAMES", size=22, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                            ],
                        ),
                        ft.Text("Cloud Interactive Operating System", size=12, color=TEXT_MUTED, text_align=ft.TextAlign.CENTER),
                        ft.Row([login_btn, reg_btn], spacing=8),
                        username_field,
                        password_field,
                        email_field,
                        status_lbl,
                        submit_btn,
                        ft.TextButton("Forgot Password / Recover Account", on_click=_show_recovery_modal),
                        ft.Text(BRAND_COPYRIGHT, size=10, color=TEXT_MUTED, text_align=ft.TextAlign.CENTER),
                    ],
                ),
            ),
        )
        self.page.update()

    # ========================================================================
    # MAIN MOBILE-FIRST SHELL (360px SAFE TOP BAR + BOTTOM NAVIGATION)
    # ========================================================================

    def render_shell(self) -> None:
        if not self.player:
            self.render_auth_screen()
            return

        is_op = bool(self.player.get("is_operator"))

        async def _logout() -> None:
            try:
                await self.page.client_storage.remove_async("qdot_username")
                await self.page.client_storage.remove_async("qdot_session_key")
            except Exception:
                pass
            self.player = None
            self.equipped_badge = None
            self.owned_games = []
            self.active_tab = 0
            self.render_auth_screen()

        # Single-line 360px-safe top bar
        top_bar = ft.Container(
            bgcolor=BG_SURFACE,
            border=ft.Border(bottom=ft.BorderSide(1, BORDER_SUBTLE)),
            padding=safe_padding(left=12, right=8, top=8, bottom=8),
            content=ft.Row(
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Row(
                        spacing=6,
                        tight=True,
                        controls=[
                            ft.Icon(ft.Icons.BOLT_ROUNDED, color=NEON_EMERALD, size=18),
                            ft.Text("QDOT GAMES", size=14, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                        ],
                    ),
                    ft.Row(
                        spacing=6,
                        tight=True,
                        controls=[
                            currency_pill(ft.Icons.MONETIZATION_ON_ROUNDED, int(self.player.get("gold_coins", 0)), GOLD_ACCENT),
                            currency_pill(ft.Icons.DIAMOND_OUTLINED, int(self.player.get("diamonds", 0)), DIAMOND_CYAN),
                            ft.IconButton(
                                icon=ft.Icons.LOGOUT_ROUNDED,
                                icon_size=18,
                                icon_color=TEXT_MUTED,
                                tooltip="Sign Out",
                                on_click=lambda _e: self.page.run_task(_logout),
                            ),
                        ],
                    ),
                ],
            ),
        )

        body_host = ft.Container(expand=True, padding=safe_padding(all_val=12))

        destinations = [
            ft.NavigationBarDestination(icon=ft.Icons.HOME_ROUNDED, label="Hub"),
            ft.NavigationBarDestination(icon=ft.Icons.STOREFRONT_ROUNDED, label="Store"),
            ft.NavigationBarDestination(icon=ft.Icons.SPORTS_ESPORTS_ROUNDED, label="Library"),
            ft.NavigationBarDestination(icon=ft.Icons.FORUM_ROUNDED, label="Comms"),
            ft.NavigationBarDestination(icon=ft.Icons.GROUP_ROUNDED, label="Social"),
            ft.NavigationBarDestination(icon=ft.Icons.PERSON_ROUNDED, label="Profile"),
        ]
        if is_op:
            destinations.append(ft.NavigationBarDestination(icon=ft.Icons.ADMIN_PANEL_SETTINGS_ROUNDED, label="Operator"))

        def _render_active_tab() -> None:
            def _recover() -> None:
                self.active_tab = 0
                self.render_shell()

            tab_builders = {
                0: ("Hub", lambda: self._build_hub_tab(body_host)),
                1: ("Store", lambda: self._build_store_tab(body_host)),
                2: ("Library", lambda: self._build_library_tab(body_host)),
                3: ("Comms", lambda: self._build_comms_tab(body_host)),
                4: ("Social", lambda: self._build_social_tab(body_host)),
                5: ("Profile", lambda: self._build_profile_tab(body_host)),
            }
            if is_op:
                tab_builders[6] = ("Operator Deck", lambda: self._build_operator_tab(body_host))

            name, fn = tab_builders.get(self.active_tab, tab_builders[0])
            body_host.content = safe_view_wrapper(fn, on_recover=_recover, context_name=name)
            self.page.update()

        def _on_nav_change(e: ft.ControlEvent) -> None:
            self.active_tab = int(e.control.selected_index)
            _render_active_tab()

        nav_bar = ft.NavigationBar(
            selected_index=min(self.active_tab, len(destinations) - 1),
            bgcolor=BG_SURFACE,
            indicator_color="#2200FF88",
            label_behavior=ft.NavigationBarLabelBehavior.ONLY_SHOW_SELECTED,
            destinations=destinations,
            on_change=_on_nav_change,
        )

        self.root_host.content = ft.Column(
            expand=True,
            spacing=0,
            controls=[top_bar, body_host, nav_bar],
        )
        _render_active_tab()

    # ========================================================================
    # TAB 0: HUB (TICKER, CHECK-IN, TREASURY, BOUNTIES, SEASON PASS, TOP 10)
    # ========================================================================

    def _build_hub_tab(self, host: ft.Container) -> ft.Control:
        p = self.player or {}
        broadcast_box = ft.Container(visible=False)
        ticker_col = ft.Column(spacing=4)
        bounties_col = ft.Column(spacing=6)
        leaderboard_col = ft.Column(spacing=6)
        checkin_btn = ft.Button("Claim Daily Check-In", icon=ft.Icons.CALENDAR_TODAY_ROUNDED, bgcolor=NEON_EMERALD, color=BG_OBSIDIAN)
        promo_tf = ft.TextField(hint_text="Enter Promo Code", expand=True, bgcolor=BG_OBSIDIAN, border_color=BORDER_SUBTLE, height=42)

        def _open_get_diamonds(_e: Any) -> None:
            uname = p.get("username", "")
            dlg = ft.AlertDialog(
                modal=True,
                bgcolor=BG_SURFACE,
                title=ft.Row([ft.Icon(ft.Icons.DIAMOND_OUTLINED, color=DIAMOND_CYAN), ft.Text("Get Diamonds", color=TEXT_PRIMARY)]),
                content=ft.Column(
                    tight=True,
                    spacing=10,
                    controls=[
                        ft.Text(
                            f"To purchase Diamonds, send your exact Username and desired Diamond amount to {SUPPORT_EMAIL}. "
                            "Diamonds are credited after payment verification.",
                            size=13,
                            color=TEXT_PRIMARY,
                        ),
                        ft.Container(
                            padding=safe_padding(all_val=10),
                            bgcolor=BG_OBSIDIAN,
                            border=safe_border(DIAMOND_CYAN),
                            border_radius=8,
                            content=ft.Row(
                                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                                controls=[
                                    ft.Text(f"Username: {uname}", color=DIAMOND_CYAN, weight=ft.FontWeight.BOLD),
                                    ft.IconButton(ft.Icons.COPY_ROUNDED, icon_color=NEON_EMERALD, on_click=lambda _ev: self._copy_text(uname, "Username copied")),
                                ],
                            ),
                        ),
                    ],
                ),
                actions=[ft.TextButton("Close", on_click=lambda _ev: safe_dialog_close(self.page))],
            )
            safe_dialog_open(self.page, dlg)

        async def _open_ledger() -> None:
            res = await self._api_get(f"/api/v2/ledger/{p['username']}")
            d_rows = res.get("diamond_ledger", []) if res.get("ok") else []
            g_rows = res.get("gold_ledger", []) if res.get("ok") else []

            items: list[ft.Control] = [ft.Text("Diamond Ledger (Immutable)", size=13, weight=ft.FontWeight.BOLD, color=DIAMOND_CYAN)]
            if not d_rows:
                items.append(ft.Text("No diamond transactions yet.", size=11, color=TEXT_MUTED))
            for tx in d_rows[:15]:
                items.append(ft.Text(f"{tx['tx_type']} | {tx['amount']:+d} | Bal: {tx['balance_after']} | {tx['reference_note']}", size=11, color=TEXT_PRIMARY))

            items.append(ft.Divider(color=BORDER_SUBTLE))
            items.append(ft.Text("Gold Ledger", size=13, weight=ft.FontWeight.BOLD, color=GOLD_ACCENT))
            if not g_rows:
                items.append(ft.Text("No gold transactions yet.", size=11, color=TEXT_MUTED))
            for tx in g_rows[:15]:
                items.append(ft.Text(f"{tx['source']} | {tx['amount']:+d} | Bal: {tx['balance_after']}", size=11, color=TEXT_PRIMARY))

            dlg = ft.AlertDialog(
                modal=True,
                bgcolor=BG_SURFACE,
                title=ft.Text("Immutable Wallet Ledger", color=TEXT_PRIMARY),
                content=ft.Container(width=360, height=320, content=ft.Column(scroll=ft.ScrollMode.AUTO, spacing=6, controls=items)),
                actions=[ft.TextButton("Close", on_click=lambda _ev: safe_dialog_close(self.page))],
            )
            safe_dialog_open(self.page, dlg)

        async def _do_checkin() -> None:
            res = await self._api_post("/api/v2/progression/checkin", {"username": p["username"]})
            if res.get("ok"):
                self.player["gold_coins"] = res["gold_coins"]
                self.player["xp"] = res["xp"]
                self.player["season_xp"] = res["season_xp"]
                self.player["streak_days"] = res["streak_days"]
                self._notify(f"Day {res['streak_days']} Claimed: +{res['gold_awarded']} Gold, +{res['xp_awarded']} XP", NEON_EMERALD)
                self.render_shell()
            else:
                self._notify(f"Check-in: {res.get('error')}", GOLD_ACCENT)

        async def _redeem_promo() -> None:
            code = (promo_tf.value or "").strip()
            if not code:
                return
            res = await self._api_post("/api/v2/progression/promo", {"username": p["username"], "promo_code": code})
            if res.get("ok"):
                await self._refresh_profile()
                self._notify(f"Promo {code.upper()} redeemed!", NEON_EMERALD)
                self.render_shell()
            else:
                self._notify(f"Promo error: {res.get('error')}", DANGER_RED)

        checkin_btn.on_click = lambda _e: self.page.run_task(_do_checkin)

        async def _load_hub_data() -> None:
            feed_res, bounty_res, lb_res = await asyncio.gather(
                self._api_get("/api/v2/activity/feed"),
                self._api_get(f"/api/v2/bounties/{p['username']}"),
                self._api_get("/api/v2/leaderboard"),
            )

            banner = (feed_res.get("broadcast") or {}).get("banner_text", "")
            if banner:
                broadcast_box.visible = True
                broadcast_box.content = glass_card(
                    glow=True,
                    glow_color=ELECTRIC_CYAN,
                    padding=10,
                    content=ft.Row([ft.Icon(ft.Icons.CAMPAIGN_ROUNDED, color=ELECTRIC_CYAN, size=18), ft.Text(banner, size=12, color=TEXT_PRIMARY, expand=True)]),
                )

            ticker_col.controls.clear()
            for ev in (feed_res.get("feed") or [])[:5]:
                ticker_col.controls.append(ft.Text(f"> {ev.get('headline', '')}", size=11, color=TEXT_MUTED))
            if not ticker_col.controls:
                ticker_col.controls.append(ft.Text("No recent server events.", size=11, color=TEXT_MUTED))

            bounties_col.controls.clear()
            for b in (bounty_res.get("bounties") or []):
                claimed = bool(b.get("claimed"))

                async def _claim_b(bid: str = b["bounty_id"]) -> None:
                    c_res = await self._api_post("/api/v2/bounties/claim", {"username": p["username"], "bounty_id": bid})
                    if c_res.get("ok"):
                        await self._refresh_profile()
                        self._notify("Bounty claimed!", NEON_EMERALD)
                        self.render_shell()
                    else:
                        self._notify(f"Bounty: {c_res.get('error')}", DANGER_RED)

                bounties_col.controls.append(
                    ft.Row(
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        controls=[
                            ft.Column(spacing=2, expand=True, controls=[ft.Text(b["title"], size=12, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY), ft.Text(f"+{b['reward_gold']} Gold | +{b['reward_xp']} XP", size=11, color=GOLD_ACCENT)]),
                            ft.Button("Claimed" if claimed else "Claim", disabled=claimed, bgcolor=BG_ELEVATED if claimed else NEON_EMERALD, color=TEXT_MUTED if claimed else BG_OBSIDIAN, on_click=lambda _e, fn=_claim_b: self.page.run_task(fn)),
                        ],
                    )
                )
            if not bounties_col.controls:
                bounties_col.controls.append(ft.Text("No active daily bounties.", size=11, color=TEXT_MUTED))

            leaderboard_col.controls.clear()
            for idx, row in enumerate((lb_res.get("leaderboard") or [])[:10], start=1):
                leaderboard_col.controls.append(
                    ft.Row(
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        controls=[
                            ft.Text(f"#{idx}  {row['username']}", size=12, color=TEXT_PRIMARY, weight=ft.FontWeight.W_600),
                            ft.Text(f"ELO {row['elo_rating']}  |  {row['xp']} XP", size=11, color=ELECTRIC_CYAN),
                        ],
                    )
                )
            self.page.update()

        self.page.run_task(_load_hub_data)

        season_xp = int(p.get("season_xp", 0))
        season_level = min(50, max(1, (season_xp // 250) + 1))
        season_prog = (season_xp % 250) / 250.0

        return ft.Column(
            expand=True,
            scroll=ft.ScrollMode.AUTO,
            spacing=12,
            controls=[
                broadcast_box,
                glass_card(
                    glow=True,
                    glow_color=GOLD_ACCENT,
                    content=ft.Column(
                        spacing=10,
                        controls=[
                            ft.Row(
                                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                                controls=[
                                    ft.Text("Cloud Treasury & Daily Streak", size=14, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                                    ft.Text(f"Streak: {p.get('streak_days', 0)}d", size=12, color=GOLD_ACCENT, weight=ft.FontWeight.BOLD),
                                ],
                            ),
                            ft.Row(
                                wrap=True,
                                spacing=8,
                                controls=[
                                    checkin_btn,
                                    ft.Button("Get Diamonds", icon=ft.Icons.DIAMOND_OUTLINED, bgcolor=DIAMOND_CYAN, color=BG_OBSIDIAN, on_click=_open_get_diamonds),
                                    ft.OutlinedButton("View Immutable Ledger", on_click=lambda _e: self.page.run_task(_open_ledger)),
                                ],
                            ),
                        ],
                    ),
                ),
                glass_card(
                    content=ft.Column(
                        spacing=6,
                        controls=[
                            ft.Row(
                                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                                controls=[
                                    ft.Text(f"Season Pass — Tier {season_level} / 50", size=13, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                                    ft.Text("PREMIUM" if p.get("has_premium_pass") else "FREE TRACK", size=11, color=DIAMOND_CYAN if p.get("has_premium_pass") else TEXT_MUTED),
                                ],
                            ),
                            ft.ProgressBar(value=season_prog, color=NEON_EMERALD, bgcolor=BG_ELEVATED),
                        ],
                    )
                ),
                glass_card(
                    content=ft.Column(
                        spacing=8,
                        controls=[
                            ft.Text("Promo Code", size=13, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                            ft.Row([promo_tf, ft.Button("Redeem", bgcolor=ELECTRIC_CYAN, color=BG_OBSIDIAN, on_click=lambda _e: self.page.run_task(_redeem_promo))], spacing=8),
                        ],
                    )
                ),
                glass_card(content=ft.Column(spacing=6, controls=[ft.Text("Daily Bounties", size=13, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY), bounties_col])),
                glass_card(content=ft.Column(spacing=6, controls=[ft.Text("Global Top 10 Leaderboard", size=13, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY), leaderboard_col])),
                glass_card(content=ft.Column(spacing=4, controls=[ft.Text("Live Server Pulse", size=13, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY), ticker_col])),
            ],
        )

    # ========================================================================
    # TAB 1: QDOT STORE (0 DEFAULT GAMES — ON-DEMAND CLOUD CATALOG)
    # ========================================================================

    def _build_store_tab(self, host: ft.Container) -> ft.Control:
        catalog_col = ft.Column(spacing=10)
        owned_ids = {g.get("game_id") for g in self.owned_games}

        async def _load_store() -> None:
            res = await self._api_get("/api/v2/store/catalog")
            games = res.get("games", []) if res.get("ok") else []
            catalog_col.controls.clear()

            if not games:
                catalog_col.controls.append(
                    glass_card(
                        padding=22,
                        content=ft.Column(
                            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                            spacing=8,
                            controls=[
                                ft.Icon(ft.Icons.STOREFRONT_OUTLINED, size=36, color=TEXT_MUTED),
                                ft.Text("Store Catalog Empty — New Titles Deploying Soon", size=14, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY, text_align=ft.TextAlign.CENTER),
                                ft.Text("All QDot Games titles deploy over-the-air with zero app rebuilds.", size=12, color=TEXT_MUTED, text_align=ft.TextAlign.CENTER),
                            ],
                        ),
                    )
                )
            else:
                for g in games:
                    gid = g["game_id"]
                    is_owned = gid in owned_ids
                    curr = g.get("currency_type", "FREE")
                    price = int(g.get("price", 0))
                    price_lbl = "FREE" if curr == "FREE" or price == 0 else f"{price:,} {curr}"
                    price_color = NEON_EMERALD if curr == "FREE" else (DIAMOND_CYAN if curr == "DIAMOND" else GOLD_ACCENT)

                    async def _buy_game(target_gid: str = gid) -> None:
                        idem = f"buy-{self.player['username'].lower()}-{target_gid}-{uuid.uuid4().hex[:8]}"
                        b_res = await self._api_post(
                            "/api/v2/store/purchase",
                            {"username": self.player["username"], "game_id": target_gid, "idempotency_key": idem},
                        )
                        if b_res.get("ok"):
                            await self._refresh_profile()
                            self._notify(f"Unlocked {b_res.get('title', target_gid)} in Library!", NEON_EMERALD)
                            self.render_shell()
                        else:
                            self._notify(f"Store: {b_res.get('error')}", DANGER_RED)

                    catalog_col.controls.append(
                        glass_card(
                            border_color=price_color if not is_owned else BORDER_SUBTLE,
                            content=ft.Column(
                                spacing=6,
                                controls=[
                                    ft.Row(
                                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                                        controls=[
                                            ft.Text(g["title"], size=15, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                                            ft.Text(price_lbl, size=12, weight=ft.FontWeight.BOLD, color=price_color),
                                        ],
                                    ),
                                    ft.Text(g.get("tagline") or g.get("genre") or "", size=12, color=TEXT_MUTED),
                                    ft.Row(
                                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                                        controls=[
                                            ft.Text(f"v{g.get('version', '1.0.0')} • {g.get('package_size_kb', 120)} KB • {g.get('status')}", size=11, color=TEXT_MUTED),
                                            ft.Button(
                                                "OWNED" if is_owned else ("GET" if price == 0 else "BUY"),
                                                disabled=is_owned or g.get("status") != "ACTIVE",
                                                bgcolor=BG_ELEVATED if is_owned else price_color,
                                                color=TEXT_MUTED if is_owned else BG_OBSIDIAN,
                                                on_click=lambda _e, fn=_buy_game: self.page.run_task(fn),
                                            ),
                                        ],
                                    ),
                                ],
                            ),
                        )
                    )
            self.page.update()

        self.page.run_task(_load_store)
        return ft.Column(expand=True, scroll=ft.ScrollMode.AUTO, spacing=10, controls=[ft.Text("QDot Cloud Store", size=17, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY), catalog_col])

    # ========================================================================
    # TAB 2: LIBRARY, TOURNAMENTS & REPLAYS
    # ========================================================================

    def _build_library_tab(self, host: ft.Container) -> ft.Control:
        lib_col = ft.Column(spacing=10)
        tourney_col = ft.Column(spacing=8)
        replay_col = ft.Column(spacing=6)

        def _launch_game_item(game_meta: dict[str, Any]) -> None:
            self.in_game_mode = True
            self.root_host.visible = False
            self.game_host.visible = True
            self.game_host.content = ft.Container(
                expand=True,
                alignment=ft.Alignment(0, 0),
                content=ft.ProgressRing(color=NEON_EMERALD),
            )
            self.page.update()

            def _on_game_exit() -> None:
                self.in_game_mode = False
                self.game_host.visible = False
                self.game_host.content = None
                self.root_host.visible = True
                self.page.run_task(self._refresh_profile_and_rerender)

            def _on_wallet_sync(updated: dict[str, Any]) -> None:
                if self.player:
                    self.player["gold_coins"] = updated.get("gold_coins", self.player.get("gold_coins", 0))
                    self.player["diamonds"] = updated.get("diamonds", self.player.get("diamonds", 0))

            self.page.run_task(
                lambda: launch_ota_game(
                    page=self.page,
                    api_base=self.api_base,
                    player_profile=self.player or {},
                    game_meta=game_meta,
                    host_container=self.game_host,
                    on_exit_callback=_on_game_exit,
                    on_wallet_update=_on_wallet_sync,
                )
            )

        async def _load_library_and_arena() -> None:
            lib_res, t_res, r_res = await asyncio.gather(
                self._api_get(f"/api/v2/library/{self.player['username']}"),
                self._api_get("/api/v2/tournaments"),
                self._api_get(f"/api/v2/replays/{self.player['username']}"),
            )

            self.owned_games = lib_res.get("library", []) if lib_res.get("ok") else []
            lib_col.controls.clear()
            if not self.owned_games:
                lib_col.controls.append(
                    glass_card(content=ft.Text("Your Library is empty. Acquire games from the QDot Store.", size=12, color=TEXT_MUTED))
                )
            else:
                for entry in self.owned_games:
                    g = entry.get("game") or {"game_id": entry["game_id"], "title": entry["game_id"]}
                    mp = int(entry.get("matches_played", 0))
                    wins = int(entry.get("wins", 0))
                    wr = f"{round((wins / mp) * 100)}%" if mp > 0 else "0%"
                    lib_col.controls.append(
                        glass_card(
                            glow=True,
                            glow_color=ELECTRIC_CYAN,
                            content=ft.Row(
                                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                                controls=[
                                    ft.Column(
                                        spacing=2,
                                        expand=True,
                                        controls=[
                                            ft.Text(g.get("title", entry["game_id"]), size=15, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                                            ft.Text(f"Matches: {mp}  |  Win Rate: {wr}  |  Best: {entry.get('best_score', 0)}", size=11, color=TEXT_MUTED),
                                        ],
                                    ),
                                    ft.Button("LAUNCH", icon=ft.Icons.PLAY_ARROW_ROUNDED, bgcolor=NEON_EMERALD, color=BG_OBSIDIAN, on_click=lambda _e, gm=g: _launch_game_item(gm)),
                                ],
                            ),
                        )
                    )

            tourney_col.controls.clear()
            for t in (t_res.get("tournaments") or []):
                async def _join_t(tid: str = t["tournament_id"]) -> None:
                    j_res = await self._api_post("/api/v2/tournaments/join", {"username": self.player["username"], "tournament_id": tid})
                    if j_res.get("ok"):
                        await self._refresh_profile()
                        self._notify("Joined tournament!", NEON_EMERALD)
                        self.render_shell()
                    else:
                        self._notify(f"Tournament: {j_res.get('error')}", DANGER_RED)

                tourney_col.controls.append(
                    glass_card(
                        content=ft.Row(
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                            controls=[
                                ft.Column(spacing=2, expand=True, controls=[ft.Text(t["title"], size=13, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY), ft.Text(f"Entry: {t['entry_fee']} {t['entry_currency']} • Pool: {t['prize_pool_gold']}G / {t['prize_pool_diamonds']}D", size=11, color=GOLD_ACCENT)]),
                                ft.Button("Join", bgcolor=ELECTRIC_CYAN, color=BG_OBSIDIAN, on_click=lambda _e, fn=_join_t: self.page.run_task(fn)),
                            ],
                        )
                    )
                )
            if not tourney_col.controls:
                tourney_col.controls.append(ft.Text("No active tournaments right now.", size=11, color=TEXT_MUTED))

            replay_col.controls.clear()
            for rep in (r_res.get("replays") or [])[:10]:
                replay_col.controls.append(ft.Text(f"{rep['game_id']} | {rep['outcome']} | Score {rep['final_score']} | {len(rep.get('telemetry_moves', []))} moves", size=11, color=TEXT_MUTED))
            if not replay_col.controls:
                replay_col.controls.append(ft.Text("No saved match replays yet.", size=11, color=TEXT_MUTED))

            self.page.update()

        self.page.run_task(_load_library_and_arena)
        return ft.Column(
            expand=True,
            scroll=ft.ScrollMode.AUTO,
            spacing=12,
            controls=[
                ft.Text("My Library", size=17, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                lib_col,
                ft.Text("Live Tournaments", size=15, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                tourney_col,
                glass_card(content=ft.Column(spacing=6, controls=[ft.Text("Saved Match Replays", size=13, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY), replay_col])),
            ],
        )

    async def _refresh_profile_and_rerender(self) -> None:
        await self._refresh_profile()
        self.render_shell()

    # ========================================================================
    # TAB 3: FULL-WIDTH MOBILE PURE-TEXT COMMS
    # ========================================================================

    def _build_comms_tab(self, host: ft.Container) -> ft.Control:
        chips_row = ft.Row(scroll=ft.ScrollMode.AUTO, spacing=6)
        feed_col = ft.Column(expand=True, scroll=ft.ScrollMode.AUTO, spacing=6)
        msg_input = ft.TextField(hint_text="Pure text message (no emojis)...", expand=True, bgcolor=BG_SURFACE, border_color=BORDER_SUBTLE, height=44)

        async def _load_comms() -> None:
            f_res = await self._api_get(f"/api/v2/social/friends/{self.player['username']}")
            friends: list[str] = []
            for fs in (f_res.get("friendships") or []):
                if fs.get("status") == "ACCEPTED":
                    other = fs["addressee_username"] if fs["requester_username"] == self.player["username"] else fs["requester_username"]
                    friends.append(other)

            chips_row.controls.clear()

            def _select_channel(ch: str, peer: str | None) -> None:
                self.comms_channel = ch
                self.comms_peer = peer
                self.page.run_task(_load_comms)

            chips_row.controls.append(
                ft.Button(
                    "Global Lounge",
                    bgcolor=NEON_EMERALD if self.comms_channel == "GLOBAL" else BG_ELEVATED,
                    color=BG_OBSIDIAN if self.comms_channel == "GLOBAL" else TEXT_PRIMARY,
                    on_click=lambda _e: _select_channel("GLOBAL", None),
                )
            )
            for fname in friends:
                active = self.comms_channel == "DM" and self.comms_peer == fname
                chips_row.controls.append(
                    ft.Button(
                        f"DM: {fname}",
                        bgcolor=ELECTRIC_CYAN if active else BG_ELEVATED,
                        color=BG_OBSIDIAN if active else TEXT_PRIMARY,
                        on_click=lambda _e, fn=fname: _select_channel("DM", fn),
                    )
                )

            m_res = await self._api_get(
                "/api/v2/comms/messages",
                params={"channel_type": self.comms_channel, "username": self.player["username"], "peer_username": self.comms_peer},
            )
            feed_col.controls.clear()
            for m in (m_res.get("messages") or []):
                is_me = m["sender_username"] == self.player["username"]
                feed_col.controls.append(
                    ft.Container(
                        padding=safe_padding(all_val=8),
                        bgcolor=BG_ELEVATED if is_me else BG_SURFACE,
                        border=safe_border(NEON_EMERALD if is_me else BORDER_SUBTLE),
                        border_radius=8,
                        content=ft.Column(
                            spacing=2,
                            controls=[
                                ft.Text(m["sender_username"], size=11, weight=ft.FontWeight.BOLD, color=ELECTRIC_CYAN if is_me else GOLD_ACCENT),
                                ft.Text(m["body"], size=13, color=TEXT_PRIMARY),
                            ],
                        ),
                    )
                )
            if not feed_col.controls:
                feed_col.controls.append(ft.Text("No messages in this channel yet.", size=12, color=TEXT_MUTED))
            self.page.update()

        async def _send_msg() -> None:
            txt = (msg_input.value or "").strip()
            if not txt:
                return
            res = await self._api_post(
                "/api/v2/comms/send",
                {
                    "channel_type": self.comms_channel,
                    "sender_username": self.player["username"],
                    "recipient_username": self.comms_peer,
                    "body": txt,
                },
            )
            if res.get("ok"):
                msg_input.value = ""
                await _load_comms()
            else:
                self._notify(f"Comms: {res.get('error')}", DANGER_RED)

        self.page.run_task(_load_comms)
        return ft.Column(
            expand=True,
            spacing=8,
            controls=[
                chips_row,
                glass_card(expand=True, padding=10, content=feed_col),
                ft.Row(
                    spacing=8,
                    controls=[
                        msg_input,
                        ft.IconButton(icon=ft.Icons.SEND_ROUNDED, icon_color=BG_OBSIDIAN, bgcolor=NEON_EMERALD, on_click=lambda _e: self.page.run_task(_send_msg)),
                    ],
                ),
            ],
        )

    # ========================================================================
    # TAB 4: SOCIAL (USERNAME SEARCH, FRIENDS, AI GHOST CHALLENGE)
    # ========================================================================

    def _build_social_tab(self, host: ft.Container) -> ft.Control:
        search_tf = ft.TextField(hint_text="Search by exact Username...", expand=True, bgcolor=BG_SURFACE, border_color=BORDER_SUBTLE, height=42)
        search_col = ft.Column(spacing=6)
        friends_col = ft.Column(spacing=6)

        async def _search() -> None:
            q = (search_tf.value or "").strip()
            if not q:
                return
            res = await self._api_get("/api/v2/social/search", params={"q": q})
            search_col.controls.clear()
            for row in (res.get("players") or []):
                if row["username"] == self.player["username"]:
                    continue

                async def _add_friend(target: str = row["username"]) -> None:
                    f_res = await self._api_post("/api/v2/social/request", {"requester_username": self.player["username"], "addressee_username": target})
                    self._notify(f"Friend request sent to {target}" if f_res.get("ok") else f"Error: {f_res.get('error')}", NEON_EMERALD)

                search_col.controls.append(
                    ft.Row(
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        controls=[
                            ft.Text(f"{row['username']} (ELO {row['elo_rating']}) • {row['presence_status']}", size=12, color=TEXT_PRIMARY),
                            ft.Button("Add", bgcolor=NEON_EMERALD, color=BG_OBSIDIAN, on_click=lambda _e, fn=_add_friend: self.page.run_task(fn)),
                        ],
                    )
                )
            if not search_col.controls:
                search_col.controls.append(ft.Text("No matching players found.", size=11, color=TEXT_MUTED))
            self.page.update()

        async def _load_friends() -> None:
            res = await self._api_get(f"/api/v2/social/friends/{self.player['username']}")
            friends_col.controls.clear()
            for fs in (res.get("friendships") or []):
                st = fs["status"]
                is_incoming = fs["addressee_username"] == self.player["username"] and st == "PENDING"
                other = fs["requester_username"] if fs["requester_username"] != self.player["username"] else fs["addressee_username"]

                if is_incoming:
                    async def _respond(req_u: str = other, act: str = "ACCEPT") -> None:
                        await self._api_post("/api/v2/social/respond", {"username": self.player["username"], "requester_username": req_u, "action": act})
                        await _load_friends()

                    friends_col.controls.append(
                        ft.Row(
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                            controls=[
                                ft.Text(f"Request from {other}", size=12, color=GOLD_ACCENT),
                                ft.Row([
                                    ft.Button("Accept", bgcolor=NEON_EMERALD, color=BG_OBSIDIAN, on_click=lambda _e, fn=_respond: self.page.run_task(fn)),
                                    ft.TextButton("Decline", on_click=lambda _e, u=other: self.page.run_task(lambda: _respond(u, "DECLINE"))),
                                ], spacing=4),
                            ],
                        )
                    )
                elif st == "ACCEPTED":
                    friends_col.controls.append(
                        ft.Row(
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                            controls=[
                                ft.Text(f"{other} • Friend", size=12, color=TEXT_PRIMARY),
                                ft.OutlinedButton("DM", on_click=lambda _e, u=other: self._jump_to_dm(u)),
                            ],
                        )
                    )
            if not friends_col.controls:
                friends_col.controls.append(ft.Text("No friends yet. Search by Username above.", size=11, color=TEXT_MUTED))
            self.page.update()

        self.page.run_task(_load_friends)
        return ft.Column(
            expand=True,
            scroll=ft.ScrollMode.AUTO,
            spacing=12,
            controls=[
                glass_card(
                    content=ft.Column(
                        spacing=8,
                        controls=[
                            ft.Text("Find Players by Username", size=14, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                            ft.Row([search_tf, ft.Button("Search", bgcolor=ELECTRIC_CYAN, color=BG_OBSIDIAN, on_click=lambda _e: self.page.run_task(_search))], spacing=8),
                            search_col,
                        ],
                    )
                ),
                glass_card(content=ft.Column(spacing=6, controls=[ft.Text("Friends & Requests", size=14, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY), friends_col])),
            ],
        )

    def _jump_to_dm(self, peer: str) -> None:
        self.comms_channel = "DM"
        self.comms_peer = peer
        self.active_tab = 3
        self.render_shell()

    # ========================================================================
    # TAB 5: PROFILE & CUSTOM BADGES
    # ========================================================================

    def _build_profile_tab(self, host: ft.Container) -> ft.Control:
        p = self.player or {}
        badges_col = ft.Column(spacing=8)
        email_tf = ft.TextField(label="Recovery Email", value=p.get("recovery_email") or "", border_color=BORDER_SUBTLE, bgcolor=BG_OBSIDIAN)
        pw_tf = ft.TextField(label="Current Password (to update email)", password=True, border_color=BORDER_SUBTLE, bgcolor=BG_OBSIDIAN)

        async def _load_badges() -> None:
            res = await self._api_get(f"/api/v2/badges/{p['username']}")
            badges_col.controls.clear()
            rows = res.get("badges", []) if res.get("ok") else []
            eq_id = res.get("equipped_badge_id")
            if not rows:
                badges_col.controls.append(ft.Text("No Badge Equipped — Operator has not assigned any badges yet.", size=12, color=TEXT_MUTED))
            else:
                for row in rows:
                    b = row.get("badge") or {}
                    bid = row["badge_id"]
                    is_eq = bid == eq_id

                    async def _equip(target_bid: str = bid) -> None:
                        e_res = await self._api_post("/api/v2/badges/equip", {"username": p["username"], "badge_id": target_bid})
                        if e_res.get("ok"):
                            self.player["equipped_badge_id"] = target_bid
                            self.equipped_badge = b
                            self._notify(f"Equipped badge: {b.get('name')}", NEON_EMERALD)
                            self.render_shell()

                    badges_col.controls.append(
                        ft.Row(
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                            controls=[
                                ft.Row([ft.Icon(safe_icon_lookup(b.get("icon_name"), ft.Icons.VERIFIED_ROUNDED), color=b.get("accent_color", NEON_EMERALD)), ft.Text(b.get("name", "Badge"), size=13, color=TEXT_PRIMARY)], spacing=8),
                                ft.Button("Equipped" if is_eq else "Equip", disabled=is_eq, bgcolor=BG_ELEVATED if is_eq else NEON_EMERALD, color=TEXT_MUTED if is_eq else BG_OBSIDIAN, on_click=lambda _e, fn=_equip: self.page.run_task(fn)),
                            ],
                        )
                    )
            self.page.update()

        async def _update_email() -> None:
            res = await self._api_post("/api/v2/auth/bind-email", {"username": p["username"], "password": pw_tf.value or "", "recovery_email": email_tf.value or ""})
            self._notify("Recovery email updated!" if res.get("ok") else f"Error: {res.get('error')}", NEON_EMERALD if res.get("ok") else DANGER_RED)

        self.page.run_task(_load_badges)
        badge_name = (self.equipped_badge or {}).get("name") or "No Badge Equipped"

        return ft.Column(
            expand=True,
            scroll=ft.ScrollMode.AUTO,
            spacing=12,
            controls=[
                glass_card(
                    glow=True,
                    glow_color=ELECTRIC_CYAN,
                    content=ft.Column(
                        spacing=6,
                        controls=[
                            ft.Text(p.get("username", ""), size=20, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                            ft.Text(f"Equipped Badge: {badge_name}", size=12, color=NEON_EMERALD),
                            ft.Text(f"ELO: {p.get('elo_rating', 1000)}  |  XP: {p.get('xp', 0)}  |  Secret Code: {p.get('secret_code_display', 'XXXX-XXXX-XXXX-XXXX')}", size=12, color=TEXT_MUTED),
                        ],
                    ),
                ),
                glass_card(content=ft.Column(spacing=8, controls=[ft.Text("Custom Badges", size=14, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY), badges_col])),
                glass_card(
                    content=ft.Column(
                        spacing=8,
                        controls=[
                            ft.Text("Account Recovery Email", size=14, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                            email_tf,
                            pw_tf,
                            ft.Button("Save Recovery Email", bgcolor=ELECTRIC_CYAN, color=BG_OBSIDIAN, on_click=lambda _e: self.page.run_task(_update_email)),
                        ],
                    )
                ),
            ],
        )

    # ========================================================================
    # TAB 6: STEALTH OPERATOR CONTROL DECK (is_operator == True ONLY)
    # ========================================================================

    def _build_operator_tab(self, host: ft.Container) -> ft.Control:
        op_user = (self.player or {}).get("username", "")

        # 1. Diamond Treasury Vault controls
        t_target = ft.TextField(label="Target Username", border_color=BORDER_SUBTLE, bgcolor=BG_OBSIDIAN)
        t_target_info = ft.Text("Lookup player to verify current Diamond balance.", size=11, color=TEXT_MUTED)
        t_action = ft.Dropdown(
            label="Action Type",
            value="GRANT",
            options=[ft.dropdown.Option("GRANT", "GRANT (+)"), ft.dropdown.Option("CLAWBACK", "CLAWBACK (-)")],
            border_color=BORDER_SUBTLE,
            bgcolor=BG_OBSIDIAN,
        )
        t_amount = ft.TextField(label="Diamond Amount", keyboard_type=ft.KeyboardType.NUMBER, border_color=BORDER_SUBTLE, bgcolor=BG_OBSIDIAN)
        t_note = ft.TextField(label="Payment / Audit Reference Note", border_color=BORDER_SUBTLE, bgcolor=BG_OBSIDIAN)
        t_op_pw = ft.TextField(label="Operator Password", password=True, border_color=BORDER_SUBTLE, bgcolor=BG_OBSIDIAN)
        t_phrase = ft.TextField(label="Confirmation Phrase (CONFIRM <USERNAME>)", border_color=BORDER_SUBTLE, bgcolor=BG_OBSIDIAN)
        audit_col = ft.Column(spacing=4)

        async def _lookup_target() -> None:
            res = await self._api_get("/api/v2/ledger/" + (t_target.value or "").strip())
            if res.get("ok"):
                t_target_info.value = f"Verified: {res['username']} | Diamonds: {res['diamonds']:,} | Gold: {res['gold_coins']:,}"
                t_target_info.color = NEON_EMERALD
            else:
                t_target_info.value = f"Lookup failed: {res.get('error')}"
                t_target_info.color = DANGER_RED
            self.page.update()

        async def _execute_treasury() -> None:
            try:
                raw_amt = abs(int((t_amount.value or "0").strip()))
            except ValueError:
                self._notify("Enter a valid integer Diamond amount.", DANGER_RED)
                return
            signed_amt = raw_amt if t_action.value == "GRANT" else -raw_amt
            res = await self._api_post(
                "/api/v2/operator/treasury/transfer",
                {
                    "operator_username": op_user,
                    "operator_password": t_op_pw.value or "",
                    "confirmation_phrase": t_phrase.value or "",
                    "target_username": (t_target.value or "").strip(),
                    "amount": signed_amt,
                    "reference_note": (t_note.value or "").strip(),
                    "idempotency_key": f"op-{uuid.uuid4().hex[:14]}",
                },
            )
            if res.get("ok"):
                self._notify(f"Treasury transfer complete! New balance: {res['balance_after']:,}", NEON_EMERALD)
                await _load_audit()
            else:
                self._notify(f"Treasury blocked: {res.get('error')}", DANGER_RED)

        async def _load_audit() -> None:
            res = await self._api_get("/api/v2/operator/ledger/audit", params={"operator_username": op_user})
            audit_col.controls.clear()
            for tx in (res.get("diamond_ledger") or [])[:12]:
                audit_col.controls.append(ft.Text(f"{tx['username']} | {tx['tx_type']} | {tx['amount']:+d} -> {tx['balance_after']} | {tx['reference_note']}", size=10, color=TEXT_MUTED))
            self.page.update()

        # 2. OTA Game Publisher controls
        g_id = ft.TextField(label="game_id (slug)", border_color=BORDER_SUBTLE, bgcolor=BG_OBSIDIAN)
        g_title = ft.TextField(label="Game Title", border_color=BORDER_SUBTLE, bgcolor=BG_OBSIDIAN)
        g_curr = ft.Dropdown(
            label="Currency",
            value="FREE",
            options=[ft.dropdown.Option("FREE"), ft.dropdown.Option("GOLD"), ft.dropdown.Option("DIAMOND")],
            border_color=BORDER_SUBTLE,
            bgcolor=BG_OBSIDIAN,
        )
        g_price = ft.TextField(label="Price", value="0", keyboard_type=ft.KeyboardType.NUMBER, border_color=BORDER_SUBTLE, bgcolor=BG_OBSIDIAN)
        g_intro_json = ft.TextField(label="intro_manifest JSON", value='{"accent_color":"#00FF88","subtitle":"QDOT OTA TITLE"}', multiline=True, border_color=BORDER_SUBTLE, bgcolor=BG_OBSIDIAN)
        g_pkg_json = ft.TextField(label="package_manifest JSON", value='{"mode":"python"}', multiline=True, border_color=BORDER_SUBTLE, bgcolor=BG_OBSIDIAN)
        g_code = ft.TextField(label="package_code (Python)", multiline=True, min_lines=3, border_color=BORDER_SUBTLE, bgcolor=BG_OBSIDIAN)

        async def _publish_game() -> None:
            try:
                intro_m = json.loads(g_intro_json.value or "{}")
                pkg_m = json.loads(g_pkg_json.value or "{}")
                price_i = int(g_price.value or "0")
            except Exception as exc:
                self._notify(f"JSON/Price error: {exc}", DANGER_RED)
                return

            res = await self._api_post(
                "/api/v2/operator/store/publish",
                {
                    "operator_username": op_user,
                    "game_id": (g_id.value or "").strip(),
                    "title": (g_title.value or "").strip(),
                    "currency_type": g_curr.value or "FREE",
                    "price": price_i,
                    "intro_manifest": intro_m,
                    "package_manifest": pkg_m,
                    "package_code": g_code.value or "",
                },
            )
            self._notify("OTA Game published!" if res.get("ok") else f"Publish error: {res.get('error')}", NEON_EMERALD if res.get("ok") else DANGER_RED)

        # 3. Custom Badge Manager
        b_name = ft.TextField(label="Badge Name", border_color=BORDER_SUBTLE, bgcolor=BG_OBSIDIAN)
        b_icon = ft.TextField(label="ft.Icons Name (e.g. VERIFIED_ROUNDED)", value="VERIFIED_ROUNDED", border_color=BORDER_SUBTLE, bgcolor=BG_OBSIDIAN)
        b_color = ft.TextField(label="Accent Hex", value="#00FF88", border_color=BORDER_SUBTLE, bgcolor=BG_OBSIDIAN)
        b_assign_user = ft.TextField(label="Target Username", border_color=BORDER_SUBTLE, bgcolor=BG_OBSIDIAN)
        b_assign_id = ft.TextField(label="Badge UUID", border_color=BORDER_SUBTLE, bgcolor=BG_OBSIDIAN)

        async def _create_badge() -> None:
            res = await self._api_post(
                "/api/v2/operator/badges/create",
                {"operator_username": op_user, "name": b_name.value or "", "icon_name": b_icon.value or "VERIFIED_ROUNDED", "accent_color": b_color.value or "#00FF88"},
            )
            if res.get("ok"):
                b_assign_id.value = res["badge"]["badge_id"]
                self._notify(f"Badge created: {res['badge']['badge_id']}", NEON_EMERALD)
                self.page.update()
            else:
                self._notify(f"Badge error: {res.get('error')}", DANGER_RED)

        async def _assign_badge(act: str) -> None:
            res = await self._api_post(
                "/api/v2/operator/badges/assign",
                {"operator_username": op_user, "target_username": b_assign_user.value or "", "badge_id": b_assign_id.value or "", "action": act},
            )
            self._notify(f"Badge {act} complete!" if res.get("ok") else f"Error: {res.get('error')}", NEON_EMERALD if res.get("ok") else DANGER_RED)

        # 4. Broadcast, Snapshot Export & Restore (Zero FilePicker)
        bc_tf = ft.TextField(label="Global Broadcast Banner", border_color=BORDER_SUBTLE, bgcolor=BG_OBSIDIAN)
        mod_user = ft.TextField(label="Moderate Username", border_color=BORDER_SUBTLE, bgcolor=BG_OBSIDIAN)

        async def _push_broadcast() -> None:
            res = await self._api_post("/api/v2/operator/broadcast", {"operator_username": op_user, "banner_text": bc_tf.value or ""})
            self._notify("Broadcast updated!" if res.get("ok") else f"Error: {res.get('error')}", ELECTRIC_CYAN)

        async def _moderate(act: str) -> None:
            res = await self._api_post("/api/v2/operator/moderation", {"operator_username": op_user, "target_username": mod_user.value or "", "action": act})
            self._notify(f"Moderation {act} applied!" if res.get("ok") else f"Error: {res.get('error')}", GOLD_ACCENT)

        async def _export_snapshot() -> None:
            res = await self._api_get("/api/v2/operator/snapshot/export", params={"operator_username": op_user})
            if res.get("ok"):
                raw = json.dumps(res["snapshot"], indent=2)
                self._copy_text(raw, "Full Cloud Snapshot JSON copied!")

        def _open_restore_modal(_e: Any) -> None:
            snap_tf = ft.TextField(label="Paste Snapshot JSON", multiline=True, min_lines=5, border_color=BORDER_SUBTLE, bgcolor=BG_OBSIDIAN)
            pw_tf = ft.TextField(label="Operator Password", password=True, border_color=BORDER_SUBTLE, bgcolor=BG_OBSIDIAN)

            async def _do_restore() -> None:
                try:
                    snap_obj = json.loads(snap_tf.value or "{}")
                except Exception as exc:
                    self._notify(f"Invalid JSON: {exc}", DANGER_RED)
                    return
                res = await self._api_post("/api/v2/operator/snapshot/restore", {"operator_username": op_user, "operator_password": pw_tf.value or "", "snapshot": snap_obj})
                safe_dialog_close(self.page)
                self._notify("Snapshot restored!" if res.get("ok") else f"Restore error: {res.get('error')}", NEON_EMERALD if res.get("ok") else DANGER_RED)

            dlg = ft.AlertDialog(
                modal=True,
                bgcolor=BG_SURFACE,
                title=ft.Text("Restore Cloud Snapshot", color=TEXT_PRIMARY),
                content=ft.Column(tight=True, spacing=8, controls=[snap_tf, pw_tf]),
                actions=[
                    ft.TextButton("Cancel", on_click=lambda _ev: safe_dialog_close(self.page)),
                    ft.Button("Restore", bgcolor=DANGER_RED, color=TEXT_PRIMARY, on_click=lambda _ev: self.page.run_task(_do_restore)),
                ],
            )
            safe_dialog_open(self.page, dlg)

        self.page.run_task(_load_audit)

        return ft.Column(
            expand=True,
            scroll=ft.ScrollMode.AUTO,
            spacing=12,
            controls=[
                glass_card(
                    glow=True,
                    glow_color=DIAMOND_CYAN,
                    content=ft.Column(
                        spacing=8,
                        controls=[
                            ft.Text("Operator Diamond Treasury Vault", size=15, weight=ft.FontWeight.BOLD, color=DIAMOND_CYAN),
                            ft.Row([t_target, ft.Button("Verify", bgcolor=ELECTRIC_CYAN, color=BG_OBSIDIAN, on_click=lambda _e: self.page.run_task(_lookup_target))], spacing=6),
                            t_target_info,
                            t_action,
                            t_amount,
                            t_note,
                            t_op_pw,
                            t_phrase,
                            ft.Button("Execute Verified Transfer", bgcolor=DIAMOND_CYAN, color=BG_OBSIDIAN, on_click=lambda _e: self.page.run_task(_execute_treasury)),
                            ft.Text("Recent Immutable Diamond Audit:", size=11, color=TEXT_PRIMARY, weight=ft.FontWeight.BOLD),
                            audit_col,
                        ],
                    ),
                ),
                glass_card(
                    content=ft.Column(
                        spacing=8,
                        controls=[
                            ft.Text("OTA Game & Store Publisher", size=15, weight=ft.FontWeight.BOLD, color=NEON_EMERALD),
                            g_id,
                            g_title,
                            ft.Row([g_curr, g_price], spacing=8),
                            g_intro_json,
                            g_pkg_json,
                            g_code,
                            ft.Button("Publish OTA Package", bgcolor=NEON_EMERALD, color=BG_OBSIDIAN, on_click=lambda _e: self.page.run_task(_publish_game)),
                        ],
                    )
                ),
                glass_card(
                    content=ft.Column(
                        spacing=8,
                        controls=[
                            ft.Text("Custom Badge Manager", size=15, weight=ft.FontWeight.BOLD, color=GOLD_ACCENT),
                            b_name,
                            ft.Row([b_icon, b_color], spacing=8),
                            ft.Button("Create Badge", bgcolor=GOLD_ACCENT, color=BG_OBSIDIAN, on_click=lambda _e: self.page.run_task(_create_badge)),
                            b_assign_user,
                            b_assign_id,
                            ft.Row([
                                ft.Button("Grant Badge", bgcolor=NEON_EMERALD, color=BG_OBSIDIAN, on_click=lambda _e: self.page.run_task(lambda: _assign_badge("GRANT"))),
                                ft.OutlinedButton("Revoke Badge", on_click=lambda _e: self.page.run_task(lambda: _assign_badge("REVOKE"))),
                            ], spacing=8),
                        ],
                    )
                ),
                glass_card(
                    content=ft.Column(
                        spacing=8,
                        controls=[
                            ft.Text("Broadcast, Moderation & Snapshot Backup", size=15, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                            ft.Row([bc_tf, ft.Button("Push", bgcolor=ELECTRIC_CYAN, color=BG_OBSIDIAN, on_click=lambda _e: self.page.run_task(_push_broadcast))], spacing=6),
                            mod_user,
                            ft.Row(
                                wrap=True,
                                spacing=6,
                                controls=[
                                    ft.Button("Mute", bgcolor=GOLD_ACCENT, color=BG_OBSIDIAN, on_click=lambda _e: self.page.run_task(lambda: _moderate("MUTE"))),
                                    ft.Button("Unmute", bgcolor=BG_ELEVATED, color=TEXT_PRIMARY, on_click=lambda _e: self.page.run_task(lambda: _moderate("UNMUTE"))),
                                    ft.Button("Ban", bgcolor=DANGER_RED, color=TEXT_PRIMARY, on_click=lambda _e: self.page.run_task(lambda: _moderate("BAN"))),
                                    ft.Button("Unban", bgcolor=NEON_EMERALD, color=BG_OBSIDIAN, on_click=lambda _e: self.page.run_task(lambda: _moderate("UNBAN"))),
                                ],
                            ),
                            ft.Row(
                                wrap=True,
                                spacing=8,
                                controls=[
                                    ft.Button("Copy Snapshot JSON", icon=ft.Icons.COPY_ALL_ROUNDED, bgcolor=ELECTRIC_CYAN, color=BG_OBSIDIAN, on_click=lambda _e: self.page.run_task(_export_snapshot)),
                                    ft.OutlinedButton("Paste & Restore JSON", on_click=_open_restore_modal),
                                ],
                            ),
                        ],
                    )
                ),
            ],
        )


async def main(page: ft.Page) -> None:
    app = QDotOSApp(page)
    app.start()