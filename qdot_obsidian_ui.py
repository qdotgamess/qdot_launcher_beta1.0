"""
QDot Launcher OS — Obsidian Dark-Neon Design System & Flet 1.1.4 Compatibility Shield
© 2026 QDot Games. All Rights Reserved.
Support & Diamond Top-Up Verification: contact.qdotgames@gmail.com
"""

from collections.abc import Callable
from typing import Any

import flet as ft

# ============================================================================
# OBSIDIAN DARK-NEON DESIGN TOKENS
# ============================================================================

BG_OBSIDIAN = "#04060A"
BG_SURFACE = "#0B1018"
BG_ELEVATED = "#121A26"
BORDER_SUBTLE = "#1E293B"

NEON_EMERALD = "#00FF88"
ELECTRIC_CYAN = "#00E5FF"
GOLD_ACCENT = "#FFB800"
DIAMOND_CYAN = "#38BDF8"
DANGER_RED = "#FF3B5C"
TEXT_PRIMARY = "#F0F6FC"
TEXT_MUTED = "#7D8590"

BRAND_NAME = "QDot Games"
BRAND_COPYRIGHT = "© 2026 QDot Games. All Rights Reserved."
SUPPORT_EMAIL = "contact.qdotgames@gmail.com"


# ============================================================================
# FLET 1.1.4 SAFE COMPATIBILITY HELPERS
# ============================================================================

def safe_border(color: str = BORDER_SUBTLE, width: float = 1) -> ft.Border:
    return ft.Border.all(width, color)


def safe_padding(
    all_val: float | None = None,
    left: float = 0,
    top: float = 0,
    right: float = 0,
    bottom: float = 0,
) -> ft.Padding:
    if all_val is not None:
        return ft.Padding(left=all_val, top=all_val, right=all_val, bottom=all_val)
    return ft.Padding(left=left, top=top, right=right, bottom=bottom)


def safe_dialog_open(page: ft.Page, dlg: ft.AlertDialog) -> None:
    try:
        page.show_dialog(dlg)
        page.update()
    except Exception:
        pass


def safe_dialog_close(page: ft.Page) -> None:
    try:
        page.pop_dialog()
        page.update()
    except Exception:
        pass


def safe_icon_lookup(icon_name: str | None, fallback: str = ft.Icons.SPORTS_ESPORTS) -> str:
    if not icon_name:
        return fallback
    candidate = getattr(ft.Icons, str(icon_name).strip().upper(), None)
    return candidate if candidate is not None else fallback


def glass_card(
    content: ft.Control,
    padding: float = 14,
    border_color: str = BORDER_SUBTLE,
    glow: bool = False,
    glow_color: str = NEON_EMERALD,
    bgcolor: str = BG_SURFACE,
    expand: bool = False,
    width: float | None = None,
    height: float | None = None,
    on_click: Callable | None = None,
) -> ft.Container:
    shadow = (
        [
            ft.BoxShadow(
                spread_radius=0,
                blur_radius=16,
                color=f"#33{glow_color.lstrip('#')[:6]}",
                offset=ft.Offset(0, 0),
            )
        ]
        if glow
        else None
    )
    return ft.Container(
        content=content,
        padding=safe_padding(all_val=padding),
        bgcolor=bgcolor,
        border=safe_border(glow_color if glow else border_color, width=1),
        border_radius=12,
        shadow=shadow,
        expand=expand,
        width=width,
        height=height,
        on_click=on_click,
    )


def currency_pill(
    icon: str,
    amount: int | str,
    color: str,
    label: str = "",
) -> ft.Container:
    controls: list[ft.Control] = [
        ft.Icon(icon, size=15, color=color),
        ft.Text(
            f"{amount:,}" if isinstance(amount, int) else str(amount),
            size=13,
            weight=ft.FontWeight.BOLD,
            color=TEXT_PRIMARY,
        ),
    ]
    if label:
        controls.append(ft.Text(label, size=11, color=TEXT_MUTED))

    return ft.Container(
        content=ft.Row(controls=controls, spacing=5, tight=True, vertical_alignment=ft.CrossAxisAlignment.CENTER),
        padding=safe_padding(left=10, right=10, top=5, bottom=5),
        bgcolor=BG_ELEVATED,
        border=safe_border(f"#55{color.lstrip('#')[:6]}", width=1),
        border_radius=20,
    )


# ============================================================================
# GLOBAL CRASH-PROOF ERROR BOUNDARY
# ============================================================================

def safe_view_wrapper(
    render_fn: Callable[[], ft.Control],
    on_recover: Callable[[], Any] | None = None,
    context_name: str = "Module",
) -> ft.Control:
    try:
        return render_fn()
    except Exception as exc:
        err_msg = f"{type(exc).__name__}: {exc}"

        def _handle_recover(e: ft.ControlEvent) -> None:
            if on_recover is not None:
                on_recover()

        return ft.Container(
            expand=True,
            bgcolor=BG_OBSIDIAN,
            alignment=ft.Alignment(0, 0),
            padding=safe_padding(all_val=24),
            content=glass_card(
                glow=True,
                glow_color=DANGER_RED,
                padding=24,
                width=420,
                content=ft.Column(
                    tight=True,
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                    spacing=12,
                    controls=[
                        ft.Icon(ft.Icons.SHIELD_OUTLINED, size=42, color=DANGER_RED),
                        ft.Text(
                            f"{context_name} Shielded",
                            size=18,
                            weight=ft.FontWeight.BOLD,
                            color=TEXT_PRIMARY,
                        ),
                        ft.Text(
                            "A runtime anomaly was contained without crashing QDot Launcher OS.",
                            size=13,
                            color=TEXT_MUTED,
                            text_align=ft.TextAlign.CENTER,
                        ),
                        ft.Container(
                            padding=safe_padding(all_val=10),
                            bgcolor=BG_OBSIDIAN,
                            border=safe_border(BORDER_SUBTLE),
                            border_radius=8,
                            content=ft.Text(err_msg, size=11, color=DANGER_RED, selectable=True),
                        ),
                        ft.Button(
                            "System Recovery — Return to Hub",
                            icon=ft.Icons.HOME_ROUNDED,
                            bgcolor=NEON_EMERALD,
                            color=BG_OBSIDIAN,
                            on_click=_handle_recover,
                        ),
                    ],
                ),
            ),
        )