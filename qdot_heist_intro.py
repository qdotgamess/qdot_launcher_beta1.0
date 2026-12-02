"""
qdot_heist_intro.py
===================
QDot Games - 9.0 second crime-noir cinematic intro (pure 2D, code generated).

Target: Flet >= 0.80.0 (1.1.4 compatible). No image assets, no emojis,
icons via ft.Icons.* only.

Timeline (absolute seconds from start)
--------------------------------------
0.0 - 2.2   The Spark in the Dark   : black, one gold / ice-cyan dot pulsing.
2.2 - 4.8   The Vault Tumbler       : three vault rings rotate in alternating
                                      directions, gold lines converge.
4.8 - 7.0   Siren Glow & Morph      : crimson / blue edge glows pulse, rings and
                                      lines fuse into the glowing Q emblem.
7.0 - 8.5   Full Logo Reveal        : emblem + "QDOT GAMES" / "PRESENTS".
8.5 - 9.0   Clean Fade-Out          : everything fades to black, then
                                      on_complete() is invoked.

Plug into the main game:

    from qdot_heist_intro import play_qdot_heist_intro

    async def after_intro():
        show_main_menu()

    page.run_task(play_qdot_heist_intro, page, after_intro)

Run standalone:

    python qdot_heist_intro.py
"""

from __future__ import annotations

import asyncio
import inspect
import math
import time
from typing import Awaitable, Callable, List, Optional, Union

import flet as ft

# --------------------------------------------------------------------------
# Palette
# --------------------------------------------------------------------------
BLACK = "#04060A"
GOLD = "#F2B705"
GOLD_SOFT = "#FFD875"
ICE = "#8FE3FF"
STEEL = "#8B97A8"
STEEL_LIGHT = "#C5CED9"
STEEL_DARK = "#4B5563"
WHITE = "#F5F7FA"
SILVER = "#9AA3AF"
CRIMSON = "#D90429"
BLUE = "#0077B6"
CLEAR = "#00000000"

# --------------------------------------------------------------------------
# Timeline (seconds)
# --------------------------------------------------------------------------
T_RINGS = 2.2
T_MORPH = 4.8
T_EMBLEM_IN = 5.2
T_RINGS_FADE = 5.4
T_TAIL = 5.9
T_CORE_SWELL = 6.4
T_REVEAL = 7.0
T_TAGLINE = 7.35
T_FADE = 8.5
T_END = 9.0

CENTER = ft.Alignment(0, 0)
TAU = 2 * math.pi

EMBLEM_BOX = 240
EMBLEM_RING = 200

CompleteCallback = Callable[[], Union[Awaitable[None], None]]


def _a(hex_color: str, opacity: float) -> str:
    """Return #AARRGGBB from #RRGGBB and an opacity 0..1."""
    return f"#{int(max(0.0, min(1.0, opacity)) * 255):02X}{hex_color[1:]}"


def _anim(ms: int, curve: ft.AnimationCurve = ft.AnimationCurve.EASE_IN_OUT) -> ft.Animation:
    return ft.Animation(duration=ms, curve=curve)


def _layer(content: ft.Control) -> ft.Container:
    """A full-screen layer with its content centred."""
    return ft.Container(expand=True, alignment=CENTER, content=content)


