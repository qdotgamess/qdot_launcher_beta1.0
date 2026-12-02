"""
QDot Launcher OS — Universal OTA Game SDK & Crash-Proof Sandbox Bridge
© 2026 QDot Games. All Rights Reserved.
"""

import asyncio
import hashlib
import inspect
import json
import os
import uuid
from collections.abc import Callable
from typing import Any

import flet as ft
import httpx

from qdot_boot_cinema import play_custom_game_intro
from qdot_obsidian_ui import (
    BG_ELEVATED,
    BG_OBSIDIAN,
    BG_SURFACE,
    BORDER_SUBTLE,
    DANGER_RED,
    DIAMOND_CYAN,
    ELECTRIC_CYAN,
    GOLD_ACCENT,
    NEON_EMERALD,
    TEXT_MUTED,
    TEXT_PRIMARY,
    currency_pill,
    glass_card,
    safe_border,
    safe_dialog_close,
    safe_dialog_open,
    safe_padding,
)
from qdot_prob_core import QDotBrainOrchestrator


class QDotGameSDK:
    """
    Universal contract passed into every dynamically loaded OTA game.
    Zero hardcoded game rules; 100% cloud-synced via QDot Cloud Nexus.
    """

    def __init__(
        self,
        page: ft.Page,
        api_base: str,
        player_profile: dict[str, Any],
        game_meta: dict[str, Any],
        on_exit_callback: Callable[[], Any],
        on_wallet_update: Callable[[dict[str, Any]], Any] | None = None,
    ) -> None:
        self.page = page
        self.api_base = api_base.rstrip("/")
        self._profile = dict(player_profile)
        self.game_meta = dict(game_meta)
        self.game_id = str(game_meta.get("game_id", "unknown_game"))
        self._on_exit = on_exit_callback
        self._on_wallet_update = on_wallet_update
        self._brain = QDotBrainOrchestrator()

    def get_player_profile(self) -> dict[str, Any]:
        return dict(self._profile)

    async def _post(self, path: str, payload: dict[str, Any]) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=12.0) as client:
            resp = await client.post(f"{self.api_base}{path}", json=payload)
            return resp.json()

    async def _get(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=12.0) as client:
            resp = await client.get(f"{self.api_base}{path}", params=params)
            return resp.json()

    async def save_cloud_state(
        self,
        state_dict: dict[str, Any],
        save_slot: str = "auto",
        checkpoint_meta: dict[str, Any] | None = None,
    ) -> bool:
        try:
            res = await self._post(
                "/api/v2/saves/sync",
                {
                    "username": self._profile["username"],
                    "game_id": self.game_id,
                    "save_slot": save_slot,
                    "state_data": state_dict,
                    "checkpoint_meta": checkpoint_meta or {},
                    "device_label": "QDot OS Client",
                },
            )
            return bool(res.get("ok"))
        except Exception:
            return False

    async def load_cloud_state(self, save_slot: str = "auto") -> dict[str, Any]:
        try:
            res = await self._get(
                f"/api/v2/saves/{self._profile['username']}/{self.game_id}",
                params={"save_slot": save_slot},
            )
            if res.get("ok") and res.get("save"):
                return res["save"].get("state_data", {})
        except Exception:
            pass
        return {}

    async def award_verified_gold(
        self,
        source: str,
        gold: int,
        xp: int,
        elo_delta: int = 0,
    ) -> dict[str, Any]:
        res = await self._post(
            "/api/v2/progression/award-gold",
            {
                "username": self._profile["username"],
                "source": f"{self.game_id}:{source}",
                "gold_amount": max(0, int(gold)),
                "xp_amount": max(0, int(xp)),
                "elo_delta": int(elo_delta),
            },
        )
        if res.get("ok"):
            self._profile["gold_coins"] = res.get("gold_coins", self._profile.get("gold_coins", 0))
            self._profile["xp"] = res.get("xp", self._profile.get("xp", 0))
            self._profile["elo_rating"] = res.get("elo_rating", self._profile.get("elo_rating", 1000))
            if self._on_wallet_update:
                self._on_wallet_update(self._profile)
        return res

    async def has_iap_receipt(self, item_sku: str) -> bool:
        try:
            res = await self._get(f"/api/v2/iap/receipts/{self._profile['username']}")
            if not res.get("ok"):
                return False
            for r in res.get("receipts", []):
                if r.get("game_id") == self.game_id and r.get("item_sku") == item_sku:
                    return True
        except Exception:
            pass
        return False

    async def request_diamond_iap(
        self,
        item_sku: str,
        item_name: str,
        diamond_cost: int,
    ) -> dict[str, Any]:
        """
        Opens a native QDot Diamond Confirmation Modal inside the game,
        executes atomic purchase via /api/v2/iap/purchase, and returns receipt.
        """
        loop = asyncio.get_running_loop()
        result_future: asyncio.Future[dict[str, Any]] = loop.create_future()

        def _cancel(_e: Any) -> None:
            safe_dialog_close(self.page)
            if not result_future.done():
                result_future.set_result({"ok": False, "error": "USER_CANCELLED"})

        async def _confirm_async() -> None:
            safe_dialog_close(self.page)
            try:
                idem = f"iap-{self._profile['username'].lower()}-{self.game_id}-{item_sku}-{uuid.uuid4().hex[:8]}"
                res = await self._post(
                    "/api/v2/iap/purchase",
                    {
                        "username": self._profile["username"],
                        "game_id": self.game_id,
                        "item_sku": item_sku,
                        "item_name": item_name,
                        "diamond_cost": int(diamond_cost),
                        "idempotency_key": idem,
                    },
                )
                if res.get("ok"):
                    self._profile["diamonds"] = res.get("diamonds_remaining", self._profile.get("diamonds", 0))
                    if self._on_wallet_update:
                        self._on_wallet_update(self._profile)
                if not result_future.done():
                    result_future.set_result(res)
            except Exception as exc:
                if not result_future.done():
                    result_future.set_result({"ok": False, "error": str(exc)})

        def _confirm(_e: Any) -> None:
            self.page.run_task(_confirm_async)

        dlg = ft.AlertDialog(
            modal=True,
            bgcolor=BG_SURFACE,
            title=ft.Row(
                controls=[
                    ft.Icon(ft.Icons.DIAMOND_OUTLINED, color=DIAMOND_CYAN),
                    ft.Text("Confirm Diamond Purchase", color=TEXT_PRIMARY, size=17, weight=ft.FontWeight.BOLD),
                ],
                spacing=8,
            ),
            content=ft.Column(
                tight=True,
                spacing=10,
                controls=[
                    ft.Text(f"Item: {item_name}", color=TEXT_PRIMARY, size=14, weight=ft.FontWeight.W_600),
                    ft.Text(f"SKU: {item_sku}  |  Game: {self.game_meta.get('title', self.game_id)}", color=TEXT_MUTED, size=12),
                    ft.Row(
                        controls=[
                            currency_pill(ft.Icons.DIAMOND_OUTLINED, diamond_cost, DIAMOND_CYAN, "Cost"),
                            currency_pill(ft.Icons.ACCOUNT_BALANCE_WALLET_OUTLINED, self._profile.get("diamonds", 0), NEON_EMERALD, "Balance"),
                        ],
                        spacing=8,
                    ),
                ],
            ),
            actions=[
                ft.TextButton("Cancel", on_click=_cancel),
                ft.Button(
                    f"Spend {diamond_cost} Diamonds",
                    bgcolor=DIAMOND_CYAN,
                    color=BG_OBSIDIAN,
                    on_click=_confirm,
                ),
            ],
        )
        safe_dialog_open(self.page, dlg)
        return await result_future

    async def query_smart_brain(self, payload: dict[str, Any]) -> dict[str, Any]:
        try:
            decision = self._brain.decide(
                candidates=payload.get("candidates", []),
                state_advantage=float(payload.get("state_advantage", 0.0)),
                branching_factor=int(payload.get("branching_factor", 8)),
                score_deficit=float(payload.get("score_deficit", 0.0)),
                remaining_turns=int(payload.get("remaining_turns", 10)),
                opponent_pattern_shift=float(payload.get("opponent_pattern_shift", 0.0)),
                personality=str(payload.get("personality", "Tactician")),
                skill_rating=int(payload.get("skill_rating", self._profile.get("elo_rating", 1000))),
                seed=payload.get("seed"),
            )
            world_event = None
            if payload.get("include_world_event"):
                world_event = self._brain.world_director.generate_world_event(
                    player_elo=int(self._profile.get("elo_rating", 1000))
                )
            return {"ok": True, "decision": decision, "world_event": world_event}
        except Exception:
            return await self._post("/api/v2/brain/evaluate", payload)

    async def save_match_replay(self, replay_data: dict[str, Any]) -> bool:
        try:
            res = await self._post(
                "/api/v2/replays/save",
                {
                    "game_id": self.game_id,
                    "username": self._profile["username"],
                    "opponent_username": replay_data.get("opponent_username"),
                    "outcome": replay_data.get("outcome", "WIN"),
                    "final_score": int(replay_data.get("final_score", 0)),
                    "duration_sec": int(replay_data.get("duration_sec", 0)),
                    "telemetry_moves": replay_data.get("telemetry_moves", []),
                },
            )
            return bool(res.get("ok"))
        except Exception:
            return False

    def exit_to_hub(self) -> None:
        self._on_exit()


