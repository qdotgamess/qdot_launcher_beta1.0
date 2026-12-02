"""
QDot Launcher OS — Heavy Cinematic Boot & Pluggable Per-Game Intro Engine
© 2026 QDot Games. All Rights Reserved.
"""

import asyncio
import inspect
import os
from collections.abc import Callable
from typing import Any

import flet as ft

from qdot_obsidian_ui import (
    BG_ELEVATED,
    BG_OBSIDIAN,
    BG_SURFACE,
    BORDER_SUBTLE,
    BRAND_COPYRIGHT,
    ELECTRIC_CYAN,
    GOLD_ACCENT,
    NEON_EMERALD,
    TEXT_MUTED,
    TEXT_PRIMARY,
    safe_border,
    safe_icon_lookup,
    safe_padding,
)


def _remove_overlay_safely(page: ft.Page, overlay_ctrl: ft.Control) -> None:
    try:
        if overlay_ctrl in page.overlay:
            page.overlay.remove(overlay_ctrl)
        page.update()
    except Exception:
        pass


def play_permanent_launcher_intro(
    page: ft.Page,
    on_complete: Callable[[], Any],
    sync_tasks: list[Callable[[], Any]] | None = None,
) -> None:
    """
    4-Phase Heavy AAA-Style Boot Sequence (~4.0s total) with tap-to-skip
    and hard asyncio.wait_for timeout shield.
    """
    finished = {"done": False}

    laser_line = ft.Container(
        width=16,
        height=2,
        bgcolor=NEON_EMERALD,
        border_radius=2,
        animate=ft.Animation(650, ft.AnimationCurve.EASE_OUT_CUBIC),
        shadow=[ft.BoxShadow(blur_radius=14, color="#8800FF88")],
    )

    has_logo = os.path.exists("assets/icon.png")
    emblem_inner: ft.Control = (
        ft.Image(src="icon.png", width=64, height=64, fit=ft.BoxFit.CONTAIN)
        if has_logo
        else ft.Icon(ft.Icons.BOLT_ROUNDED, size=54, color=NEON_EMERALD)
    )

    emblem_crest = ft.Container(
        width=108,
        height=108,
        border_radius=28,
        bgcolor=BG_SURFACE,
        border=safe_border(NEON_EMERALD, width=1.5),
        alignment=ft.Alignment(0, 0),
        opacity=0.0,
        scale=0.82,
        animate_opacity=ft.Animation(600, ft.AnimationCurve.EASE_OUT),
        animate_scale=ft.Animation(600, ft.AnimationCurve.EASE_OUT_BACK),
        shadow=[ft.BoxShadow(blur_radius=28, color="#4400FF88")],
        content=emblem_inner,
    )

    title_text = ft.Text(
        "Q D O T   G A M E S",
        size=28,
        weight=ft.FontWeight.BOLD,
        color=TEXT_PRIMARY,
        opacity=0.0,
        animate_opacity=ft.Animation(550, ft.AnimationCurve.EASE_OUT),
    )

    subtitle_text = ft.Text(
        "CLOUD INTERACTIVE OPERATING SYSTEM",
        size=11,
        weight=ft.FontWeight.W_600,
        color=ELECTRIC_CYAN,
        opacity=0.0,
        animate_opacity=ft.Animation(550, ft.AnimationCurve.EASE_OUT),
    )

    telemetry_label = ft.Text(
        "[1/3] Initializing Secure Kernel...",
        size=12,
        color=TEXT_MUTED,
    )

    telemetry_bar = ft.ProgressBar(
        width=280,
        value=0.1,
        color=NEON_EMERALD,
        bgcolor=BG_ELEVATED,
        border_radius=6,
    )

    telemetry_box = ft.Column(
        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
        spacing=8,
        opacity=0.0,
        animate_opacity=ft.Animation(400, ft.AnimationCurve.EASE_IN),
        controls=[
            telemetry_label,
            telemetry_bar,
            ft.Text(BRAND_COPYRIGHT, size=11, color=TEXT_MUTED),
        ],
    )

    def _finish_intro(_e: Any = None) -> None:
        if finished["done"]:
            return
        finished["done"] = True
        _remove_overlay_safely(page, overlay_root)
        try:
            on_complete()
        except Exception:
            pass

    skip_btn = ft.TextButton(
        content=ft.Text("TAP TO SKIP", size=11, color=TEXT_MUTED, weight=ft.FontWeight.W_600),
        on_click=_finish_intro,
    )

    overlay_root = ft.Container(
        left=0,
        top=0,
        right=0,
        bottom=0,
        expand=True,
        bgcolor="#030407",
        opacity=1.0,
        animate_opacity=ft.Animation(400, ft.AnimationCurve.EASE_OUT),
        content=ft.Stack(
            expand=True,
            controls=[
                ft.Container(
                    expand=True,
                    alignment=ft.Alignment(0, 0),
                    padding=safe_padding(all_val=24),
                    content=ft.Column(
                        tight=True,
                        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                        spacing=14,
                        controls=[
                            emblem_crest,
                            laser_line,
                            title_text,
                            subtitle_text,
                            ft.Container(height=8),
                            telemetry_box,
                        ],
                    ),
                ),
                ft.Container(
                    right=16,
                    bottom=16,
                    content=skip_btn,
                ),
            ],
        ),
    )

    page.overlay.append(overlay_root)
    page.update()

    async def _run_sync_tasks() -> None:
        if not sync_tasks:
            return
        coros = []
        for task_fn in sync_tasks:
            try:
                res = task_fn()
                if inspect.isawaitable(res):
                    coros.append(res)
            except Exception:
                pass
        if coros:
            await asyncio.gather(*coros, return_exceptions=True)

    async def _sequence() -> None:
        sync_future = asyncio.create_task(_run_sync_tasks())
        try:
            # Phase 1: Signal Ignition
            await asyncio.sleep(0.15)
            if finished["done"]:
                return
            laser_line.width = 320
            page.update()
            await asyncio.sleep(0.75)

            # Phase 2: Official Emblem Reveal
            if finished["done"]:
                return
            emblem_crest.opacity = 1.0
            emblem_crest.scale = 1.0
            title_text.opacity = 1.0
            subtitle_text.opacity = 1.0
            page.update()
            await asyncio.sleep(0.95)

            # Phase 3: Live Cloud Handshake & Copyright
            if finished["done"]:
                return
            telemetry_box.opacity = 1.0
            telemetry_label.value = "[1/3] Initializing Secure Kernel..."
            telemetry_bar.value = 0.33
            page.update()
            await asyncio.sleep(0.60)

            if finished["done"]:
                return
            telemetry_label.value = "[2/3] Connecting Cloud Vault..."
            telemetry_bar.value = 0.68
            page.update()
            await asyncio.wait_for(sync_future, timeout=2.5)
            await asyncio.sleep(0.55)

            if finished["done"]:
                return
            telemetry_label.value = "[3/3] Calibrating Probability Core..."
            telemetry_bar.value = 1.0
            page.update()
            await asyncio.sleep(0.60)

            # Phase 4: Dissolve
            if finished["done"]:
                return
            overlay_root.opacity = 0.0
            page.update()
            await asyncio.sleep(0.35)
        except Exception:
            pass
        finally:
            if not sync_future.done():
                sync_future.cancel()
            _finish_intro()

    async def _guarded_sequence() -> None:
        try:
            await asyncio.wait_for(_sequence(), timeout=6.5)
        except Exception:
            _finish_intro()

    page.run_task(_guarded_sequence)