# --------------------------------------------------------------------------
# Intro controller
# --------------------------------------------------------------------------
class _QDotHeistIntro:
    def __init__(self, page: ft.Page) -> None:
        self.page = page
        self._alive = False
        self._t0 = 0.0
        self._skip = asyncio.Event()
        self._prev_resize = None

        self.width = float(page.width or 390)
        self.height = float(page.height or 800)

        self._build()

    # ---- time helpers ----------------------------------------------------
    def _now(self) -> float:
        return time.monotonic() - self._t0

    async def _wait_until(self, t: float) -> bool:
        """Sleep until timeline time t. Returns True if the user skipped."""
        if self._skip.is_set():
            return True
        remaining = t - self._now()
        if remaining <= 0:
            return False
        try:
            await asyncio.wait_for(self._skip.wait(), timeout=remaining)
            return True
        except asyncio.TimeoutError:
            return False

    # ---- scene construction ---------------------------------------------
    def _make_ring(
        self,
        size: int,
        main: str,
        accent: str,
        border_w: int,
        notches: int,
        notch_len: int,
    ) -> ft.Container:
        circle = ft.Container(
            width=size,
            height=size,
            border_radius=size / 2,
            border=ft.Border.all(border_w, main),
            shadow=ft.BoxShadow(
                blur_radius=18,
                spread_radius=0,
                color=_a(main, 0.35),
                offset=ft.Offset(0, 0),
            ),
        )
        inner_gap = border_w + 3
        inner = ft.Container(
            width=size - 2 * (border_w + notch_len + 8),
            height=size - 2 * (border_w + notch_len + 8),
            border_radius=size,
            border=ft.Border.all(1, _a(accent, 0.55)),
        )
        controls: List[ft.Control] = [circle, _layer(inner)]
        for i in range(notches):
            wrapper = ft.Container(
                width=size,
                height=size,
                rotate=TAU * i / notches,
                alignment=ft.Alignment(0, -1),
                padding=ft.Padding(left=0, top=inner_gap, right=0, bottom=0),
                content=ft.Container(
                    width=3 if i % 4 else 5,
                    height=notch_len if i % 4 else notch_len + 6,
                    bgcolor=accent,
                    border_radius=2,
                ),
            )
            controls.append(wrapper)

        return ft.Container(
            width=size,
            height=size,
            opacity=0,
            scale=0.5,
            rotate=0.0,
            animate_opacity=_anim(800, ft.AnimationCurve.EASE_OUT),
            animate_scale=_anim(1000, ft.AnimationCurve.EASE_OUT_CUBIC),
            animate_rotation=_anim(2600, ft.AnimationCurve.LINEAR),
            content=ft.Stack(controls=controls, width=size, height=size),
        )

    def _make_line(self, angle: float, alpha: float) -> ft.Container:
        return ft.Container(
            width=1100,
            height=2,
            rotate=angle,
            scale=1.0,
            opacity=0,
            gradient=ft.LinearGradient(
                begin=ft.Alignment(-1, 0),
                end=ft.Alignment(1, 0),
                colors=[CLEAR, _a(GOLD, alpha), CLEAR],
                stops=[0.0, 0.5, 1.0],
            ),
            animate_opacity=_anim(700, ft.AnimationCurve.EASE_OUT),
            animate_scale=_anim(2600, ft.AnimationCurve.LINEAR),
        )

    def _build(self) -> None:
        # --- sirens (edge glows) ---
        self.siren_red = ft.Container(
            expand=True,
            opacity=0,
            animate_opacity=_anim(480),
            gradient=ft.LinearGradient(
                begin=ft.Alignment(-1, 0),
                end=ft.Alignment(1, 0),
                colors=[_a(CRIMSON, 0.60), CLEAR],
                stops=[0.0, 0.5],
            ),
        )
        self.siren_blue = ft.Container(
            expand=True,
            opacity=0,
            animate_opacity=_anim(480),
            gradient=ft.LinearGradient(
                begin=ft.Alignment(1, 0),
                end=ft.Alignment(-1, 0),
                colors=[_a(BLUE, 0.60), CLEAR],
                stops=[0.0, 0.5],
            ),
        )

        # --- converging golden alignment lines ---
        self.lines = [
            self._make_line(math.pi / 4, 0.85),
            self._make_line(-math.pi / 4, 0.85),
            self._make_line(0.0, 0.45),
            self._make_line(math.pi / 2, 0.45),
        ]
        lines_stack = ft.Stack(
            controls=[_layer(line) for line in self.lines],
            expand=True,
        )

        # --- vault rings ---
        self.ring1 = self._make_ring(250, STEEL, GOLD, 5, 24, 12)
        self.ring2 = self._make_ring(190, GOLD, STEEL_LIGHT, 4, 16, 10)
        self.ring3 = self._make_ring(130, STEEL_LIGHT, GOLD, 3, 12, 8)
        self.rings = [
            (self.ring1, EMBLEM_RING / 250),
            (self.ring2, EMBLEM_RING / 190),
            (self.ring3, EMBLEM_RING / 130),
        ]
        rings_stack = ft.Stack(
            controls=[_layer(r) for r, _ in self.rings],
            expand=True,
        )

        # --- Q emblem ---
        off = (EMBLEM_BOX - EMBLEM_RING) / 2
        emblem_glow = ft.Container(
            left=off,
            top=off,
            width=EMBLEM_RING,
            height=EMBLEM_RING,
            border_radius=EMBLEM_RING / 2,
            shadow=[
                ft.BoxShadow(
                    blur_radius=46,
                    spread_radius=4,
                    color=_a(GOLD, 0.45),
                    offset=ft.Offset(0, 0),
                ),
                ft.BoxShadow(
                    blur_radius=70,
                    spread_radius=2,
                    color=_a(ICE, 0.22),
                    offset=ft.Offset(0, 0),
                ),
            ],
        )
        emblem_ring = ft.Container(
            left=off,
            top=off,
            width=EMBLEM_RING,
            height=EMBLEM_RING,
            border_radius=EMBLEM_RING / 2,
            border=ft.Border.all(12, GOLD),
        )
        emblem_rim = ft.Container(
            left=off + 12,
            top=off + 12,
            width=EMBLEM_RING - 24,
            height=EMBLEM_RING - 24,
            border_radius=EMBLEM_RING,
            border=ft.Border.all(2, _a(WHITE, 0.85)),
        )
        emblem_inner = ft.Container(
            left=off + 30,
            top=off + 30,
            width=EMBLEM_RING - 60,
            height=EMBLEM_RING - 60,
            border_radius=EMBLEM_RING,
            border=ft.Border.all(1, _a(ICE, 0.45)),
        )
        tail_angle = -math.pi / 4
        self._tail_angle = tail_angle
        self.tail = ft.Container(
            left=181,
            top=146,
            width=14,
            height=84,
            border_radius=6,
            opacity=0,
            scale=0.2,
            rotate=tail_angle - math.pi,
            gradient=ft.LinearGradient(
                begin=ft.Alignment(0, -1),
                end=ft.Alignment(0, 1),
                colors=[WHITE, GOLD],
            ),
            shadow=ft.BoxShadow(
                blur_radius=22,
                spread_radius=1,
                color=_a(GOLD, 0.55),
                offset=ft.Offset(0, 0),
            ),
            animate_opacity=_anim(900, ft.AnimationCurve.EASE_OUT),
            animate_scale=_anim(1000, ft.AnimationCurve.EASE_OUT_CUBIC),
            animate_rotation=_anim(1000, ft.AnimationCurve.EASE_OUT_CUBIC),
        )
        emblem_stage = ft.Stack(
            controls=[emblem_glow, emblem_ring, emblem_rim, emblem_inner, self.tail],
            width=EMBLEM_BOX,
            height=EMBLEM_BOX,
        )
        self.emblem = ft.Container(
            expand=True,
            alignment=CENTER,
            opacity=0,
            scale=1.15,
            animate_opacity=_anim(1800, ft.AnimationCurve.EASE_OUT),
            animate_scale=_anim(1800, ft.AnimationCurve.EASE_OUT),
            content=emblem_stage,
        )

        # --- centre dot (spark, later the Q core) ---
        self.dot_halo = ft.Container(
            width=120,
            height=120,
            border_radius=60,
            opacity=0,
            scale=0.8,
            gradient=ft.RadialGradient(
                colors=[_a(ICE, 0.55), _a(GOLD, 0.18), CLEAR],
                stops=[0.0, 0.45, 1.0],
            ),
            animate_opacity=_anim(550),
            animate_scale=_anim(550),
        )
        self.dot_core = ft.Container(
            width=16,
            height=16,
            border_radius=8,
            opacity=0,
            scale=0.9,
            gradient=ft.RadialGradient(colors=[WHITE, GOLD_SOFT, GOLD], stops=[0.0, 0.4, 1.0]),
            shadow=[
                ft.BoxShadow(
                    blur_radius=22,
                    spread_radius=3,
                    color=_a(GOLD, 0.75),
                    offset=ft.Offset(0, 0),
                ),
                ft.BoxShadow(
                    blur_radius=48,
                    spread_radius=8,
                    color=_a(ICE, 0.45),
                    offset=ft.Offset(0, 0),
                ),
            ],
            animate_opacity=_anim(600, ft.AnimationCurve.EASE_OUT),
            animate_scale=_anim(550),
        )
        dot_stack = ft.Stack(
            controls=[_layer(self.dot_halo), _layer(self.dot_core)],
            expand=True,
        )

        # --- typography ---
        self.title = ft.Container(
            opacity=0,
            animate_opacity=_anim(700, ft.AnimationCurve.EASE_OUT),
            padding=ft.Padding(left=10, top=0, right=0, bottom=0),
            content=ft.Text(
                spans=[
                    ft.TextSpan(
                        "QDOT ",
                        style=ft.TextStyle(
                            size=30,
                            weight=ft.FontWeight.W_900,
                            color=WHITE,
                            letter_spacing=10,
                        ),
                    ),
                    ft.TextSpan(
                        "GAMES",
                        style=ft.TextStyle(
                            size=30,
                            weight=ft.FontWeight.W_900,
                            color=GOLD,
                            letter_spacing=10,
                        ),
                    ),
                ],
                text_align=ft.TextAlign.CENTER,
            ),
        )
        self.tagline = ft.Container(
            opacity=0,
            animate_opacity=_anim(700, ft.AnimationCurve.EASE_OUT),
            padding=ft.Padding(left=8, top=0, right=0, bottom=0),
            content=ft.Text(
                "PRESENTS",
                size=13,
                weight=ft.FontWeight.W_500,
                color=SILVER,
                text_align=ft.TextAlign.CENTER,
                style=ft.TextStyle(letter_spacing=8),
            ),
        )
        text_col = ft.Column(
            controls=[self.title, self.tagline],
            spacing=14,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            tight=True,
        )
        # padding.top shifts the centred column down by half its value, so the
        # text block sits just beneath the emblem while all shapes share the
        # exact same screen centre.
        text_layer = ft.Container(
            expand=True,
            alignment=CENTER,
            padding=ft.Padding(left=0, top=350, right=0, bottom=0),
            content=text_col,
        )

        # --- scene (fades out as a whole) ---
        self.scene = ft.Container(
            expand=True,
            opacity=1,
            animate_opacity=_anim(500, ft.AnimationCurve.LINEAR),
            content=ft.Stack(
                expand=True,
                controls=[
                    self.siren_red,
                    self.siren_blue,
                    lines_stack,
                    rings_stack,
                    self.emblem,
                    dot_stack,
                    text_layer,
                ],
            ),
        )

        # --- skip tap area (bottom-right) ---
        skip_btn = ft.GestureDetector(
            on_tap=self._on_skip,
            content=ft.Container(
                padding=ft.Padding(left=14, top=10, right=10, bottom=10),
                content=ft.Row(
                    spacing=2,
                    tight=True,
                    controls=[
                        ft.Text("Skip", size=12, color=_a(SILVER, 0.55)),
                        ft.Icon(ft.Icons.CHEVRON_RIGHT, size=16, color=_a(SILVER, 0.55)),
                    ],
                ),
            ),
        )
        skip_layer = ft.Container(
            expand=True,
            alignment=ft.Alignment(1, 1),
            padding=ft.Padding(left=0, top=0, right=14, bottom=18),
            content=skip_btn,
        )

        self.overlay = ft.Container(
            width=self.width,
            height=self.height,
            bgcolor=BLACK,
            clip_behavior=ft.ClipBehavior.HARD_EDGE,
            content=ft.Stack(
                width=self.width,
                height=self.height,
                controls=[self.scene, skip_layer],
            ),
        )

    def _on_skip(self, e=None) -> None:
        self._skip.set()

    def _on_resize(self, e=None) -> None:
        try:
            self.overlay.width = float(self.page.width or self.width)
            self.overlay.height = float(self.page.height or self.height)
            stack = self.overlay.content
            stack.width = self.overlay.width
            stack.height = self.overlay.height
            self.overlay.update()
        except Exception:
            pass
        if callable(self._prev_resize):
            try:
                self._prev_resize(e)
            except Exception:
                pass

    # ---- ambient pulses (dot + sirens) -----------------------------------
    async def _ambient(self) -> None:
        flip = False
        while self._alive:
            t = self._now()
            changed = False

            if t < T_CORE_SWELL:
                if t < T_RINGS:
                    big, small = 1.45, 0.85
                else:
                    big, small = 1.25, 0.95
                self.dot_core.scale = big if flip else small
                self.dot_halo.scale = 1.7 if flip else 0.9
                self.dot_halo.opacity = 0.95 if flip else 0.4
                changed = True

            if T_MORPH <= t < T_FADE:
                self.siren_red.opacity = 1.0 if flip else 0.25
                self.siren_blue.opacity = 0.25 if flip else 1.0
                changed = True

            if changed:
                try:
                    self.page.update()
                except Exception:
                    pass
            flip = not flip
            await asyncio.sleep(0.55)

    # ---- choreography steps ---------------------------------------------
    def _step_spark(self) -> None:
        self.dot_core.opacity = 1
        self.dot_halo.opacity = 0.5

    def _step_rings(self) -> None:
        angles = (TAU, -1.5 * TAU, 2 * TAU)
        for (ring, _), ang in zip(self.rings, angles):
            ring.animate_opacity = _anim(800, ft.AnimationCurve.EASE_OUT)
            ring.animate_scale = _anim(1000, ft.AnimationCurve.EASE_OUT_CUBIC)
            ring.animate_rotation = _anim(2600, ft.AnimationCurve.LINEAR)
            ring.opacity = 1
            ring.scale = 1.0
            ring.rotate = ang
        for line in self.lines:
            line.animate_opacity = _anim(700, ft.AnimationCurve.EASE_OUT)
            line.animate_scale = _anim(2600, ft.AnimationCurve.LINEAR)
            line.opacity = 1
            line.scale = 0.55

    def _step_morph(self) -> None:
        # rings tighten onto the emblem ring size and settle their rotation
        angles = (2 * TAU, -2 * TAU, 3 * TAU)
        for (ring, target), ang in zip(self.rings, angles):
            ring.animate_scale = _anim(2200, ft.AnimationCurve.EASE_IN_OUT)
            ring.animate_rotation = _anim(2200, ft.AnimationCurve.EASE_IN_OUT)
            ring.scale = target
            ring.rotate = ang
        # lines collapse into the centre
        for line in self.lines:
            line.animate_scale = _anim(2000, ft.AnimationCurve.EASE_IN)
            line.scale = 0.06
        # sirens come up
        self.siren_red.opacity = 1.0
        self.siren_blue.opacity = 0.25

    def _step_emblem_in(self) -> None:
        self.emblem.animate_opacity = _anim(1800, ft.AnimationCurve.EASE_OUT)
        self.emblem.animate_scale = _anim(1800, ft.AnimationCurve.EASE_OUT)
        self.emblem.opacity = 1
        self.emblem.scale = 1.0

    def _step_rings_fade(self) -> None:
        for ring, _ in self.rings:
            ring.animate_opacity = _anim(1500, ft.AnimationCurve.EASE_IN)
            ring.opacity = 0
        for line in self.lines:
            line.animate_opacity = _anim(900, ft.AnimationCurve.EASE_IN)
            line.opacity = 0

    def _step_tail(self) -> None:
        self.tail.opacity = 1
        self.tail.scale = 1.0
        self.tail.rotate = self._tail_angle

    def _step_core_swell(self) -> None:
        self.dot_core.animate_scale = _anim(700, ft.AnimationCurve.EASE_OUT)
        self.dot_halo.animate_scale = _anim(700, ft.AnimationCurve.EASE_OUT)
        self.dot_halo.animate_opacity = _anim(700, ft.AnimationCurve.EASE_OUT)
        self.dot_core.scale = 1.5
        self.dot_halo.scale = 2.0
        self.dot_halo.opacity = 0.9

    def _step_reveal(self) -> None:
        self.emblem.animate_scale = _anim(1500, ft.AnimationCurve.EASE_OUT)
        self.emblem.scale = 1.05
        self.title.opacity = 1

    def _step_tagline(self) -> None:
        self.tagline.opacity = 1

    def _step_fade(self) -> None:
        self.scene.animate_opacity = _anim(500, ft.AnimationCurve.LINEAR)
        self.scene.opacity = 0

    # ---- run -------------------------------------------------------------
    async def run(self, on_complete: CompleteCallback) -> None:
        page = self.page
        self._prev_resize = getattr(page, "on_resize", None)
        try:
            page.on_resize = self._on_resize
        except Exception:
            pass

        page.overlay.append(self.overlay)
        page.update()

        self._alive = True
        self._t0 = time.monotonic()
        page.run_task(self._ambient)

        schedule = [
            (0.15, self._step_spark),
            (T_RINGS, self._step_rings),
            (T_MORPH, self._step_morph),
            (T_EMBLEM_IN, self._step_emblem_in),
            (T_RINGS_FADE, self._step_rings_fade),
            (T_TAIL, self._step_tail),
            (T_CORE_SWELL, self._step_core_swell),
            (T_REVEAL, self._step_reveal),
            (T_TAGLINE, self._step_tagline),
            (T_FADE, self._step_fade),
        ]

        skipped = False
        try:
            for when, step in schedule:
                if await self._wait_until(when):
                    skipped = True
                    break
                step()
                page.update()

            if skipped:
                self.scene.animate_opacity = _anim(300, ft.AnimationCurve.LINEAR)
                self.scene.opacity = 0
                page.update()
                await asyncio.sleep(0.32)
            else:
                if await self._wait_until(T_END):
                    await asyncio.sleep(0.05)
        finally:
            self._alive = False
            try:
                page.on_resize = self._prev_resize
            except Exception:
                pass
            try:
                page.overlay.remove(self.overlay)
                page.update()
            except Exception:
                pass

        result = on_complete()
        if inspect.isawaitable(result):
            await result