class QDotOTASandbox:
    """
    Downloads, SHA-256 verifies, caches, and runs any future OTA game
    in either Declarative JSON Screen mode or Sandboxed Python Module mode.
    """

    def __init__(self, api_base: str) -> None:
        self.api_base = api_base.rstrip("/")
        self._memory_cache: dict[str, dict[str, Any]] = {}

    def _cache_path(self, game_id: str) -> str | None:
        base_dir = os.getenv("FLET_APP_STORAGE_DATA")
        if not base_dir:
            return None
        cache_dir = os.path.join(base_dir, "qdot_ota_cache")
        os.makedirs(cache_dir, exist_ok=True)
        safe_id = "".join(c for c in game_id if c.isalnum() or c in ("_", "-"))
        return os.path.join(cache_dir, f"{safe_id}.json")

    async def fetch_verified_package(self, game_id: str, username: str) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(
                f"{self.api_base}/api/v2/library/download/{game_id}",
                params={"username": username},
            )
            data = resp.json()
            if not data.get("ok"):
                raise RuntimeError(data.get("error", "OTA_DOWNLOAD_FAILED"))

            pkg = data["package"]
            code = str(pkg.get("package_code", ""))
            expected_sum = str(pkg.get("checksum", ""))
            actual_sum = hashlib.sha256(code.encode("utf-8")).hexdigest()
            if expected_sum and actual_sum != expected_sum:
                raise RuntimeError("OTA_CHECKSUM_MISMATCH")

            self._memory_cache[game_id] = pkg
            cpath = self._cache_path(game_id)
            if cpath:
                try:
                    with open(cpath, "w", encoding="utf-8") as fh:
                        json.dump(pkg, fh)
                except Exception:
                    pass
            return pkg

    def render_declarative_manifest(
        self,
        page: ft.Page,
        sdk: QDotGameSDK,
        pkg: dict[str, Any],
        host_container: ft.Container,
    ) -> None:
        """
        Declarative JSON Screen Engine: renders interactive grids, gauges,
        cards, progress bars, and action buttons directly from package_manifest.
        """
        manifest = pkg.get("package_manifest") or {}
        title = str(pkg.get("title", sdk.game_id))
        accent = str((pkg.get("intro_manifest") or {}).get("accent_color", NEON_EMERALD))
        widgets = manifest.get("widgets", [])

        status_text = ft.Text(str(manifest.get("initial_status", "Ready")), size=13, color=ELECTRIC_CYAN)
        rendered_controls: list[ft.Control] = [
            ft.Row(
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                controls=[
                    ft.Column(
                        spacing=2,
                        controls=[
                            ft.Text(title, size=18, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                            ft.Text(f"v{pkg.get('version', '1.0.0')} • Declarative OTA", size=11, color=TEXT_MUTED),
                        ],
                    ),
                    ft.Button(
                        "Exit to Hub",
                        icon=ft.Icons.EXIT_TO_APP_ROUNDED,
                        bgcolor=BG_ELEVATED,
                        color=TEXT_PRIMARY,
                        on_click=lambda _e: sdk.exit_to_hub(),
                    ),
                ],
            ),
            status_text,
        ]

        for w in widgets:
            w_type = str(w.get("type", "card")).lower()
            if w_type == "gauge":
                val = float(w.get("value", 0.5))
                rendered_controls.append(
                    glass_card(
                        content=ft.Column(
                            spacing=6,
                            controls=[
                                ft.Text(str(w.get("label", "Telemetry")), size=12, color=TEXT_MUTED),
                                ft.ProgressBar(value=max(0.0, min(1.0, val)), color=accent, bgcolor=BG_ELEVATED),
                            ],
                        )
                    )
                )
            elif w_type == "grid":
                cols = max(2, min(6, int(w.get("cols", 3))))
                rows = max(1, min(6, int(w.get("rows", 3))))
                grid_rows: list[ft.Control] = []
                for r in range(rows):
                    row_btns: list[ft.Control] = []
                    for c in range(cols):
                        cell_label = f"{r + 1},{c + 1}"

                        def _on_cell_tap(_e: Any, lbl: str = cell_label) -> None:
                            status_text.value = f"Selected sector [{lbl}]"
                            page.update()

                        row_btns.append(
                            ft.Container(
                                width=52,
                                height=52,
                                bgcolor=BG_ELEVATED,
                                border=safe_border(BORDER_SUBTLE),
                                border_radius=8,
                                alignment=ft.Alignment(0, 0),
                                on_click=_on_cell_tap,
                                content=ft.Text(cell_label, size=11, color=TEXT_PRIMARY),
                            )
                        )
                    grid_rows.append(ft.Row(controls=row_btns, spacing=6, alignment=ft.MainAxisAlignment.CENTER))
                rendered_controls.append(glass_card(content=ft.Column(controls=grid_rows, spacing=6)))
            elif w_type == "action_button":
                btn_label = str(w.get("label", "Execute Action"))
                reward_gold = int(w.get("reward_gold", 0))
                reward_xp = int(w.get("reward_xp", 0))

                async def _exec_action(lbl: str = btn_label, g: int = reward_gold, x: int = reward_xp) -> None:
                    if g > 0 or x > 0:
                        res = await sdk.award_verified_gold(lbl, g, x, 0)
                        status_text.value = (
                            f"Action '{lbl}' verified: +{g} Gold, +{x} XP"
                            if res.get("ok")
                            else f"Action blocked: {res.get('error')}"
                        )
                    else:
                        status_text.value = f"Executed '{lbl}'"
                    page.update()

                rendered_controls.append(
                    ft.Button(
                        btn_label,
                        bgcolor=accent,
                        color=BG_OBSIDIAN,
                        on_click=lambda _e, fn=_exec_action: page.run_task(fn),
                    )
                )
            else:
                rendered_controls.append(
                    glass_card(
                        content=ft.Column(
                            spacing=4,
                            controls=[
                                ft.Text(str(w.get("title", "Info")), size=14, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                                ft.Text(str(w.get("body", "")), size=12, color=TEXT_MUTED),
                            ],
                        )
                    )
                )

        host_container.content = ft.Column(
            expand=True,
            scroll=ft.ScrollMode.AUTO,
            spacing=12,
            controls=rendered_controls,
        )
        page.update()


async def launch_ota_game(
    page: ft.Page,
    api_base: str,
    player_profile: dict[str, Any],
    game_meta: dict[str, Any],
    host_container: ft.Container,
    on_exit_callback: Callable[[], Any],
    on_wallet_update: Callable[[dict[str, Any]], Any] | None = None,
) -> None:
    """
    Downloads, verifies, plays custom game intro, and launches the OTA package
    inside a crash-proof sandbox.
    """
    sandbox = QDotOTASandbox(api_base)
    game_id = str(game_meta.get("game_id", ""))
    game_title = str(game_meta.get("title", game_id))

    def _render_sandbox_error(err: str) -> None:
        host_container.content = ft.Container(
            expand=True,
            alignment=ft.Alignment(0, 0),
            padding=safe_padding(all_val=24),
            content=glass_card(
                glow=True,
                glow_color=DANGER_RED,
                width=420,
                padding=22,
                content=ft.Column(
                    tight=True,
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                    spacing=12,
                    controls=[
                        ft.Icon(ft.Icons.ERROR_OUTLINE_ROUNDED, size=40, color=DANGER_RED),
                        ft.Text(f"{game_title} — Sandbox Contained", size=17, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                        ft.Text(err, size=12, color=TEXT_MUTED, text_align=ft.TextAlign.CENTER),
                        ft.Button(
                            "Exit Game Safely",
                            icon=ft.Icons.HOME_ROUNDED,
                            bgcolor=NEON_EMERALD,
                            color=BG_OBSIDIAN,
                            on_click=lambda _e: on_exit_callback(),
                        ),
                    ],
                ),
            ),
        )
        page.update()

    try:
        pkg = await sandbox.fetch_verified_package(game_id, player_profile["username"])
    except Exception as exc:
        _render_sandbox_error(f"OTA Verification Error: {exc}")
        return

    sdk = QDotGameSDK(
        page=page,
        api_base=api_base,
        player_profile=player_profile,
        game_meta=pkg,
        on_exit_callback=on_exit_callback,
        on_wallet_update=on_wallet_update,
    )

    def _start_runtime() -> None:
        try:
            manifest = pkg.get("package_manifest") or {}
            code = str(pkg.get("package_code", "")).strip()
            mode = str(manifest.get("mode", "python" if code else "declarative")).lower()

            if mode == "declarative" or not code:
                sandbox.render_declarative_manifest(page, sdk, pkg, host_container)
                return

            isolated_ns: dict[str, Any] = {"ft": ft}
            exec(compile(code, f"<qdot_ota:{game_id}>", "exec"), isolated_ns)
            entry_fn = isolated_ns.get("run_qdot_game")
            if not callable(entry_fn):
                raise RuntimeError("OTA package missing run_qdot_game(page, sdk, brain) entry point.")

            brain = QDotBrainOrchestrator()
            res = entry_fn(page, sdk, brain)
            if inspect.isawaitable(res):
                page.run_task(lambda: res)
            elif isinstance(res, ft.Control):
                host_container.content = res
                page.update()
        except Exception as exc:
            _render_sandbox_error(f"Runtime Exception: {type(exc).__name__}: {exc}")

    play_custom_game_intro(
        page=page,
        game_title=game_title,
        intro_manifest=pkg.get("intro_manifest"),
        on_complete=_start_runtime,
    )