def play_custom_game_intro(
    page: ft.Page,
    game_title: str,
    intro_manifest: dict[str, Any] | None,
    on_complete: Callable[[], Any],
) -> None:
    """
    Pluggable Per-Game Custom Cinematic Intro Engine.
    Reads cloud intro_manifest JSON:
      - accent_color, subtitle, tagline, boot_steps, icon_name, theme_style
    """
    manifest = intro_manifest or {}
    accent = str(manifest.get("accent_color") or ELECTRIC_CYAN)
    subtitle = str(manifest.get("subtitle") or "QDOT CLOUD RUNTIME PACKAGE")
    tagline = str(manifest.get("tagline") or "Synchronizing cloud state & telemetry...")
    theme_style = str(manifest.get("theme_style") or "telemetry").lower()
    icon_ctrl = safe_icon_lookup(manifest.get("icon_name"), fallback=ft.Icons.SPORTS_ESPORTS_ROUNDED)
    boot_steps = manifest.get("boot_steps") or [
        "Verifying OTA Checksum...",
        "Restoring Cloud Save Checkpoint...",
        "Mounting Probability Core...",
    ]

    bg_map = {
        "matrix": "#020A06",
        "market": "#090704",
        "telemetry": BG_OBSIDIAN,
    }
    backdrop_color = bg_map.get(theme_style, BG_OBSIDIAN)
    finished = {"done": False}

    step_label = ft.Text(str(boot_steps[0]) if boot_steps else "Booting...", size=12, color=TEXT_MUTED)
    step_bar = ft.ProgressBar(width=260, value=0.15, color=accent, bgcolor=BG_ELEVATED, border_radius=6)

    crest = ft.Container(
        width=92,
        height=92,
        border_radius=24,
        bgcolor=BG_SURFACE,
        border=safe_border(accent, width=1.5),
        alignment=ft.Alignment(0, 0),
        scale=0.85,
        animate_scale=ft.Animation(500, ft.AnimationCurve.EASE_OUT_BACK),
        shadow=[ft.BoxShadow(blur_radius=24, color=f"#44{accent.lstrip('#')[:6]}")],
        content=ft.Icon(icon_ctrl, size=46, color=accent),
    )

    def _finish(_e: Any = None) -> None:
        if finished["done"]:
            return
        finished["done"] = True
        _remove_overlay_safely(page, overlay_root)
        try:
            on_complete()
        except Exception:
            pass

    overlay_root = ft.Container(
        left=0,
        top=0,
        right=0,
        bottom=0,
        expand=True,
        bgcolor=backdrop_color,
        content=ft.Stack(
            expand=True,
            controls=[
                ft.Container(
                    expand=True,
                    alignment=ft.Alignment(0, 0),
                    padding=safe_padding(all_val=24),
                    content=ft.Column(
                        tight=True,
                        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                        spacing=12,
                        controls=[
                            crest,
                            ft.Text(game_title.upper(), size=24, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                            ft.Text(subtitle.upper(), size=11, weight=ft.FontWeight.W_600, color=accent),
                            ft.Text(tagline, size=12, color=TEXT_MUTED, text_align=ft.TextAlign.CENTER),
                            ft.Container(height=8),
                            step_label,
                            step_bar,
                        ],
                    ),
                ),
                ft.Container(
                    right=16,
                    bottom=16,
                    content=ft.TextButton(
                        content=ft.Text("TAP TO SKIP", size=11, color=GOLD_ACCENT),
                        on_click=_finish,
                    ),
                ),
            ],
        ),
    )

    page.overlay.append(overlay_root)
    page.update()

    async def _run_game_intro() -> None:
        try:
            await asyncio.sleep(0.1)
            crest.scale = 1.0
            page.update()

            total = max(1, len(boot_steps))
            for idx, step_text in enumerate(boot_steps):
                if finished["done"]:
                    return
                step_label.value = str(step_text)
                step_bar.value = (idx + 1) / total
                page.update()
                await asyncio.sleep(0.65)

            await asyncio.sleep(0.25)
        except Exception:
            pass
        finally:
            _finish()

    async def _guarded() -> None:
        try:
            await asyncio.wait_for(_run_game_intro(), timeout=5.0)
        except Exception:
            _finish()

    page.run_task(_guarded)