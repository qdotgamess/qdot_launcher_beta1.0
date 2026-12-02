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




# === MAIN GAME ENGINE ===

import random as _rnd, json as _js, os as _os
def qdot_inject_lexicon(text: str, lang: str = "en") -> str:
    if not text or "{" not in text:
        return text
    try:
        lp = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "lexicon_pack.json")
        if _os.path.exists(lp):
            lex = _js.load(open(lp, encoding="utf-8")).get(lang, {})
            for tok, choices in lex.items():
                placeholder = "{" + tok + "}"
                while placeholder in text and choices:
                    text = text.replace(placeholder, _rnd.choice(choices), 1)
    except Exception:
        pass
    return text

#!/usr/bin/env python3
"""
ONE BULLET TRUTH (OBT) - a hardboiled crime-noir thriller by QDot Games.

Pure 2D code-generated graphics. Bilingual (en / hi). Local JSON save.
Optional runtime files next to this script:
  lexicon_pack.json   -> fills {RAW_CURSE} {HEAVY_ANGER} {STREET_INSULT} {BRUTAL_THREAT}
  qdot_heist_intro.py -> exposes `async play_qdot_heist_intro(page, on_complete=None)`
Format of lexicon_pack.json (either form works, values may be strings or lists):
  {"en": {"RAW_CURSE": "..."}, "hi": {"RAW_CURSE": "..."}}   or   {"RAW_CURSE": "..."}
"""
import asyncio
import inspect
import json
import math
import os
import random
import re
from dataclasses import dataclass, field, asdict, fields

import flet as ft
import flet.canvas as cv

try:
    pass  # Embedded QDot Intro
except Exception:  # safe fallback if the intro module is missing
    async def play_qdot_heist_intro(page, on_complete=None):
        page.controls.clear()
        page.bgcolor = "#08080b"
        page.add(ft.Container(
            expand=True, alignment=ft.Alignment(0, 0),
            content=ft.Column([
                ft.Text("QDOT GAMES", size=34, weight=ft.FontWeight.BOLD, color="#c9a227"),
                ft.Text("presents", size=14, color="#777777"),
            ], horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                alignment=ft.MainAxisAlignment.CENTER)))
        page.update()
        await asyncio.sleep(1.8)
        if on_complete:
            r = on_complete()
            if inspect.isawaitable(r):
                await r

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SAVE_PATH = os.path.join(BASE_DIR, "obt_save.json")
LEXICON_PATH = os.path.join(BASE_DIR, "lexicon_pack.json")
CUSTOM_AI_TTS_ENDPOINT = ""  # operator hook: POST {"text","lang"} -> audio blob

GOLD, RED, GREEN, INK, PANEL, MUTED = "#c9a227", "#d64545", "#3fa34d", "#0b0b0f", "#15171d", "#8a8f9a"


# ----------------------------------------------------------------- helpers
def L(en, hi):
    return {"en": en, "hi": hi}


def D(who, en, hi):
    return (who, L(en, hi))


def clamp(v, lo, hi):
    return max(lo, min(hi, v))


async def maybe_await(v):
    if inspect.isawaitable(v):
        return await v
    return v


DEFAULT_LEXICON = {
    "en": {"RAW_CURSE": "damned", "HEAVY_ANGER": "filthy", "STREET_INSULT": "rat",
           "BRUTAL_THREAT": "done breathing"},
    "hi": {"RAW_CURSE": "कमबख्त", "HEAVY_ANGER": "घटिया", "STREET_INSULT": "चूहे",
           "BRUTAL_THREAT": "खत्म"},
}