# --------------------------------------------------------------------------
# Public API
# --------------------------------------------------------------------------
async def play_qdot_heist_intro(
    page: ft.Page,
    on_complete: Callable[[], Awaitable[None] | None],
) -> None:
    """Play the 9.0 second QDot heist intro as a full-screen overlay.

    Usage:  page.run_task(play_qdot_heist_intro, page, my_callback)
    `on_complete` may be a plain function or an async function.
    """
    intro = _QDotHeistIntro(page)
    await intro.run(on_complete)


def start_qdot_heist_intro(page: ft.Page, on_complete: CompleteCallback):
    """Convenience: schedule the intro with page.run_task."""
    return page.run_task(play_qdot_heist_intro, page, on_complete)


# --------------------------------------------------------------------------
# Standalone test harness
# --------------------------------------------------------------------------
def main(page: ft.Page) -> None:
    page.title = "QDot Games - Intro Preview"
    page.padding = 0
    page.spacing = 0
    page.bgcolor = BLACK
    page.theme_mode = ft.ThemeMode.DARK

    state = {"started": 0.0}
    status = ft.Text("", size=13, color=SILVER, text_align=ft.TextAlign.CENTER)

    def show_preview() -> None:
        page.controls.clear()
        page.add(
            ft.Container(
                expand=True,
                bgcolor=BLACK,
                alignment=CENTER,
                content=ft.Column(
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                    alignment=ft.MainAxisAlignment.CENTER,
                    spacing=18,
                    controls=[
                        ft.Icon(ft.Icons.MOVIE_FILTER, size=40, color=GOLD),
                        ft.Text(
                            "QDOT GAMES",
                            size=24,
                            weight=ft.FontWeight.W_800,
                            color=WHITE,
                            style=ft.TextStyle(letter_spacing=6),
                        ),
                        ft.Text("Intro preview", size=13, color=SILVER),
                        status,
                        ft.FilledButton(
                            content=ft.Text("Replay Intro"),
                            icon=ft.Icons.REPLAY,
                            on_click=replay,
                        ),
                    ],
                ),
            )
        )
        page.update()

    async def finished() -> None:
        elapsed = time.monotonic() - state["started"]
        status.value = f"Intro finished in {elapsed:.2f} s"
        show_preview()

    async def replay(e=None) -> None:
        page.controls.clear()
        page.add(ft.Container(expand=True, bgcolor=BLACK))
        page.update()
        state["started"] = time.monotonic()
        page.run_task(play_qdot_heist_intro, page, finished)

    state["started"] = time.monotonic()
    page.add(ft.Container(expand=True, bgcolor=BLACK))
    page.run_task(play_qdot_heist_intro, page, finished)


if __name__ == "__main__":
    ft.run(main)