def load_lexicon():
    lex = {lg: dict(v) for lg, v in DEFAULT_LEXICON.items()}
    try:
        with open(LEXICON_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            for lg in ("en", "hi"):
                sub = data.get(lg)
                if isinstance(sub, dict):
                    lex[lg].update(sub)
            flat = {k: v for k, v in data.items() if k.isupper()}
            for lg in ("en", "hi"):
                for k, v in flat.items():
                    lex[lg].setdefault(k, v)
                    lex[lg][k] = lex[lg][k] if k in (data.get(lg) or {}) else v
    except Exception:
        pass
    return lex


def fill_tokens(text, lang, lex):
    def rep(m):
        v = lex.get(lang, {}).get(m.group(1))
        if isinstance(v, list) and v:
            return str(random.choice(v))
        return str(v) if v else ""
    return re.sub(r"\{([A-Z_]+)\}", rep, text).replace("  ", " ")


# ----------------------------------------------------------------- voice
class DefaultVoiceNarration:
    """Client-side speech synthesis (en-US / hi-IN). Zero server load."""
    LANGS = {"en": "en-US", "hi": "hi-IN"}

    def __init__(self, page):
        self.page = page
        self.enabled = True
        self.endpoint = CUSTOM_AI_TTS_ENDPOINT

    async def _js(self, code):
        for name in ("run_javascript", "eval_js"):
            fn = getattr(self.page, name, None)
            if fn:
                try:
                    await maybe_await(fn(code))
                    return
                except Exception:
                    continue

    async def speak(self, text, lang):
        if not self.enabled or not text:
            return
        code = (
            "(function(){var t=__T__,l=__L__,ep=__E__;"
            "function local(){try{var s=window.speechSynthesis;s.cancel();"
            "var u=new SpeechSynthesisUtterance(t);u.lang=l;u.rate=0.92;u.pitch=0.8;s.speak(u);}catch(e){}}"
            "if(ep){fetch(ep,{method:'POST',headers:{'Content-Type':'application/json'},"
            "body:JSON.stringify({text:t,lang:l})}).then(function(r){if(!r.ok)throw 0;return r.blob();})"
            ".then(function(b){new Audio(URL.createObjectURL(b)).play();}).catch(local);}"
            "else{local();}})();"
        ).replace("__T__", json.dumps(text)).replace(
            "__L__", json.dumps(self.LANGS.get(lang, "en-US"))).replace("__E__", json.dumps(self.endpoint))
        await self._js(code)

    async def stop(self):
        await self._js("try{window.speechSynthesis.cancel();}catch(e){}")


# ----------------------------------------------------------------- security AI
def softmax(xs, t=1.0):
    m = max(xs)
    e = [math.exp((x - m) / t) for x in xs]
    s = sum(e)
    return [v / s for v in e]


class SecurityAI:
    """Probability-driven guard brain. Softmax over actions, pressure grows with heat and strikes."""
    COST = [0, 3, 7, 12]  # heat added per action

    def __init__(self, difficulty, jam_level=0):
        self.difficulty = difficulty
        self.jam = jam_level

    def probs(self, heat, strikes):
        pressure = heat / 100.0 * 3.0 + strikes * 0.8 + self.difficulty * 0.15 - self.jam * 0.35
        logits = [2.0 - pressure * 0.6, 1.0 + pressure * 0.3, -1.0 + pressure * 0.9, -2.0 + pressure * 1.2]
        return softmax(logits, 1.0)

    def decide(self, heat, strikes):
        p = self.probs(heat, strikes)
        act = random.choices(range(4), weights=p)[0]
        return act, p


AI_NAMES = [L("Patrol", "गश्त"), L("Sweep", "तलाशी"), L("Lockdown", "तालाबंदी"), L("Backup", "कुमक")]


# ----------------------------------------------------------------- state
@dataclass
class State:
    lang: str = "en"
    cash: int = 500
    heat: int = 0
    armor: int = 100
    next_mission: int = 0
    finished: bool = False
    contracts_done: int = 0
    voice: bool = True
    upgrades: dict = field(default_factory=lambda: {"lockpick": 0, "jammer": 0, "chassis": 0, "overdrive": 0})


def load_state():
    try:
        with open(SAVE_PATH, "r", encoding="utf-8") as f:
            raw = json.load(f)
        names = {f_.name for f_ in fields(State)}
        st = State(**{k: v for k, v in raw.items() if k in names})
        base = {"lockpick": 0, "jammer": 0, "chassis": 0, "overdrive": 0}
        base.update(st.upgrades or {})
        st.upgrades = base
        return st
    except Exception:
        return State()


# ----------------------------------------------------------------- UI strings
S = {
    "tag": L("Seven years of silence. One bullet of truth.", "सात साल की ख़ामोशी। सच की एक गोली।"),
    "continue": L("CONTINUE", "जारी रखें"),
    "new": L("NEW GAME", "नया खेल"),
    "begin": L("BEGIN", "शुरू करें"),
    "tap": L("tap to continue", "आगे बढ़ने के लिए टैप करें"),
    "retry": L("TRY AGAIN", "फिर कोशिश करें"),
    "back": L("BACK", "वापस"),
    "hub": L("VESPERA UNDERGROUND", "वेस्पेरा अंडरग्राउंड"),
    "hub_sub": L("Between jobs, the city keeps its eyes closed. Do not let them open.",
                 "काम के बीच शहर आँखें मूँदे रहता है। उन्हें खुलने मत देना।"),
    "next": L("NEXT", "अगला"),
    "contracts": L("SIDE CONTRACTS", "साइड कॉन्ट्रैक्ट"),
    "shop": L("CHOP-SHOP", "चॉप-शॉप"),
    "save": L("SAVE", "सेव"),
    "saved": L("Saved.", "सेव हो गया।"),
    "menu": L("MAIN MENU", "मुख्य मेनू"),
    "heat": L("HEAT", "हीट"),
    "armor": L("ARMOR", "कवच"),
    "cash": L("CASH", "नकद"),
    "choice": L("Decide. There is no undoing it.", "फ़ैसला करो। इसे पलटा नहीं जा सकता।"),
    "lock": L("LOCK", "लॉक"),
    "strikes": L("Strikes", "ग़लतियाँ"),
    "ai": L("Guard AI", "गार्ड एआई"),
    "pressure": L("pressure", "दबाव"),
    "memorize": L("Memorize the path...", "रास्ता याद करो..."),
    "repeat": L("Repeat the path.", "रास्ता दोहराओ।"),
    "freq": L("Match the signal, then lock.", "सिग्नल मिलाओ, फिर लॉक करो।"),
    "quality": L("Signal match", "सिग्नल मेल"),
    "rings_hint": L("Lock each ring when its gap crosses the red line.",
                    "हर छल्ले का खाँचा लाल रेखा पर आते ही लॉक करो।"),
    "fail_title": L("IT WENT WRONG", "गड़बड़ हो गई"),
    "fail_body": L("The job slipped. It cost you blood and time.", "काम फिसल गया। ख़ून और वक़्त दोनों गए।"),
    "down_body": L("You went down. A back-alley medic stitches you up for a price.",
                   "तुम गिर पड़े। गली का डॉक्टर कीमत लेकर टाँके लगाता है।"),
    "complete": L("MISSION COMPLETE", "मिशन पूरा"),
    "contract_done": L("CONTRACT CLEARED", "कॉन्ट्रैक्ट पूरा"),
    "level": L("Level", "स्तर"),
    "max": L("MAX", "अधिकतम"),
    "buy": L("BUY", "ख़रीदें"),
    "poor": L("Not enough cash.", "नकद कम है।"),
    "prologue": L("PROLOGUE", "प्रस्तावना"),
    "mission": L("MISSION", "मिशन"),
    "epilogue_btn": L("ENTER THE UNDERGROUND", "अंडरग्राउंड में जाओ"),
    "done_all": L("The story is told. The contracts never end.", "कहानी पूरी हुई। कॉन्ट्रैक्ट कभी ख़त्म नहीं होते।"),
    "pays": L("pays", "भुगतान"),
}

SPEAKERS = {
    "jord": (L("JORD RAMOND", "जॉर्ड रेमंड"), "#e0b341"),
    "damon": (L("DAMON CROSS", "डेमन क्रॉस"), "#d64545"),
    "silas": (L("SILAS VANCE", "साइलस वांस"), "#9aa5b8"),
    "clara": (L("CLARA", "क्लारा"), "#5fb3a1"),
    "evan": (L("EVAN", "ईवन"), "#8fb8e8"),
    "rourke": (L("ROURKE", "रूर्क"), "#b08a5a"),
    "narrator": (None, "#8a8f9a"),
}

GAME_NAMES = {
    "rings": L("SAFE VAULT RINGS", "तिजोरी के छल्ले"),
    "circuit": L("SECURITY CIRCUIT GRID", "सुरक्षा सर्किट ग्रिड"),
    "scope": L("ENCRYPTED SIGNAL SCOPE", "एन्क्रिप्टेड सिग्नल स्कोप"),
}

# ----------------------------------------------------------------- story
MISSIONS = [
    # ---------------------------------------------------------------- PROLOGUE
    {
        "year": "2005", "game": "rings",
        "title": L("Thirty Seconds in the Rain", "बारिश में तीस सेकंड"),
        "narr": L(
            "Rain hammers the tin roof of Victor Hale's warehouse. Four men, one vault, one night meant to pay for everything. Jord Ramond's hands are steady. Damon Cross keeps checking his watch.",
            "विक्टर हेल के गोदाम की टिन की छत पर बारिश बरस रही है। चार आदमी, एक तिजोरी, एक रात जो सब कुछ चुकता करने वाली थी। जॉर्ड रेमंड के हाथ स्थिर हैं। डेमन क्रॉस बार-बार घड़ी देख रहा है।"),
        "dlg": [
            D("damon", "Vault's open. No cash, Jord. Just boxes of paper.",
              "तिजोरी खुल गई। नकदी नहीं, जॉर्ड। बस कागज़ों के डिब्बे।"),
            D("jord", "Hale's blackmail. Every cop and judge in this city, packed in cardboard. That's a death sentence.",
              "हेल की ब्लैकमेल फाइलें। शहर का हर पुलिसवाला और जज, गत्ते में बंद। यह मौत का फरमान है।"),
            D("damon", "Sirens. Thirty seconds. Someone has to take the fall.",
              "सायरन। तीस सेकंड। किसी को तो इल्ज़ाम अपने सिर लेना होगा।"),
            D("jord", "We shook on this. You {STREET_INSULT}.",
              "हमने हाथ मिलाया था। तू {STREET_INSULT}।"),
            D("damon", "Shut your {RAW_CURSE} mouth, Jord. Stay quiet inside and your family eats.",
              "अपना {RAW_CURSE} मुँह बंद रख, जॉर्ड। अंदर चुप रहा तो तेरे परिवार को रोटी मिलेगी।"),
        ],
        "choice": L("Headlights sweep the glass. The boxes are heavy.", "शीशों पर हेडलाइट की रोशनी घूमती है। डिब्बे भारी हैं।"),
        "opts": [
            (L("Grab one box", "एक डिब्बा उठाओ"), {"heat": 10, "cash": 100},
             [D("narrator", "One box under your coat. Damon takes the rest and the van. The cuffs are yours alone.",
                "कोट के नीचे एक डिब्बा। बाकी और वैन डेमन ले जाता है। हथकड़ियाँ अकेले तुम्हारी हैं।"),
              D("jord", "Seven years in a cage for this {HEAVY_ANGER} betrayal. I kept my mouth shut for every one of them.",
                "सात साल सलाखों के पीछे इस {HEAVY_ANGER} गद्दारी के लिए। हर साल मैंने मुँह बंद रखा।")]),
            (L("Walk out empty-handed", "ख़ाली हाथ निकलो"), {"armor": -10},
             [D("narrator", "You step into the rain with nothing. The baton finds your ribs before the cuffs find your wrists.",
                "तुम ख़ाली हाथ बारिश में निकलते हो। हथकड़ी से पहले डंडा तुम्हारी पसलियों पर पड़ता है।"),
              D("jord", "Seven years in a cage for this {HEAVY_ANGER} betrayal. I kept my mouth shut for every one of them.",
                "सात साल सलाखों के पीछे इस {HEAVY_ANGER} गद्दारी के लिए। हर साल मैंने मुँह बंद रखा।")]),
        ],
    },
    # ---------------------------------------------------------------- MISSION 1
    {
        "year": "2012", "game": "circuit",
        "title": L("Grease Under the Nails", "नाखूनों में ग्रीस"),
        "narr": L(
            "Out of prison, Jord turns wrenches in a cramped garage and pretends to be nobody. Then the shutters rattle and men fill the room who know exactly who he is.",
            "जेल से बाहर, जॉर्ड एक तंग गैराज में पाना घुमाता है और ख़ुद को कोई नहीं बताता। फिर शटर खड़कते हैं और कमरा उन आदमियों से भर जाता है जो उसे ठीक-ठीक जानते हैं।"),
        "dlg": [
            D("narrator", "A burner phone is thrust at his face. The live feed shows a van. Clara and Evan sit in the back, wrists bound.",
              "एक बर्नर फ़ोन उसके चेहरे पर थमा दिया जाता है। लाइव वीडियो में एक वैन है। पीछे क्लारा और ईवन बैठे हैं, कलाइयाँ बँधी हुईं।"),
            D("damon", "Your wife and your boy, Jord. Burn the clean papers in your safe. Every page you kept on me.",
              "तेरी बीवी और तेरा बेटा, जॉर्ड। अपनी तिजोरी के साफ़ कागज़ जला दे। मेरे बारे में रखा हर पन्ना।"),
            D("jord", "One wrong move and you're {BRUTAL_THREAT}, Damon.",
              "एक गलत हरकत और तू {BRUTAL_THREAT}, डेमन।"),
            D("damon", "Burn them. Then breach the South Docks relay and blind the harbor cameras. Dawn, or the van moves.",
              "जला दे। फिर साउथ डॉक्स का रिले तोड़ और बंदरगाह के कैमरे अंधे कर दे। भोर तक, वरना वैन चल पड़ेगी।"),
        ],
        "choice": L("The fire climbs the garage wall.", "आग गैराज की दीवार पर चढ़ रही है।"),
        "opts": [
            (L("Burn every page", "हर पन्ना जला दो"), {"heat": -5},
             [D("narrator", "You feed the flames your only insurance. Smoke fills the garage. The docks are waiting.",
                "तुम अपनी इकलौती बीमा आग को खिला देते हो। गैराज धुएँ से भर जाता है। डॉक्स इंतज़ार में हैं।"),
              D("jord", "Clean paper never saved anyone anyway.", "साफ़ कागज़ ने वैसे भी कभी किसी को नहीं बचाया।")]),
            (L("Hide one page in your boot", "एक पन्ना जूते में छिपा लो"), {"heat": 10, "cash": 50},
             [D("narrator", "One page curls against your ankle. It burns hotter than the garage.",
                "एक पन्ना तुम्हारी एड़ी से लिपटा है। वह गैराज से ज़्यादा जलता है।"),
              D("jord", "Insurance has no expiry date.", "बीमा की कोई एक्सपायरी तारीख़ नहीं होती।")]),
        ],
    },
    # ---------------------------------------------------------------- MISSION 2
    {
        "year": "2012", "game": "scope",
        "title": L("Whiskey and Trembling Hands", "व्हिस्की और काँपते हाथ"),
        "narr": L(
            "A card-room in a basement under a shuttered bar. Silas Vance sits at a green table with a bottle and a tremor he cannot hide. He once ran Damon's counting house. Now he runs from his own shadow. His burner still pings Damon's relays.",
            "एक बंद बार के नीचे तहख़ाने का ताश-कमरा। साइलस वांस हरी मेज़ पर बोतल और काँपते हाथों के साथ बैठा है। कभी वह डेमन का हिसाबघर चलाता था। अब अपनी परछाईं से भागता है। उसका बर्नर अब भी डेमन के रिले से जुड़ता है।"),
        "dlg": [
            D("silas", "Jord. God. I thought they buried you.", "जॉर्ड। हे भगवान। मुझे लगा उन्होंने तुम्हें दफ़ना दिया।"),
            D("jord", "Seven years, Silas. Who does Damon pay? Names, banks, badges.",
              "सात साल, साइलस। डेमन किसे पैसे देता है? नाम, बैंक, बैज।"),
            D("silas", "The harbor commissioner. Half the night shift. If I talk, I'm dead.",
              "बंदरगाह का कमिश्नर। आधी रात की शिफ्ट। मैंने मुँह खोला तो मैं मरा।"),
            D("jord", "You always were a spineless {STREET_INSULT}, Silas. Start talking.",
              "तू हमेशा से एक डरपोक {STREET_INSULT} था, साइलस। बोलना शुरू कर।"),
            D("silas", "Three drop houses. Two judges. One cop who drinks. Rourke. Find Rourke.",
              "तीन ठिकाने। दो जज। एक शराबी पुलिसवाला। रूर्क। रूर्क को ढूँढो।"),
        ],
        "choice": L("Silas is sweating through his shirt.", "साइलस की कमीज़ पसीने से तर है।"),
        "opts": [
            (L("Lean on him hard", "उस पर दबाव डालो"), {"heat": 8},
             [D("silas", "Okay! Okay. The ledger sits under the old warehouse. Damon calls it the machine.",
                "ठीक है! ठीक है। बही-खाता पुराने गोदाम के नीचे है। डेमन उसे मशीन कहता है।"),
              D("narrator", "His glass shatters on the floor. Neither of you looks at it.",
                "उसका गिलास फ़र्श पर बिखर जाता है। तुम दोनों उसे नहीं देखते।")]),
            (L("Pour him a drink and wait", "उसे जाम भरकर दो और रुको"), {"armor": 5},
             [D("silas", "The ledger is under the old warehouse. The machine, he calls it. I never wanted any of this.",
                "बही-खाता पुराने गोदाम के नीचे है। वह उसे मशीन कहता है। मैंने यह सब कभी नहीं चाहा।"),
              D("jord", "Nobody wants it, Silas. We just keep signing for it.",
                "कोई नहीं चाहता, साइलस। हम बस उस पर दस्तख़त करते जाते हैं।")]),
        ],
    },
    # ---------------------------------------------------------------- MISSION 3
    {
        "year": "2012", "game": "circuit",
        "title": L("A Jar on the Desk", "मेज़ पर एक शीशी"),
        "narr": L(
            "A courier leaves a jar on Jord's desk. Inside, a severed finger in brine. Beside it, a photograph of twelve-year-old Evan outside his school gates. By noon Silas is gone from the safe room.",
            "एक कूरियर जॉर्ड की मेज़ पर एक शीशी छोड़ जाता है। अंदर नमकीन पानी में कटी हुई उँगली। उसके पास बारह साल के ईवन की स्कूल के फाटक के बाहर खींची तस्वीर। दोपहर तक साइलस सेफ़ रूम से ग़ायब है।"),
        "dlg": [
            D("clara", "That is Evan's school, Jord. They stood at that gate at three. They know the bus, the route, everything.",
              "यह ईवन का स्कूल है, जॉर्ड। वे तीन बजे उस फाटक पर खड़े थे। उन्हें बस, रास्ता, सब पता है।"),
            D("silas", "He cut off Tomas's finger and sent me the photo. I told him where you sleep. I am so sorry.",
              "उसने तोमास की उँगली काटकर मुझे तस्वीर भेजी। मैंने उसे बता दिया तुम कहाँ सोते हो। मुझे बहुत अफ़सोस है।"),
            D("jord", "You sold my door to save your own {HEAVY_ANGER} skin.",
              "तूने अपनी {HEAVY_ANGER} खाल बचाने के लिए मेरा दरवाज़ा बेच दिया।"),
            D("clara", "Trace the call before he hangs up. Then we move.", "वह फ़ोन काटे उससे पहले कॉल ट्रेस करो। फिर हम निकलते हैं।"),
        ],
        "choice": L("Move the family, or run Silas down first?", "परिवार को हटाओ, या पहले साइलस को पकड़ो?"),
        "opts": [
            (L("Move Clara and Evan first", "पहले क्लारा और ईवन को हटाओ"), {"heat": 5},
             [D("clara", "Pack nothing. Evan, shoes. Now.", "कुछ मत बाँधो। ईवन, जूते। अभी।"),
              D("narrator", "The car pulls out with the lights off. Behind it, the apartment is just a window.",
                "कार बत्तियाँ बुझाकर निकलती है। पीछे अपार्टमेंट बस एक खिड़की रह जाता है।")]),
            (L("Hunt Silas first", "पहले साइलस को ढूँढो"), {"heat": 15, "cash": 80},
             [D("jord", "Fear makes a man talk twice. Once to me. Once to him.",
                "डर आदमी से दो बार बुलवाता है। एक बार मुझसे। एक बार उससे।"),
              D("clara", "Be quick. Evan keeps asking where you are.", "जल्दी करो। ईवन बार-बार पूछ रहा है तुम कहाँ हो।")]),
        ],
    },
    # ---------------------------------------------------------------- MISSION 4
    {
        "year": "2012", "game": "scope",
        "title": L("The Bottle and the Badge", "बोतल और बैज"),
        "narr": L(
            "A dead-end bar with a flickering sign. Detective Rourke, washed up and half drunk, guards a corner stool like a grave. He took Damon's money in 2005. His memory is the only thing he never sold.",
            "टिमटिमाते साइन वाला एक बंद गली का बार। रूर्क, बर्बाद और अधनशे में, कोने के स्टूल की कब्र की तरह रखवाली करता है। उसने 2005 में डेमन का पैसा लिया था। उसकी याददाश्त इकलौती चीज़ है जो उसने नहीं बेची।"),
        "dlg": [
            D("rourke", "Go home, Ramond. I'm off the clock and half dead.", "घर जाओ, रेमंड। मेरी ड्यूटी ख़त्म है और मैं आधा मर चुका हूँ।"),
            D("jord", "The 2005 police logs. The Hale warehouse night. And Damon's safehouse routes.",
              "2005 के पुलिस लॉग। हेल गोदाम वाली रात। और डेमन के सेफ़हाउस के रास्ते।"),
            D("rourke", "Those logs are the reason I drink.", "वे लॉग ही मेरे पीने की वजह हैं।"),
            D("jord", "Talk, or I'll make sure you're {BRUTAL_THREAT} before sunrise.",
              "बोल, वरना सूरज निकलने से पहले मैं तुझे {BRUTAL_THREAT} कर दूँगा।"),
            D("rourke", "Damon paid me to lose the file and tell the court you worked alone. East dock road, the pump station, the church lot. Those are his routes.",
              "डेमन ने मुझे फ़ाइल गुम करने और अदालत में कहने के लिए पैसे दिए कि तू अकेला था। ईस्ट डॉक रोड, पंप स्टेशन, चर्च का अहाता। ये उसके रास्ते हैं।"),
        ],
        "choice": L("Rourke slides the folder across with a shaking hand.", "रूर्क काँपते हाथ से फ़ोल्डर सरकाता है।"),
        "opts": [
            (L("Pay him for the copies", "नकल के पैसे दो"), {"cash": -100, "heat": -5},
             [D("rourke", "Money. That's all it ever was.", "पैसा। हमेशा बस यही रहा है।"),
              D("narrator", "He counts the notes twice and does not look up.", "वह नोट दो बार गिनता है और नज़र नहीं उठाता।")]),
            (L("Take it by force", "ज़बरदस्ती ले लो"), {"heat": 12},
             [D("rourke", "Go on. Everyone in this town takes.", "ले जाओ। इस शहर में सब बस लेते हैं।"),
              D("narrator", "The stool tips. The bar does not turn its head.", "स्टूल उलट जाता है। बार में कोई गर्दन नहीं घुमाता।")]),
        ],
    },
    # ---------------------------------------------------------------- MISSION 5
    {
        "year": "2012", "game": "circuit",
        "title": L("The Empty Warehouse Trap", "ख़ाली गोदाम का जाल"),
        "narr": L(
            "A tip, a padlocked warehouse, a silence that is too clean. Jord steps inside and the lights die. Rifles in the rafters. Silas runs in from the dark and takes two rounds meant for someone else.",
            "एक सूचना, ताला लगा गोदाम, और एक ख़ामोशी जो ज़रूरत से ज़्यादा साफ़ है। जॉर्ड अंदर कदम रखता है और बत्तियाँ बुझ जाती हैं। शहतीरों पर राइफलें। साइलस अँधेरे से दौड़ता आता है और किसी और के लिए बनी दो गोलियाँ झेल लेता है।"),
        "dlg": [
            D("narrator", "The shots stop. Dust hangs in the flashlight beams. Silas is on the concrete, breathing wet.",
              "गोलियाँ थमती हैं। टॉर्च की किरणों में धूल टँगी है। साइलस कंक्रीट पर पड़ा है, साँसें गीली हैं।"),
            D("silas", "Jord... it was a trap. I told them you would come. I was afraid.",
              "जॉर्ड... यह जाल था। मैंने उन्हें बताया था तुम आओगे। मैं डरा हुआ था।"),
            D("jord", "Don't you die on this {HEAVY_ANGER} floor. Stay with me.",
              "इस {HEAVY_ANGER} फ़र्श पर मत मरना। मेरे साथ रह।"),
            D("silas", "Clara kept something. The old tools. Ask her. Ask her, Jord.",
              "क्लारा ने कुछ सँभालकर रखा है। पुराने औज़ार। उससे पूछो। उससे पूछो, जॉर्ड।"),
        ],
        "choice": L("Silas is fading. Gunmen are closing in.", "साइलस बुझ रहा है। बंदूकधारी क़रीब आ रहे हैं।"),
        "opts": [
            (L("Stay with Silas to the end", "आख़िर तक साइलस के साथ रहो"), {"armor": -15, "heat": 10},
             [D("silas", "Tell Evan... I am sorry.", "ईवन से कहना... मुझे माफ़ करना।"),
              D("narrator", "His hand goes slack. Somewhere above, boots hit the catwalk.",
                "उसका हाथ ढीला पड़ जाता है। ऊपर कहीं बूट कैटवॉक पर बजते हैं।")]),
            (L("Leave him and break for the exit", "उसे छोड़ो और बाहर भागो"), {"heat": 5},
             [D("jord", "I can't carry the dead. Not tonight.", "मैं आज रात मुर्दे नहीं उठा सकता।"),
              D("narrator", "Behind him Silas whispers one word into the dark. Afraid.",
                "पीछे साइलस अँधेरे में एक शब्द फुसफुसाता है। डरा हुआ।")]),
        ],
    },
    # ---------------------------------------------------------------- MISSION 6
    {
        "year": "2012", "game": "rings",
        "title": L("Tools Kept in the Dark", "अँधेरे में रखे औज़ार"),
        "narr": L(
            "Clara leads Jord to a loose tile behind the bathroom wall. Inside: a roll of lock picks and an encrypted drive wrapped in oilcloth. Seven years she kept them hidden. She never asked him to quit. She asked him to come home.",
            "क्लारा जॉर्ड को बाथरूम की दीवार के पीछे एक ढीली टाइल तक ले जाती है। अंदर: लॉक-पिक का एक रोल और तेल के कपड़े में लिपटी एन्क्रिप्टेड ड्राइव। सात साल उसने इन्हें छिपाए रखा। उसने कभी नहीं कहा कि छोड़ दो। उसने कहा था, घर लौट आओ।"),
        "dlg": [
            D("clara", "Do not look at me like that, Jord. Someone had to keep something.",
              "मुझे ऐसे मत देखो, जॉर्ड। किसी को तो कुछ सँभालकर रखना था।"),
            D("jord", "You hid a thief's tools from a thief?", "तुमने एक चोर से चोर के औज़ार छिपाए?"),
            D("clara", "I hid them for the day you would need them. That day is here.",
              "मैंने उस दिन के लिए छिपाए थे जब तुम्हें इनकी ज़रूरत पड़ेगी। वह दिन आ गया।"),
            D("clara", "The drive holds Damon's core ledger. His whole empire sits on one machine under the old warehouse. Cut its power and everything bleeds.",
              "ड्राइव में डेमन का मुख्य बही-खाता है। उसका पूरा साम्राज्य पुराने गोदाम के नीचे एक मशीन पर टिका है। उसकी बिजली काट दो तो सब कुछ बह जाएगा।"),
            D("jord", "He built an empire on one {HEAVY_ANGER} machine.", "उसने एक {HEAVY_ANGER} मशीन पर साम्राज्य खड़ा किया।"),
        ],
        "choice": L("The drive can be copied now, or kept sealed.", "ड्राइव अभी कॉपी हो सकती है, या सील रह सकती है।"),
        "opts": [
            (L("Copy it now", "अभी कॉपी करो"), {"heat": 10, "cash": 120},
             [D("clara", "Copied. If they trace it, they trace us.", "कॉपी हो गई। अगर उन्होंने ट्रेस किया तो हम तक पहुँचेंगे।"),
              D("jord", "Then we move before they finish tracing.", "तो हम उनके ट्रेस ख़त्म करने से पहले निकल जाएँगे।")]),
            (L("Keep it sealed", "सील रहने दो"), {"armor": 5},
             [D("clara", "Then we go in blind on the rest.", "तो बाकी सब हम अंधेरे में करेंगे।"),
              D("jord", "I have done it blind before.", "मैंने पहले भी अंधेरे में किया है।")]),
        ],
    },
    # ---------------------------------------------------------------- MISSION 7
    {
        "year": "2012", "game": "scope",
        "title": L("Blood on the Stairs", "सीढ़ियों पर ख़ून"),
        "narr": L(
            "Night, rain, concrete stairs. Jord breaks into Damon's safe house for the access keys while Clara waits in the car with Evan. Then the stairwell fills with footsteps from below and the car door tears open.",
            "रात, बारिश, कंक्रीट की सीढ़ियाँ। जॉर्ड पहुँच-चाबियों के लिए डेमन के सेफ़ हाउस में घुसता है जबकि क्लारा ईवन के साथ कार में इंतज़ार करती है। फिर नीचे से सीढ़ियों पर कदमों की आहट भर जाती है और कार का दरवाज़ा खिंचकर खुल जाता है।"),
        "dlg": [
            D("narrator", "A hand clamps on Evan's collar and drags him out of the car.",
              "एक हाथ ईवन के कॉलर पर कसता है और उसे कार से बाहर खींच लेता है।"),
            D("evan", "Dad!", "पापा!"),
            D("clara", "Let go of my son.", "मेरे बेटे को छोड़।"),
            D("narrator", "The shot cracks off the stairwell. The man drops. Clara does not flinch.",
              "गोली सीढ़ी की दीवारों से टकराकर गूँजती है। वह आदमी गिर पड़ता है। क्लारा पलक नहीं झपकाती।"),
            D("narrator", "Another gunman fires from the landing. Jord throws himself between them. Heat tears along his left side.",
              "दूसरा बंदूकधारी सीढ़ी के मोड़ से गोली चलाता है। जॉर्ड उनके बीच कूद पड़ता है। उसकी बाईं पसली पर आग चीरती निकलती है।"),
            D("jord", "Get Evan in the car. Move your feet. {RAW_CURSE} stairs. Go!",
              "ईवन को कार में बिठाओ। पैर चलाओ। {RAW_CURSE} सीढ़ियाँ। जाओ!"),
        ],
        "choice": L("Blood is soaking through the shirt.", "ख़ून कमीज़ से रिस रहा है।"),
        "opts": [
            (L("Drive away, bind it later", "गाड़ी भगाओ, पट्टी बाद में"), {"armor": -10, "heat": -5},
             [D("clara", "Press harder, Jord. Harder.", "और ज़ोर से दबाओ, जॉर्ड। और ज़ोर से।"),
              D("narrator", "The wipers drag across the glass. Neither of them speaks about the shot.",
                "वाइपर शीशे पर घिसटते हैं। गोली के बारे में कोई कुछ नहीं कहता।")]),
            (L("Stop in an alley and stitch it now", "गली में रुककर अभी टाँके लगाओ"), {"armor": 10, "heat": 10, "cash": -50},
             [D("clara", "Hold still. You taught me this once, remember?", "हिलना मत। तुमने ही सिखाया था, याद है?"),
              D("narrator", "Her hands are steady. They have been steady for a while now.",
                "उसके हाथ स्थिर हैं। कुछ समय से स्थिर ही हैं।")]),
        ],
    },
    # ---------------------------------------------------------------- MISSION 8
    {
        "year": "2012", "game": "circuit",
        "title": L("Breaching the Perimeter", "घेरे की सेंध"),
        "narr": L(
            "Beneath the old 2005 shipping warehouse, Damon built a fortress: laser grids, camera nests, pressure plates, and a guard rotation tuned by a machine that learns. Jord goes in alone with a bleeding side.",
            "2005 के पुराने शिपिंग गोदाम के नीचे डेमन ने किला बनाया है: लेज़र ग्रिड, कैमरों के घोंसले, दबाव-पट्टियाँ, और सीखने वाली मशीन से सधी गार्ड की ड्यूटी। जॉर्ड घायल पसली के साथ अकेला भीतर जाता है।"),
        "dlg": [
            D("jord", "Same concrete. Same rain on the roof. Different man.", "वही कंक्रीट। छत पर वही बारिश। आदमी अलग।"),
            D("clara", "The guard rotation changes every ninety seconds. It is learning you, Jord. Do not let this {HEAVY_ANGER} grid learn your steps.",
              "गार्ड की ड्यूटी हर नब्बे सेकंड में बदलती है। वह तुम्हें सीख रही है, जॉर्ड। इस {HEAVY_ANGER} ग्रिड को अपने कदम मत सीखने देना।"),
            D("jord", "Then I teach it the wrong lessons.", "तो मैं इसे ग़लत सबक सिखाऊँगा।"),
            D("narrator", "A guard on the radio: check the east gate, something is off. The static answers for no one.",
              "रेडियो पर एक गार्ड: पूर्वी फाटक देखो, कुछ गड़बड़ है। ख़ामोशी किसी को जवाब नहीं देती।"),
        ],
        "choice": L("Two ways in. Neither is clean.", "भीतर जाने के दो रास्ते। कोई साफ़ नहीं।"),
        "opts": [
            (L("Service tunnel: slow, quiet", "सर्विस सुरंग: धीमी, चुपचाप"), {"heat": -5, "armor": -5},
             [D("narrator", "You crawl through the pipe on your elbows. The wound reopens. The guards never hear it.",
                "तुम कोहनियों के बल पाइप में रेंगते हो। घाव फिर खुलता है। गार्ड सुन नहीं पाते।")]),
            (L("Camera gate: fast, loud", "कैमरा गेट: तेज़, शोरदार"), {"heat": 15},
             [D("narrator", "The gate chatters and falls. Every camera on the level swings toward the sound.",
                "फाटक खड़खड़ाकर गिरता है। उस मंज़िल का हर कैमरा आवाज़ की तरफ़ मुड़ जाता है।")]),
        ],
    },
    # ---------------------------------------------------------------- MISSION 9
    {
        "year": "2012", "game": "rings",
        "title": L("The Machine Beneath the Warehouse", "गोदाम के नीचे की मशीन"),
        "narr": L(
            "The same concrete floor. The same stain no one scrubbed. Damon Cross waits beside the humming ledger machine, older, heavier, still smiling.",
            "वही कंक्रीट का फ़र्श। वही दाग़ जिसे किसी ने नहीं धोया। डेमन क्रॉस गुनगुनाती बही-मशीन के पास इंतज़ार करता है, बूढ़ा, भारी, अब भी मुस्कुराता हुआ।"),
        "dlg": [
            D("damon", "Seven years. You came back for a speech?", "सात साल। तू भाषण के लिए लौटा है?"),
            D("jord", "I came back for the fall you owe me.", "मैं उस इल्ज़ाम के लिए लौटा हूँ जो तुझ पर उधार है।"),
            D("damon", "I kept your family breathing. That was my kindness.", "मैंने तेरे परिवार की साँसें चलने दीं। यही मेरी मेहरबानी थी।"),
            D("jord", "You put a finger in a jar, you {STREET_INSULT}.", "तूने शीशी में उँगली रखी, तू {STREET_INSULT}।"),
            D("damon", "The machine owns every badge in this city. Kill me and the city eats you.",
              "यह मशीन शहर के हर बैज की मालिक है। मुझे मार और शहर तुझे खा जाएगा।"),
            D("jord", "Then let it eat.", "तो खाने दे।"),
        ],
        "choice": L("Damon on his knees. A gun on the floor between you.", "डेमन घुटनों पर। तुम्हारे बीच फ़र्श पर एक बंदूक।"),
        "opts": [
            (L("Pull the trigger", "ट्रिगर दबाओ"), {"heat": 10},
             [D("damon", "You are no different, Jord.", "तू कोई अलग नहीं है, जॉर्ड।"),
              D("narrator", "The shot rolls across the concrete. Damon falls against the machine. Sparks reach the paper and the blackmail files burn.",
                "गोली कंक्रीट पर गूँजती है। डेमन मशीन से टकराकर गिरता है। चिंगारियाँ कागज़ तक पहुँचती हैं और ब्लैकमेल फाइलें जल उठती हैं।")]),
            (L("Rip the power cable", "बिजली की केबल खींच दो"), {"armor": -10},
             [D("narrator", "The cable whips and arcs. Damon lunges for the gun and the machine takes him instead.",
                "केबल कोड़े की तरह लहराकर चिंगारी छोड़ती है। डेमन बंदूक की ओर झपटता है और मशीन उसे निगल लेती है।"),
              D("narrator", "The ledger boxes catch. The blackmail files burn.", "बही के डिब्बे आग पकड़ते हैं। ब्लैकमेल फाइलें जल उठती हैं।")]),
        ],
    },
    # ---------------------------------------------------------------- MISSION 10
    {
        "year": "2012", "game": "scope", "final": True,
        "title": L("No Peace for the Outlaw", "डाकू के लिए शांति नहीं"),
        "narr": L(
            "Smoke over the harbor. The files are ash, but ash does not stop a city that smells blood. Bleeding and hunted, Jord drives Clara and Evan through back streets while the next wave of sirens closes in.",
            "बंदरगाह पर धुआँ। फाइलें राख हैं, पर राख उस शहर को नहीं रोकती जिसे ख़ून की गंध आ रही हो। घायल और पीछा किए जाते जॉर्ड, क्लारा और ईवन को पिछली गलियों से ले जाता है जबकि सायरनों की अगली लहर पास आती है।"),
        "dlg": [
            D("clara", "Left at the church. The safe house is two blocks down.", "चर्च से बाएँ। सेफ़ हाउस दो ब्लॉक आगे है।"),
            D("evan", "Dad, you're bleeding on the seat.", "पापा, आप सीट पर ख़ून टपका रहे हैं।"),
            D("jord", "It's nothing, kid. Keep your head down.", "कुछ नहीं, बेटा। सिर नीचे रखो।"),
            D("narrator", "Blue light slides along the wet brick behind them. The city has already chosen its next hunt.",
              "पीछे गीली ईंटों पर नीली रोशनी फिसलती है। शहर अपना अगला शिकार चुन चुका है।"),
        ],
        "choice": L("The safe house door stands open. The sirens are still coming.", "सेफ़ हाउस का दरवाज़ा खुला है। सायरन अब भी आ रहे हैं।"),
        "opts": [
            (L("Walk away so they never find the family", "चल दो ताकि वे परिवार तक न पहुँचें"), {"heat": 0},
             [D("narrator", "Clara steps inside. Jord watches through the rain-streaked window as she washes the blood from her hands. She does not look up.",
                "क्लारा भीतर जाती है। बारिश से धुँधली खिड़की से जॉर्ड देखता है कि वह हाथों से ख़ून धो रही है। वह नज़र नहीं उठाती।")]),
            (L("Step inside for one last look", "आख़िरी बार भीतर झाँक लो"), {"heat": 15},
             [D("evan", "Dad?", "पापा?"),
              D("jord", "Look after your mother.", "अपनी माँ का ख़याल रखना।"),
              D("narrator", "Through the rain-streaked window he watches Clara wash the blood from her hands. She does not look up.",
                "बारिश से धुँधली खिड़की से वह क्लारा को हाथों से ख़ून धोते देखता है। वह नज़र नहीं उठाती।")]),
        ],
        "ending": [
            D("narrator", "Jord walks away into the dark.", "जॉर्ड अँधेरे में चल देता है।"),
            D("narrator", "The outlaw got the people he loved. He did not get the peace.",
              "डाकू को वे लोग मिल गए जिन्हें वह चाहता था। उसे शांति नहीं मिली।"),
        ],
    },
]

CONTRACTS = [
    {"key": "vault", "game": "rings", "name": L("Midnight Vault Hit", "मध्यरात्रि तिजोरी वार"),
     "desc": L("A private vault, a sleeping guard. Crack the rings.", "एक निजी तिजोरी, एक सोता गार्ड। छल्ले खोलो।")},
    {"key": "wipe", "game": "circuit", "name": L("Evidence Server Wipe", "सबूत सर्वर सफ़ाया"),
     "desc": L("Walk the circuit grid and erase the trail.", "सर्किट ग्रिड पर चलो और निशान मिटा दो।")},
    {"key": "burner", "game": "scope", "name": L("Burner Signal Intercept", "बर्नर सिग्नल इंटरसेप्ट"),
     "desc": L("Lock onto a drifting signal before it dies.", "बहते सिग्नल को मरने से पहले पकड़ो।")},
]

UPGRADES = [
    {"key": "lockpick", "name": L("Lock-Pick Precision", "लॉक-पिक सटीकता"),
     "desc": L("Wider gaps on the vault rings.", "तिजोरी के छल्लों में चौड़े खाँचे।")},
    {"key": "jammer", "name": L("Signal Jammer", "सिग्नल जैमर"),
     "desc": L("Calmer guard AI, wider signal tolerance.", "शांत गार्ड एआई, सिग्नल में ज़्यादा छूट।")},
    {"key": "chassis", "name": L("Reinforced Chassis", "मज़बूत ढाँचा"),
     "desc": L("+20 max armor per level.", "हर स्तर पर +20 अधिकतम कवच।")},
    {"key": "overdrive", "name": L("Silent Overdrive", "साइलेंट ओवरड्राइव"),
     "desc": L("Heat cools faster, circuit paths show slower.", "हीट जल्दी ठंडी, सर्किट रास्ते धीमे दिखते हैं।")},
]


# ----------------------------------------------------------------- UI atoms
def btn(label, on_click, color=GOLD, width=None, text_color=INK):
    return ft.Container(
        content=ft.Text(label, weight=ft.FontWeight.BOLD, color=text_color, text_align=ft.TextAlign.CENTER, size=14),
        bgcolor=color, padding=14, border_radius=6, on_click=on_click, width=width,
        alignment=ft.Alignment(0, 0), ink=True)


def col(controls, spacing=14, align=ft.CrossAxisAlignment.CENTER):
    return ft.Column(controls, spacing=spacing, scroll=ft.ScrollMode.AUTO,
                     horizontal_alignment=align, expand=True)


def meter(label, value, color, width=92):
    return ft.Column([
        ft.Text(label, size=10, color=MUTED),
        ft.ProgressBar(value=clamp(value, 0, 1), width=width, color=color, bgcolor="#262a33"),
    ], spacing=2)


# ----------------------------------------------------------------- the game
class OBT:
    def __init__(self, page):
        self.page = page
        self.st = load_state()
        self.lex = load_lexicon()
        self.voice = DefaultVoiceNarration(page)
        self.voice.enabled = self.st.voice
        self.token = object()
        self.rebuild = None
        self.bar_host = ft.Container(padding=10, bgcolor="#0e0e13")
        self.body = ft.Container(expand=True, padding=14)
        self.root = ft.Column([self.bar_host, self.body], expand=True, spacing=0)

    # ---- text
    def t(self, d):
        if isinstance(d, dict):
            d = d.get(self.st.lang, d.get("en", ""))
        return fill_tokens(d, self.st.lang, self.lex)

    def ui(self, key):
        return self.t(S[key])

    def speak(self, text):
        if self.voice.enabled:
            self.page.run_task(self.voice.speak, text, self.st.lang)

    # ---- state
    def save(self):
        try:
            with open(SAVE_PATH, "w", encoding="utf-8") as f:
                json.dump(asdict(self.st), f, ensure_ascii=False, indent=2)
        except Exception:
            pass

    def max_armor(self):
        return 100 + 20 * self.st.upgrades["chassis"]

    def apply(self, eff):
        s = self.st
        s.cash = max(0, s.cash + eff.get("cash", 0))
        s.heat = clamp(s.heat + eff.get("heat", 0), 0, 100)
        s.armor = clamp(s.armor + eff.get("armor", 0), 1, self.max_armor())
        self.refresh_bar()

    # ---- chrome
    def _bar(self):
        s = self.st
        voice_btn = ft.IconButton(
            icon=ft.Icons.VOLUME_UP if self.voice.enabled else ft.Icons.VOLUME_OFF,
            icon_color=GOLD, on_click=self.toggle_voice)
        lang_btn = ft.Container(
            content=ft.Row([ft.Icon(ft.Icons.TRANSLATE, color=INK, size=16),
                            ft.Text("हिन्दी" if s.lang == "en" else "EN", color=INK,
                                    weight=ft.FontWeight.BOLD, size=13)], spacing=4),
            bgcolor=GOLD, padding=8, border_radius=6, on_click=self.toggle_lang)
        top = ft.Row([ft.Text("OBT", size=20, weight=ft.FontWeight.BOLD, color=GOLD),
                      ft.Row([voice_btn, lang_btn], spacing=4)],
                     alignment=ft.MainAxisAlignment.SPACE_BETWEEN)
        stats = ft.Row([
            meter(self.ui("heat"), s.heat / 100, RED),
            meter(self.ui("armor"), s.armor / self.max_armor(), "#4a90d9"),
            ft.Text(f"{self.ui('cash')} ${s.cash}", size=12, color=GREEN, weight=ft.FontWeight.BOLD),
        ], alignment=ft.MainAxisAlignment.SPACE_BETWEEN)
        return ft.Column([top, stats], spacing=4)

    def refresh_bar(self):
        self.bar_host.content = self._bar()
        self.page.update()

    def toggle_voice(self, e):
        self.voice.enabled = not self.voice.enabled
        self.st.voice = self.voice.enabled
        if not self.voice.enabled:
            self.page.run_task(self.voice.stop)
        self.save()
        self.refresh_bar()

    def toggle_lang(self, e):
        self.st.lang = "hi" if self.st.lang == "en" else "en"
        self.save()
        self.refresh_bar()
        if self.rebuild:
            self.rebuild()

    def mount(self):
        self.page.controls.clear()
        self.page.add(self.root)

    def show(self, content, rebuild=None):
        self.token = object()
        self.rebuild = rebuild
        self.body.content = content
        self.refresh_bar()

    def message(self, title, body, buttons, color=GOLD):
        def render():
            self.show(col([
                ft.Text(self.t(title), size=24, weight=ft.FontWeight.BOLD, color=color, text_align=ft.TextAlign.CENTER),
                ft.Text(self.t(body), size=15, color="#d0d3da", text_align=ft.TextAlign.CENTER),
                *[btn(self.t(lbl), fn, width=260) for lbl, fn in buttons],
            ], spacing=18), render)
        render()

    # ---- start screens
    def show_language_screen(self):
        self.mount()
        self.page.bgcolor = "#08080b"
        self.page.title = "ONE BULLET TRUTH (OBT)"

        def pick(lg):
            self.st.lang = lg
            self.save()
            self.show_menu()
        self.show(col([
            ft.Text("ONE BULLET TRUTH", size=30, weight=ft.FontWeight.BOLD, color=GOLD, text_align=ft.TextAlign.CENTER),
            ft.Text("QDOT GAMES", size=12, color=MUTED),
            ft.Container(height=20),
            btn("ENGLISH", lambda e: pick("en"), width=240),
            btn("हिन्दी", lambda e: pick("hi"), width=240),
        ], spacing=16))

    def show_menu(self):
        def render():
            items = [
                ft.Text("ONE BULLET TRUTH", size=30, weight=ft.FontWeight.BOLD, color=GOLD, text_align=ft.TextAlign.CENTER),
                ft.Text("(OBT)", size=14, color=MUTED),
                ft.Text(self.ui("tag"), size=14, italic=True, color="#b5b8c0", text_align=ft.TextAlign.CENTER),
                ft.Container(height=16),
            ]
            if self.st.next_mission > 0 or self.st.finished:
                items.append(btn(self.ui("continue"), lambda e: self.show_hub(), width=260))
            else:
                items.append(btn(self.ui("begin"), lambda e: self.start_mission(0), width=260))
            items.append(btn(self.ui("new"), self.new_game, color="#4a4f5a", width=260, text_color="#ffffff"))
            self.show(col(items, spacing=14), render)
        render()

    def new_game(self, e=None):
        lang = self.st.lang
        self.st = State(lang=lang, voice=self.voice.enabled)
        self.save()
        self.start_mission(0)

    # ---- mission chain
    def mlabel(self, idx):
        return self.ui("prologue") if idx == 0 else f"{self.ui('mission')} {idx}"

    def start_mission(self, idx):
        m = MISSIONS[idx]

        def after_narr():
            self.dialogue(m["dlg"], idx, after_dlg)

        def after_dlg():
            self.run_game(m["game"], idx, after_game)

        def after_game():
            self.choice_screen(m, idx, after_choice)

        def after_choice(opt):
            self.apply(opt[1])
            self.dialogue(opt[2], idx, after_cons)

        def after_cons():
            if m.get("ending"):
                self.dialogue(m["ending"], idx, lambda: self.complete_mission(idx))
            else:
                self.complete_mission(idx)

        self.narrative(m, idx, after_narr)

    def narrative(self, m, idx, on_done):
        def render():
            text = self.t(m["narr"])
            self.show(col([
                ft.Text(f"{self.mlabel(idx)}  |  {m['year']}", size=12, color=MUTED),
                ft.Text(self.t(m["title"]), size=26, weight=ft.FontWeight.BOLD, color=GOLD, text_align=ft.TextAlign.CENTER),
                ft.Container(content=ft.Text(text, size=16, color="#d0d3da", italic=True),
                             bgcolor=PANEL, padding=16, border_radius=8),
                btn(self.ui("begin"), lambda e: on_done(), width=220),
            ], spacing=18), render)
            self.speak(text)
        render()

    def dialogue(self, lines, idx, on_done):
        pos = [0]

        def advance(e=None):
            pos[0] += 1
            if pos[0] >= len(lines):
                on_done()
            else:
                render()

        def render():
            who, tx = lines[pos[0]]
            name, color = SPEAKERS[who]
            text = self.t(tx)
            card = [ft.Text(self.t(name), size=13, weight=ft.FontWeight.BOLD, color=color)] if name else []
            card.append(ft.Text(text, size=18, color="#e6e8ec", italic=(name is None)))
            view = ft.Container(
                expand=True, on_click=advance, content=ft.Column([
                    ft.Text(f"{self.mlabel(idx)}  |  {pos[0] + 1}/{len(lines)}", size=11, color=MUTED),
                    ft.Container(height=30),
                    ft.Container(content=ft.Column(card, spacing=10), bgcolor=PANEL, padding=20, border_radius=8),
                    ft.Container(expand=True),
                    ft.Text(self.ui("tap"), size=12, color=MUTED, text_align=ft.TextAlign.CENTER),
                ], expand=True, horizontal_alignment=ft.CrossAxisAlignment.CENTER))
            self.show(view, render)
            self.speak(text)
        render()

    def choice_screen(self, m, idx, on_pick):
        def render():
            self.show(col([
                ft.Text(self.ui("choice"), size=12, color=RED, text_align=ft.TextAlign.CENTER),
                ft.Text(self.t(m["choice"]), size=20, weight=ft.FontWeight.BOLD, color="#e6e8ec",
                        text_align=ft.TextAlign.CENTER),
                *[btn(self.t(o[0]), lambda e, o=o: on_pick(o), width=300) for o in m["opts"]],
            ], spacing=18), render)
        render()

    def complete_mission(self, idx):
        s = self.st
        reward = 250 + 60 * idx
        s.cash += reward
        s.next_mission = max(s.next_mission, idx + 1)
        s.heat = max(0, s.heat - 12 - 5 * s.upgrades["overdrive"])
        s.armor = min(self.max_armor(), s.armor + 30)
        if MISSIONS[idx].get("final"):
            s.finished = True
        self.save()
        self.refresh_bar()
        body = L(f"Reward: ${reward}.", f"इनाम: ${reward}।")
        self.message(S["complete"], body, [(S["epilogue_btn"] if s.finished else S["hub"], lambda e: self.show_hub())],
                     color=GREEN)

    # ---- game dispatch
    def run_game(self, kind, diff, on_success, on_abort=None):
        def result(ok):
            if ok:
                on_success()
            else:
                self.game_failed(lambda e=None: self.run_game(kind, diff, on_success, on_abort), on_abort)
        {"rings": self.game_rings, "circuit": self.game_circuit, "scope": self.game_scope}[kind](diff, result)

    def game_failed(self, retry, abort):
        s = self.st
        s.armor -= 18
        s.heat = min(s.heat + 8, 70)
        body = S["fail_body"]
        if s.armor <= 0:
            s.armor = 25
            s.cash = max(0, s.cash - min(s.cash, 150))
            body = S["down_body"]
        self.save()
        self.refresh_bar()
        buttons = [(S["retry"], retry)]
        if abort:
            buttons.append((S["back"], lambda e: abort()))
        self.message(S["fail_title"], body, buttons, color=RED)

    def ai_tick(self, ai, strikes):
        act, p = ai.decide(self.st.heat, strikes)
        self.st.heat = min(100, self.st.heat + SecurityAI.COST[act] + 3)
        self.refresh_bar()
        return act, p

    def ai_line(self, act, p):
        return f"{self.ui('ai')}: {self.t(AI_NAMES[act])}  |  {self.ui('pressure')} {int((p[2] + p[3]) * 100)}%"

    def game_frame(self, kind, hint, widgets, hud, ailab):
        return col([
            ft.Text(self.t(GAME_NAMES[kind]), size=18, weight=ft.FontWeight.BOLD, color=GOLD),
            ft.Text(hint, size=12, color=MUTED, text_align=ft.TextAlign.CENTER),
            *widgets, hud, ailab,
        ], spacing=10)

    # ---- GAME 1: safe vault rings
    def game_rings(self, diff, done):
        st = self.st
        ai = SecurityAI(diff, st.upgrades["jammer"])
        twopi = 2 * math.pi
        n = 3 if diff < 7 else 4
        gap = max(0.6, 0.95 - 0.035 * diff + 0.14 * st.upgrades["lockpick"])
        speeds = [(0.9 + 0.28 * i + 0.07 * diff) * random.choice((-1, 1)) for i in range(n)]
        ang = [random.uniform(0, twopi) for _ in range(n)]
        locked = [False] * n
        cur, strikes, finished = [0], [0], [False]
        radii = [150 - 34 * i for i in range(n)]
        canvas = cv.Canvas(width=320, height=320)
        hud = ft.Text("", size=13, color="#d0d3da")
        ailab = ft.Text("", size=12, color=RED)

        def set_hud():
            hud.value = f"{self.ui('strikes')}: {strikes[0]}/3   |   {sum(locked)}/{n}"
            p = ai.probs(st.heat, strikes[0])
            ailab.value = self.ai_line(max(range(4), key=lambda i: p[i]), p)

        def draw():
            shapes = [cv.Circle(x=160, y=160, radius=158, paint=ft.Paint(color="#111318", style=ft.PaintingStyle.FILL))]
            for i, r in enumerate(radii):
                c = GREEN if locked[i] else (GOLD if i == cur[0] else "#4a4f5a")
                shapes.append(cv.Arc(x=160 - r, y=160 - r, width=2 * r, height=2 * r,
                                     start_angle=ang[i] + gap / 2, sweep_angle=twopi - gap, use_center=False,
                                     paint=ft.Paint(color=c, style=ft.PaintingStyle.STROKE, stroke_width=10)))
            shapes.append(cv.Line(x1=160, y1=160, x2=160, y2=4,
                                  paint=ft.Paint(color=RED, style=ft.PaintingStyle.STROKE, stroke_width=2)))
            shapes.append(cv.Circle(x=160, y=160, radius=6, paint=ft.Paint(color=RED, style=ft.PaintingStyle.FILL)))
            canvas.shapes = shapes

        def aligned(i):
            d = (ang[i] + math.pi / 2 + math.pi) % twopi - math.pi
            return abs(d) < gap / 2 - 0.03

        async def end(ok):
            tok = self.token
            await asyncio.sleep(0.5)
            if tok is self.token:
                done(ok)

        def lock(e):
            if finished[0]:
                return
            i = cur[0]
            if aligned(i):
                locked[i] = True
                cur[0] += 1
                if cur[0] >= n:
                    finished[0] = True
                    self.page.run_task(end, True)
            else:
                strikes[0] += 1
                act, p = self.ai_tick(ai, strikes[0])
                ailab.value = self.ai_line(act, p)
                if strikes[0] >= 3 or st.heat >= 100:
                    finished[0] = True
                    self.page.run_task(end, False)
            hud.value = f"{self.ui('strikes')}: {strikes[0]}/3   |   {sum(locked)}/{n}"
            self.page.update()

        async def loop(tok):
            while tok is self.token and not finished[0]:
                for i in range(n):
                    if not locked[i]:
                        ang[i] += speeds[i] * 0.04
                draw()
                try:
                    canvas.update()
                except Exception:
                    pass
                await asyncio.sleep(0.04)

        set_hud()
        draw()
        self.show(self.game_frame("rings", self.ui("rings_hint"), [canvas, btn(self.ui("lock"), lock, width=220)], hud, ailab))
        self.page.run_task(loop, self.token)

    # ---- GAME 2: security circuit node grid
    def game_circuit(self, diff, done):
        st = self.st
        ai = SecurityAI(diff, st.upgrades["jammer"])
        length = min(8, 4 + diff // 3)
        seq = []
        while len(seq) < length:
            v = random.randrange(9)
            if not seq or seq[-1] != v:
                seq.append(v)
        pos, strikes, accepting, finished = [0], [0], [False], [False]
        centers = [45, 140, 235]
        line_paint = ft.Paint(color="#2c313c", style=ft.PaintingStyle.STROKE, stroke_width=3)
        lines = []
        for k in range(3):
            lines.append(cv.Line(x1=45, y1=centers[k], x2=235, y2=centers[k], paint=line_paint))
            lines.append(cv.Line(x1=centers[k], y1=45, x2=centers[k], y2=235, paint=line_paint))
        lines.append(cv.Line(x1=45, y1=45, x2=235, y2=235, paint=line_paint))
        lines.append(cv.Line(x1=235, y1=45, x2=45, y2=235, paint=line_paint))
        base = cv.Canvas(shapes=lines, width=280, height=280)
        cells = []
        for i in range(9):
            r, c = divmod(i, 3)
            cells.append(ft.Container(
                left=centers[c] - 35, top=centers[r] - 35, width=70, height=70, border_radius=35,
                bgcolor="#1c1f26", alignment=ft.Alignment(0, 0),
                content=ft.Text(f"{'ABC'[r]}{c + 1}", color=MUTED, weight=ft.FontWeight.BOLD),
                on_click=lambda e, i=i: tap(i)))
        stack = ft.Stack([base] + cells, width=280, height=280)
        hud = ft.Text("", size=13, color="#d0d3da")
        ailab = ft.Text("", size=12, color=RED)

        def paint(i, color):
            cells[i].bgcolor = color
            self.page.update()

        async def flash(i, color):
            paint(i, color)
            await asyncio.sleep(0.25)
            paint(i, "#1c1f26")

        async def show_seq(tok):
            accepting[0] = False
            hud.value = self.ui("memorize")
            self.page.update()
            await asyncio.sleep(0.6)
            delay = 0.55 + 0.08 * st.upgrades["overdrive"]
            for i in seq:
                if tok is not self.token:
                    return
                paint(i, GOLD)
                await asyncio.sleep(delay)
                paint(i, "#1c1f26")
                await asyncio.sleep(0.18)
            hud.value = f"{self.ui('repeat')}  {self.ui('strikes')}: {strikes[0]}/2"
            accepting[0] = True
            self.page.update()

        async def end(ok):
            tok = self.token
            await asyncio.sleep(0.5)
            if tok is self.token:
                done(ok)

        def tap(i):
            if not accepting[0] or finished[0]:
                return
            if i == seq[pos[0]]:
                self.page.run_task(flash, i, GREEN)
                pos[0] += 1
                if pos[0] >= len(seq):
                    finished[0] = True
                    self.page.run_task(end, True)
            else:
                strikes[0] += 1
                self.page.run_task(flash, i, RED)
                act, p = self.ai_tick(ai, strikes[0])
                ailab.value = self.ai_line(act, p)
                if strikes[0] >= 2 or st.heat >= 100:
                    finished[0] = True
                    self.page.run_task(end, False)
                else:
                    pos[0] = 0
                    self.page.run_task(show_seq, self.token)
            self.page.update()

        p0 = ai.probs(st.heat, 0)
        ailab.value = self.ai_line(max(range(4), key=lambda i: p0[i]), p0)
        self.show(self.game_frame("circuit", self.ui("repeat"), [stack], hud, ailab))
        self.page.run_task(show_seq, self.token)

    # ---- GAME 3: encrypted signal oscilloscope
    def game_scope(self, diff, done):
        st = self.st
        ai = SecurityAI(diff, st.upgrades["jammer"])
        base = random.uniform(1.8, 4.8)
        drift = min(0.9, 0.25 + 0.06 * diff)
        tol = max(0.12, 0.3 - 0.012 * diff + 0.06 * st.upgrades["jammer"])
        freq, t, strikes, finished = [3.0], [0.0], [0], [False]
        canvas = cv.Canvas(width=320, height=200)
        hud = ft.Text("", size=13, color="#d0d3da")
        ailab = ft.Text("", size=12, color=RED)

        def target():
            return base + drift * math.sin(t[0] * 0.7)

        def wave(f, ph, amp, color, w):
            els = [cv.Path.MoveTo(x=0, y=100 + amp * math.sin(ph))]
            for x in range(4, 321, 4):
                els.append(cv.Path.LineTo(x=x, y=100 + amp * math.sin(2 * math.pi * f * x / 320 + ph)))
            return cv.Path(elements=els, paint=ft.Paint(color=color, style=ft.PaintingStyle.STROKE, stroke_width=w))

        def draw():
            gp = ft.Paint(color="#20242c", style=ft.PaintingStyle.STROKE, stroke_width=1)
            shapes = [cv.Rect(x=0, y=0, width=320, height=200, paint=ft.Paint(color="#0c0e12", style=ft.PaintingStyle.FILL))]
            for k in range(1, 8):
                shapes.append(cv.Line(x1=k * 40, y1=0, x2=k * 40, y2=200, paint=gp))
            for k in range(1, 5):
                shapes.append(cv.Line(x1=0, y1=k * 40, x2=320, y2=k * 40, paint=gp))
            shapes.append(wave(target(), t[0] * 2.0, 60, "#7a2f2f", 2))
            shapes.append(wave(freq[0], t[0] * 2.0, 60, GREEN, 3))
            canvas.shapes = shapes

        def quality():
            return int(clamp(1 - abs(freq[0] - target()) / 1.2, 0, 1) * 100)

        def set_hud():
            hud.value = f"{self.ui('quality')}: {quality()}%   |   {self.ui('strikes')}: {strikes[0]}/3"

        def on_slide(e):
            freq[0] = float(e.control.value)

        async def end(ok):
            tok = self.token
            await asyncio.sleep(0.5)
            if tok is self.token:
                done(ok)

        def lock(e):
            if finished[0]:
                return
            if abs(freq[0] - target()) <= tol:
                finished[0] = True
                hud.value = f"{self.ui('quality')}: 100%"
                self.page.run_task(end, True)
            else:
                strikes[0] += 1
                act, p = self.ai_tick(ai, strikes[0])
                ailab.value = self.ai_line(act, p)
                if strikes[0] >= 3 or st.heat >= 100:
                    finished[0] = True
                    self.page.run_task(end, False)
            self.page.update()

        async def loop(tok):
            while tok is self.token and not finished[0]:
                t[0] += 0.04
                draw()
                set_hud()
                try:
                    canvas.update()
                    hud.update()
                except Exception:
                    pass
                await asyncio.sleep(0.04)

        p0 = ai.probs(st.heat, 0)
        ailab.value = self.ai_line(max(range(4), key=lambda i: p0[i]), p0)
        draw()
        set_hud()
        slider = ft.Slider(min=1.0, max=6.0, value=3.0, on_change=on_slide)
        self.show(self.game_frame("scope", self.ui("freq"), [canvas, slider, btn(self.ui("lock"), lock, width=220)], hud, ailab))
        self.page.run_task(loop, self.token)

    # ---- Vespera underground hub
    def show_hub(self):
        s = self.st

        def render():
            items = [
                ft.Text(self.ui("hub"), size=22, weight=ft.FontWeight.BOLD, color=GOLD, text_align=ft.TextAlign.CENTER),
                ft.Text(self.ui("hub_sub"), size=12, italic=True, color=MUTED, text_align=ft.TextAlign.CENTER),
            ]
            if s.next_mission < len(MISSIONS):
                nm = MISSIONS[s.next_mission]
                items.append(btn(f"{self.ui('next')}: {self.mlabel(s.next_mission)} - {self.t(nm['title'])}",
                                 lambda e: self.start_mission(s.next_mission), width=320))
            else:
                items.append(ft.Text(self.ui("done_all"), size=13, color=GREEN, text_align=ft.TextAlign.CENTER))
            items.append(ft.Text(self.ui("contracts"), size=13, weight=ft.FontWeight.BOLD, color=GOLD))
            for c in CONTRACTS:
                items.append(ft.Container(
                    bgcolor=PANEL, padding=12, border_radius=8, width=320, on_click=lambda e, c=c: self.start_contract(c),
                    content=ft.Column([
                        ft.Text(self.t(c["name"]), weight=ft.FontWeight.BOLD, color="#e6e8ec"),
                        ft.Text(self.t(c["desc"]), size=12, color=MUTED),
                    ], spacing=3)))
            items.append(btn(self.ui("shop"), lambda e: self.show_shop(), color="#4a90d9", width=320, text_color="#ffffff"))
            items.append(btn(self.ui("save"), self.manual_save, color="#4a4f5a", width=320, text_color="#ffffff"))
            items.append(btn(self.ui("menu"), lambda e: self.show_menu(), color="#2c313c", width=320, text_color="#ffffff"))
            self.show(col(items, spacing=12), render)
        render()

    def manual_save(self, e=None):
        self.save()
        self.message(S["saved"], L("", ""), [(S["hub"], lambda e: self.show_hub())], color=GREEN)

    def start_contract(self, c):
        s = self.st
        diff = max(2, s.next_mission)
        reward = random.randint(160, 320) + 25 * s.next_mission

        def win():
            s.cash += reward
            s.heat = min(100, s.heat + 6)
            s.contracts_done += 1
            self.save()
            self.refresh_bar()
            self.message(S["contract_done"], L(f"+${reward}", f"+${reward}"),
                         [(S["hub"], lambda e: self.show_hub()),
                          (c["name"], lambda e: self.start_contract(c))], color=GREEN)
        self.run_game(c["game"], diff, win, on_abort=self.show_hub)

    def show_shop(self):
        s = self.st

        def render():
            items = [
                ft.Text(self.ui("shop"), size=22, weight=ft.FontWeight.BOLD, color="#4a90d9"),
                ft.Text(f"{self.ui('cash')} ${s.cash}", size=14, color=GREEN, weight=ft.FontWeight.BOLD),
            ]
            for u in UPGRADES:
                lvl = s.upgrades[u["key"]]
                cost = 300 * (lvl + 1)
                action = (ft.Text(self.ui("max"), color=GREEN, weight=ft.FontWeight.BOLD) if lvl >= 3
                          else btn(f"{self.ui('buy')} ${cost}", lambda e, u=u, cost=cost: self.buy(u, cost), width=150))
                items.append(ft.Container(
                    bgcolor=PANEL, padding=12, border_radius=8, width=320,
                    content=ft.Column([
                        ft.Text(self.t(u["name"]), weight=ft.FontWeight.BOLD, color="#e6e8ec"),
                        ft.Text(self.t(u["desc"]), size=12, color=MUTED),
                        ft.Text(f"{self.ui('level')} {lvl}/3", size=12, color=GOLD),
                        action,
                    ], spacing=4)))
            items.append(btn(self.ui("back"), lambda e: self.show_hub(), color="#2c313c", width=320, text_color="#ffffff"))
            self.show(col(items, spacing=12), render)
        render()

    def buy(self, u, cost):
        s = self.st
        if s.cash < cost or s.upgrades[u["key"]] >= 3:
            self.page.snack_bar = ft.SnackBar(ft.Text(self.ui("poor")))
            try:
                self.page.snack_bar.open = True
                self.page.update()
            except Exception:
                pass
            return
        s.cash -= cost
        s.upgrades[u["key"]] += 1
        if u["key"] == "chassis":
            s.armor = min(self.max_armor(), s.armor + 20)
        self.save()
        self.refresh_bar()
        self.show_shop()


# ----------------------------------------------------------------- entry
async def main(page: ft.Page):
    page.title = "ONE BULLET TRUTH (OBT)"
    page.theme_mode = ft.ThemeMode.DARK
    page.bgcolor = "#08080b"
    page.padding = 0
    app = OBT(page)
    await play_qdot_heist_intro(page, on_complete=app.show_language_screen)


if __name__ == "__main__":
    ft.run(main)
