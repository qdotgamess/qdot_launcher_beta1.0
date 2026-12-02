#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ONE BULLET TRUTH - A Crime-Noir Heist (Batch 1)
QDot Games

Batch 1 contents
    * Core engine: bilingual (en / hi) story runner, auto-save, top-bar language toggle
    * DefaultVoiceNarration: client-side Web Speech API narration (zero server load),
      with an extensible `custom_ai_tts_endpoint` slot for a future AI TTS model
    * qdot_prob_core style ProbSecurityAI: tap-pattern tracking + Softmax cognitive pressure
    * SafeTumblerMiniGame and SignalDecoderMiniGame (pure code-generated 2D visuals)
    * 2005 Prologue, 2012 Mission 1, 2012 Mission 2
    * External slot for Mission 3, loaded from `grok_pack_1.json` when present

Run (desktop window):      python jord_ramond_game.py
Run (web / phone browser): python jord_ramond_game.py --web [--port 8550]
Launcher hook:             import jord_ramond_game
                           jord_ramond_game.run_game(custom_ai_tts_endpoint="https://host/tts")

Optional environment variables
    QDOT_CUSTOM_TTS_URL   custom AI TTS endpoint (POST {"text","lang"} -> audio blob)
    QDOT_SAVE_PATH        override the local JSON save file location
    QDOT_PACK_PATH        override the Mission Pack 1 file location

grok_pack_1.json schema (Mission 3 slot)
    {
      "pack": "Grok Mission Pack 1",
      "missions": [
        {
          "id": "m3", "year": "2012",
          "title": {"en": "A Jar on the Desk", "hi": "..."},
          "nodes": [
            {"t": "scene", "visual": "dark", "title": {"en": "...", "hi": "..."}},
            {"t": "line", "who": "damon", "text": {"en": "...", "hi": "..."}},
            {"t": "game", "kind": "tumbler" | "decoder", "d": 1-3},
            {"t": "choice", "id": "m3_x", "options": [
                {"text": {"en": "...", "hi": "..."}, "set": {"flag": "value"},
                 "reply": [{"who": "jord", "text": {"en": "...", "hi": "..."}}]}]},
            {"t": "end"}
          ]
        }
      ]
    }
    visual: rain, vault, alarm, circuit, wave, cards, garage, feed, dock, prison, dark
    who:    narr, jord, damon, silas, clara, evan, note, thug (any other string is shown as-is)
"""
from __future__ import annotations

import asyncio
import inspect
import json
import math
import os
import random
import sys
import time
from collections import deque
from dataclasses import dataclass, field
from typing import Any, Callable, Optional

import flet as ft

# ----------------------------------------------------------------------------
# Paths and runtime configuration
# ----------------------------------------------------------------------------
try:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))
except NameError:  # pragma: no cover
    BASE_DIR = os.getcwd()

GROK_PACK_FILE = "grok_pack_1.json"
SAVE_FILE = "jord_ramond_save.json"
SAVE_VERSION = 1


@dataclass
class RuntimeConfig:
    custom_ai_tts_endpoint: Optional[str] = None
    save_path: str = ""
    pack_path: str = ""

    def __post_init__(self):
        if not self.custom_ai_tts_endpoint:
            self.custom_ai_tts_endpoint = os.environ.get("QDOT_CUSTOM_TTS_URL") or None
        if not self.save_path:
            self.save_path = os.environ.get("QDOT_SAVE_PATH") or os.path.join(BASE_DIR, SAVE_FILE)
        if not self.pack_path:
            self.pack_path = os.environ.get("QDOT_PACK_PATH") or ""


RUNTIME = RuntimeConfig()

# ----------------------------------------------------------------------------
# Palette
# ----------------------------------------------------------------------------
BG = "#0b0e14"
BG2 = "#0f131c"
PANEL = "#141a26"
PANEL2 = "#1b2333"
LINE = "#2a3550"
TEXT = "#e6e9ef"
MUTED = "#8a93a6"
AMBER = "#f2b134"
AMBER_DIM = "#8a6a2a"
CYAN = "#35d0e6"
RED = "#e5484d"
GREEN = "#3fcf8e"

# ----------------------------------------------------------------------------
# Flet compatibility helpers (0.2x ... 0.80+ / 1.x)
# ----------------------------------------------------------------------------


def _pad(l: float = 0, t: float = 0, r: float = 0, b: float = 0):
    return ft.Padding(left=l, top=t, right=r, bottom=b)


def _pad_all(v: float):
    return _pad(v, v, v, v)


def _pad_sym(h: float = 0, v: float = 0):
    return _pad(h, v, h, v)


def _border_all(width: float, color: str):
    side = ft.BorderSide(width, color)
    return ft.Border(left=side, top=side, right=side, bottom=side)


def _center():
    return ft.Alignment(0, 0)


def _alpha(hex_rgb: str, a: float) -> str:
    h = hex_rgb.lstrip("#")[-6:]
    return "#%02x%s" % (max(0, min(255, int(a * 255))), h)


def _ic(name: str):
    return getattr(ft.Icons, name, ft.Icons.CIRCLE)


def _upd(ctrl) -> None:
    try:
        ctrl.update()
    except Exception:
        pass


def _page_reset(page) -> None:
    try:
        page.controls.clear()
    except Exception:
        try:
            page.clean()
        except Exception:
            pass


def make_button(label: str, on_click: Callable, icon: Optional[str] = None, color: str = AMBER,
                filled: bool = True, width: Optional[float] = None, size: int = 14):
    """Tap button built from a Container. `on_click` is a zero-arg sync or async callable."""
    fg = BG if filled else color
    items: list = []
    if icon:
        items.append(ft.Icon(_ic(icon), color=fg, size=size + 4))
    txt = ft.Text(label, color=fg, weight=ft.FontWeight.BOLD, size=size, text_align=ft.TextAlign.CENTER)
    items.append(txt)

    async def _handler(e=None):
        res = on_click()
        if inspect.isawaitable(res):
            await res

    c = ft.Container(
        content=ft.Row(items, alignment=ft.MainAxisAlignment.CENTER, spacing=8, tight=True),
        bgcolor=color if filled else None,
        border=None if filled else _border_all(1.5, color),
        border_radius=10,
        padding=_pad_sym(16, 12),
        width=width,
        alignment=_center(),
        on_click=_handler,
    )
    c.data = txt
    return c


def make_icon_button(icon: str, on_click: Callable, color: str = TEXT, size: int = 20, box: int = 38,
                     bg: Optional[str] = None):
    async def _handler(e=None):
        res = on_click()
        if inspect.isawaitable(res):
            await res

    return ft.Container(
        content=ft.Icon(_ic(icon), color=color, size=size),
        width=box, height=box, border_radius=box / 2, alignment=_center(),
        bgcolor=bg, on_click=_handler,
    )


class Meter:
    """Thin horizontal meter built from two containers."""

    def __init__(self, width: float, color: str, height: float = 8):
        self.width = width
        self.fill = ft.Container(width=0, height=height, bgcolor=color, border_radius=height / 2)
        self.box = ft.Container(content=self.fill, width=width, height=height,
                                bgcolor=PANEL2, border_radius=height / 2)

    def set(self, frac: float, color: Optional[str] = None):
        self.fill.width = max(0.0, min(1.0, frac)) * self.width
        if color:
            self.fill.bgcolor = color


# ----------------------------------------------------------------------------
# Bilingual UI strings
# ----------------------------------------------------------------------------
STR: dict[str, tuple[str, str]] = {
    "app_title": ("ONE BULLET TRUTH", "जॉर्ड रेमंड"),
    "subtitle": ("A Crime-Noir Heist", "एक क्राइम-नॉयर हाइस्ट"),
    "choose_lang": ("Choose your language", "अपनी भाषा चुनें"),
    "new_game": ("New Game", "नया खेल"),
    "new_game_confirm": ("Tap again to erase progress", "प्रगति मिटाने के लिए फिर टैप करें"),
    "continue": ("Continue", "जारी रखें"),
    "chapters": ("Chapters", "अध्याय"),
    "settings": ("Settings", "सेटिंग्स"),
    "back": ("Back", "वापस"),
    "menu": ("Main Menu", "मुख्य मेनू"),
    "tap_continue": ("Tap to continue", "आगे बढ़ने के लिए टैप करें"),
    "locked": ("Locked", "बंद"),
    "completed": ("Completed", "पूर्ण"),
    "available": ("Available", "उपलब्ध"),
    "begin": ("Begin", "शुरू करें"),
    "chapter_done": ("Chapter complete", "अध्याय पूर्ण"),
    "next_mission": ("Next mission", "अगला मिशन"),
    "retry": ("Retry", "फिर कोशिश करें"),
    "skip_assist": ("Assist: skip this lock", "सहायता: यह ताला छोड़ें"),
    "start": ("Start", "शुरू"),
    "lock_pin": ("LOCK PIN", "पिन लॉक करें"),
    "lock_signal": ("LOCK SIGNAL", "सिग्नल लॉक करें"),
    "alert": ("Alert", "अलर्ट"),
    "pressure": ("Guard pressure", "गार्ड पर दबाव"),
    "time": ("Time", "समय"),
    "sync": ("Sync", "तालमेल"),
    "phase": ("Phase", "फ़ेज़"),
    "freq": ("Frequency", "आवृत्ति"),
    "incoming": ("Incoming (encrypted)", "आने वाला (एन्क्रिप्टेड)"),
    "decoder": ("Your decoder", "आपका डिकोडर"),
    "tumbler_title": ("Vault Tumblers", "तिजोरी के टम्बलर"),
    "decoder_title": ("Signal Decoder", "सिग्नल डिकोडर"),
    "tumbler_help": (
        "Three rings, three pins. Tap LOCK PIN when the amber marker crosses the green pin. "
        "Work from the outer ring inward. Sloppy taps feed the guard.",
        "तीन छल्ले, तीन पिन। जब एम्बर निशान हरे पिन को पार करे तो पिन लॉक करें पर टैप करें। "
        "बाहरी छल्ले से भीतर की ओर बढ़ें। लापरवाह टैप गार्ड को सतर्क करते हैं।"),
    "decoder_help": (
        "Match your decoder wave to the incoming wave: set the frequency first, then trim the phase. "
        "Tap LOCK SIGNAL when Sync is high. The guard may jam the line.",
        "अपनी डिकोडर तरंग को आने वाली तरंग से मिलाएँ: पहले आवृत्ति तय करें, फिर फ़ेज़ ठीक करें। "
        "तालमेल ऊँचा हो तो सिग्नल लॉक करें पर टैप करें। गार्ड लाइन जाम कर सकता है।"),
    "pin_set": ("Pin %d set.", "पिन %d लग गया।"),
    "pin_miss": ("Missed the pin.", "पिन चूक गया।"),
    "sig_miss": ("Signal not aligned.", "सिग्नल मिला नहीं।"),
    "ai_lock": ("The guard locks onto your rhythm.", "गार्ड ने आपकी लय पकड़ ली।"),
    "ai_wrong": ("The guard sweeps the wrong sector.", "गार्ड ग़लत हिस्से की तलाशी ले रहा है।"),
    "ai_hesitate": ("The guard hesitates.", "गार्ड झिझक गया।"),
    "ai_radio": ("The guard radios a status check.", "गार्ड ने रेडियो पर हाल पूछा।"),
    "jammed": ("Line jammed. Phase knocked off.", "लाइन जाम। फ़ेज़ बिगड़ गया।"),
    "game_won": ("Lock cracked.", "ताला खुल गया।"),
    "game_won_sig": ("Signal locked. Relay open.", "सिग्नल लॉक। रिले खुल गया।"),
    "detected": ("Detected. The alarm is live.", "पकड़े गए। अलार्म चालू है।"),
    "timeout": ("Out of time.", "समय समाप्त।"),
    "voice_test": ("Test voice", "आवाज़ जाँचें"),
    "voice_test_line": ("Thirty seconds.", "तीस सेकंड।"),
    "voice_note": (
        "Uses your own device voice (Web Speech API). Nothing runs on the server. "
        "Works in a browser session; desktop builds show no sound.",
        "यह आपके अपने डिवाइस की आवाज़ (वेब स्पीच एपीआई) इस्तेमाल करता है। सर्वर पर कुछ नहीं चलता। "
        "ब्राउज़र सत्र में काम करता है; डेस्कटॉप बिल्ड में आवाज़ नहीं आएगी।"),
    "tts_mode_default": ("Mode: default device TTS", "मोड: डिफ़ॉल्ट डिवाइस TTS"),
    "tts_mode_custom": ("Mode: custom AI TTS endpoint set (device TTS as fallback)",
                        "मोड: कस्टम AI TTS एंडपॉइंट सेट है (विफल होने पर डिवाइस TTS)"),
    "js_ok": ("Browser bridge: ready", "ब्राउज़र ब्रिज: तैयार"),
    "js_bad": ("Browser bridge: unavailable on this platform", "ब्राउज़र ब्रिज: इस प्लेटफ़ॉर्म पर उपलब्ध नहीं"),
    "js_unknown": ("Browser bridge: not tested yet", "ब्राउज़र ब्रिज: अभी जाँचा नहीं गया"),
    "language": ("Language", "भाषा"),
    "reset_save": ("Erase saved progress", "सहेली गई प्रगति मिटाएँ"),
    "reset_done": ("Progress erased.", "प्रगति मिटा दी गई।"),
    "saved": ("Progress saved to local JSON.", "प्रगति स्थानीय JSON में सहेजी गई।"),
    "save_fail": ("Could not write the save file.", "सेव फ़ाइल नहीं लिखी जा सकी।"),
    "ready_pack": ("Ready for Grok Mission Pack 1", "ग्रोक मिशन पैक 1 के लिए तैयार"),
    "ready_pack_help": (
        "Mission 3, \"A Jar on the Desk\", arrives in Mission Pack 1. Place grok_pack_1.json beside the "
        "game file and reload. Your progress is stored locally, so you can resume the moment the pack lands.",
        "मिशन 3, \"मेज़ पर एक मर्तबान\", मिशन पैक 1 में आएगा। grok_pack_1.json को गेम फ़ाइल के पास रखें "
        "और रीलोड करें। आपकी प्रगति स्थानीय रूप से सहेजी जाती है, इसलिए पैक आते ही आप आगे बढ़ सकते हैं।"),
    "reload_pack": ("Reload pack", "पैक रीलोड करें"),
    "save_now": ("Save progress", "प्रगति सहेजें"),
    "resume_save": ("Resume from save", "सेव से जारी रखें"),
    "pack_missing": ("Pack file not found.", "पैक फ़ाइल नहीं मिली।"),
    "pack_invalid": ("Pack file is invalid: ", "पैक फ़ाइल अमान्य है: "),
    "pack_loaded": ("Pack loaded.", "पैक लोड हो गया।"),
    "searched": ("Looked in:", "यहाँ खोजा गया:"),
    "no_save": ("No saved progress yet.", "अभी कोई सहेली गई प्रगति नहीं है।"),
    "locked_hint": ("Finish the previous chapter first.", "पहले पिछला अध्याय पूरा करें।"),
    "studio": ("QDot Games", "क्यूडॉट गेम्स"),
    "story_part": ("Part", "भाग"),
}


def tr(key: str, lang: str) -> str:
    pair = STR.get(key)
    if not pair:
        return key
    return pair[1] if lang == "hi" else pair[0]


def pick(d: Any, lang: str) -> str:
    """Pick text from {'en','hi'} dicts, with English fallback."""
    if isinstance(d, dict):
        return str(d.get(lang) or d.get("en") or "")
    return str(d or "")


# ----------------------------------------------------------------------------
# Speakers
# ----------------------------------------------------------------------------
SPEAKERS: dict[str, tuple[dict, str]] = {
    "narr": ({"en": "Narrator", "hi": "कथावाचक"}, MUTED),
    "jord": ({"en": "Jord", "hi": "जॉर्ड"}, AMBER),
    "damon": ({"en": "Damon", "hi": "डेमन"}, RED),
    "silas": ({"en": "Silas", "hi": "साइलस"}, CYAN),
    "clara": ({"en": "Clara", "hi": "क्लारा"}, GREEN),
    "evan": ({"en": "Evan", "hi": "एवन"}, GREEN),
    "note": ({"en": "The note", "hi": "वह नोट"}, RED),
    "thug": ({"en": "Stranger", "hi": "अजनबी"}, MUTED),
}


def speaker_info(who: str, lang: str) -> tuple[str, str]:
    info = SPEAKERS.get(who)
    if info:
        return pick(info[0], lang), info[1]
    return str(who), TEXT


# ----------------------------------------------------------------------------
# Default voice narration (client-side Web Speech API; zero server load)
# ----------------------------------------------------------------------------
LANG_TAGS = {"en": "en-US", "hi": "hi-IN"}


class DefaultVoiceNarration:
    """
    Speaks dialogue on the player's own device through window.speechSynthesis.
    The server only sends a small JS snippet; no model, no audio, no CPU/RAM load.

    custom_ai_tts_endpoint: when set, the browser POSTs {"text","lang"} to that URL and plays the
    returned audio blob. If the request fails it falls back to the device voice. This lets an
    operator plug in an external AI TTS service from the launcher without touching the game.
    """

    JS_BRIDGE_NAMES = ("run_javascript", "eval_js", "run_js", "evaluate_js")

    def __init__(self, page=None, enabled: bool = False, custom_ai_tts_endpoint: Optional[str] = None,
                 rate: float = 0.95, pitch: float = 0.9):
        self.page = page
        self.enabled = enabled
        self.custom_ai_tts_endpoint: Optional[str] = custom_ai_tts_endpoint
        self.rate = rate
        self.pitch = pitch
        self.js_ok: Optional[bool] = None

    def bind(self, page) -> None:
        self.page = page

    def label(self, lang: str) -> str:
        if lang == "hi":
            return "आवाज़ वर्णन (डिफ़ॉल्ट डिवाइस TTS): " + ("चालू" if self.enabled else "बंद")
        return "Voice Narration (Default Device TTS): " + ("ON" if self.enabled else "OFF")

    async def _run_js(self, code: str) -> bool:
        page = self.page
        if page is None:
            return False
        for name in self.JS_BRIDGE_NAMES:
            fn = getattr(page, name, None)
            if not callable(fn):
                continue
            try:
                res = fn(code)
                if inspect.isawaitable(res):
                    await res
                self.js_ok = True
                return True
            except Exception:
                continue
        self.js_ok = False
        return False

    def _build_speak_js(self, text: str, lang: str) -> str:
        t = json.dumps(text)
        lg = json.dumps(LANG_TAGS.get(lang, "en-US"))
        ep = json.dumps(self.custom_ai_tts_endpoint)
        return (
            "(function(){try{"
            "var T=%s,L=%s,EP=%s,R=%s,P=%s;"
            "var S=window.speechSynthesis;"
            "function local(){if(!S||!window.SpeechSynthesisUtterance){return;}"
            "S.cancel();var u=new SpeechSynthesisUtterance(T);u.lang=L;u.rate=R;u.pitch=P;"
            "var vs=S.getVoices()||[];var p=L.slice(0,2).toLowerCase();"
            "var v=null;for(var i=0;i<vs.length;i++){if(vs[i].lang===L){v=vs[i];break;}}"
            "if(!v){for(var j=0;j<vs.length;j++){var g=(vs[j].lang||'').toLowerCase();"
            "if(g.indexOf(p)===0){v=vs[j];break;}}}"
            "if(v){u.voice=v;}S.speak(u);}"
            "if(EP){fetch(EP,{method:'POST',headers:{'Content-Type':'application/json'},"
            "body:JSON.stringify({text:T,lang:L})})"
            ".then(function(r){if(!r.ok){throw new Error('tts');}return r.blob();})"
            ".then(function(b){if(window.__qdotAudio){window.__qdotAudio.pause();}"
            "var a=new Audio(URL.createObjectURL(b));window.__qdotAudio=a;return a.play();})"
            ".catch(local);}else{local();}"
            "}catch(e){}})();"
        ) % (t, lg, ep, json.dumps(self.rate), json.dumps(self.pitch))

    async def speak(self, text: str, lang: str, force: bool = False) -> None:
        if not (self.enabled or force) or not text:
            return
        await self._run_js(self._build_speak_js(text, lang))

    async def stop(self) -> None:
        if self.js_ok is False:
            return
        await self._run_js(
            "(function(){try{if(window.speechSynthesis){window.speechSynthesis.cancel();}"
            "if(window.__qdotAudio){window.__qdotAudio.pause();}}catch(e){}})();")


# ----------------------------------------------------------------------------
# qdot_prob_core style probability security AI (pure Python)
# ----------------------------------------------------------------------------
@dataclass
class AIDecision:
    action: str
    probs: dict
    slipped: bool
    alert_delta: float
    pressure: float
    note_key: str


class ProbSecurityAI:
    """
    Tracks the player's tap pattern (rhythm regularity, error rate, tap noise) and picks guard
    actions through a temperature-scaled Softmax. Cognitive pressure raises the temperature, which
    flattens the distribution so the guard makes human-like slips when overloaded.
    """

    ACTIONS = ("lock_on", "sweep_wrong", "hesitate", "radio_check")
    NOTE_KEYS = {"lock_on": "ai_lock", "sweep_wrong": "ai_wrong",
                 "hesitate": "ai_hesitate", "radio_check": "ai_radio"}

    def __init__(self, seed: Optional[int] = None, base_temperature: float = 0.45):
        self.rng = random.Random(seed)
        self.base_temperature = base_temperature
        self.taps: deque = deque(maxlen=24)
        self.pressure = 0.0
        self.last_probs = {a: 1.0 / len(self.ACTIONS) for a in self.ACTIONS}

    def observe_tap(self, t: float, hit: bool, error: float = 0.0) -> None:
        self.taps.append((float(t), bool(hit), float(error)))

    def rhythm_regularity(self) -> float:
        ts = [x[0] for x in self.taps]
        if len(ts) < 4:
            return 0.0
        iv = [b - a for a, b in zip(ts, ts[1:]) if b - a > 1e-6]
        if len(iv) < 3:
            return 0.0
        mean = sum(iv) / len(iv)
        var = sum((x - mean) ** 2 for x in iv) / len(iv)
        cv = math.sqrt(var) / mean
        return 1.0 / (1.0 + 3.0 * cv)

    def error_rate(self) -> float:
        recent = list(self.taps)[-8:]
        if not recent:
            return 0.0
        return sum(1 for x in recent if not x[1]) / len(recent)

    def tap_noise(self, now: float) -> float:
        n = sum(1 for x in self.taps if now - x[0] <= 3.0)
        return min(1.0, n / 6.0)

    def update_pressure(self, alert: float, time_frac_left: float, now: float) -> float:
        raw = 0.5 * (alert / 100.0) + 0.25 * self.tap_noise(now) + 0.25 * (1.0 - time_frac_left)
        raw = max(0.0, min(1.0, raw))
        self.pressure = 0.6 * self.pressure + 0.4 * raw
        return self.pressure

    @staticmethod
    def softmax(logits: list, temperature: float) -> list:
        t = max(0.05, temperature)
        scaled = [x / t for x in logits]
        m = max(scaled)
        exps = [math.exp(x - m) for x in scaled]
        s = sum(exps)
        return [x / s for x in exps]

    def decide(self, alert: float, time_frac_left: float, now: float, immediate: bool = False) -> AIDecision:
        p = self.update_pressure(alert, time_frac_left, now)
        reg = self.rhythm_regularity()
        err = self.error_rate()
        logits = [
            1.2 * reg + 2.0 * err + 0.015 * alert - 0.2 + (0.6 if immediate else 0.0),  # lock_on
            0.6 + 0.8 * p,                                                              # sweep_wrong
            0.4 + 1.0 * p,                                                              # hesitate
            0.3,                                                                        # radio_check
        ]
        temperature = self.base_temperature + 1.8 * p
        probs = self.softmax(logits, temperature)
        self.last_probs = dict(zip(self.ACTIONS, probs))
        best = self.ACTIONS[max(range(len(probs)), key=lambda i: probs[i])]
        r = self.rng.random()
        acc = 0.0
        action = self.ACTIONS[-1]
        for a, pr in zip(self.ACTIONS, probs):
            acc += pr
            if r <= acc:
                action = a
                break
        slipped = (best == "lock_on" and action != "lock_on")
        if action == "lock_on":
            delta = 5.0 + 10.0 * err + (4.0 if immediate else 0.0)
        elif action == "sweep_wrong":
            delta = -2.5
        elif action == "hesitate":
            delta = -3.5
        else:
            delta = 1.5
        return AIDecision(action, self.last_probs, slipped, delta, p, self.NOTE_KEYS[action])


# ----------------------------------------------------------------------------
# Procedural 2D backdrops (code-generated, no sprites)
# ----------------------------------------------------------------------------
def _box(x, y, w, h, color=None, op=1.0, radius=0, border=None):
    return ft.Container(left=x, top=y, width=w, height=h, bgcolor=color, opacity=op,
                        border_radius=radius, border=border)


def _dot(cx, cy, r, color, op=1.0):
    return ft.Container(left=cx - r, top=cy - r, width=2 * r, height=2 * r, bgcolor=color,
                        opacity=op, border_radius=r)


def _ring(cx, cy, r, color, width=2, op=1.0):
    return ft.Container(left=cx - r, top=cy - r, width=2 * r, height=2 * r, opacity=op,
                        border_radius=r, border=_border_all(width, color))


def build_backdrop(kind: str, w: float, h: float, caption: str = ""):
    rng = random.Random(sum(ord(c) for c in kind) * 7919)
    it: list = []
    cx, cy = w / 2, h / 2
    if kind == "rain":
        it.append(_box(0, h - 18, w, 18, PANEL2))
        for _ in range(26):
            it.append(_box(rng.uniform(0, w), rng.uniform(0, h - 30), 1.5, rng.uniform(10, 28), CYAN,
                           rng.uniform(0.18, 0.5)))
    elif kind in ("vault", "alarm"):
        col = RED if kind == "alarm" else AMBER
        for i, r in enumerate((min(h * 0.46, 58), 44, 30, 16)):
            it.append(_ring(cx, cy, r, col, 2 if i else 3, 0.9 - i * 0.12))
        for k in range(16):
            a = k * math.pi / 8
            it.append(_dot(cx + 66 * math.cos(a), cy + 66 * math.sin(a), 2, col, 0.5))
        it.append(_dot(cx, cy, 4, col))
        if kind == "alarm":
            it.append(_box(0, 0, 8, h, RED, 0.5))
            it.append(_box(w - 8, 0, 8, h, RED, 0.5))
    elif kind == "circuit":
        cols, rows = 9, 4
        for r_ in range(rows):
            for c_ in range(cols):
                x = 20 + c_ * (w - 40) / (cols - 1)
                y = 22 + r_ * (h - 44) / (rows - 1)
                if c_ < cols - 1 and rng.random() < 0.7:
                    it.append(_box(x, y - 0.5, (w - 40) / (cols - 1), 1.5, CYAN, 0.35))
                if r_ < rows - 1 and rng.random() < 0.4:
                    it.append(_box(x - 0.5, y, 1.5, (h - 44) / (rows - 1), CYAN, 0.35))
                lit = rng.random() < 0.25
                it.append(_dot(x, y, 4 if lit else 3, AMBER if lit else CYAN, 0.95 if lit else 0.55))
    elif kind == "wave":
        n = 40
        for i in range(n):
            y = math.sin(i * 0.5) * 0.6 + math.sin(i * 1.3) * 0.3
            bh = 6 + abs(y) * (h * 0.4)
            it.append(_box(10 + i * (w - 20) / n, cy - bh / 2, 4, bh, CYAN, 0.7))
    elif kind == "cards":
        it.append(_dot(cx, 14, 60, AMBER, 0.08))
        it.append(_box(w * 0.12, h * 0.45, w * 0.76, h * 0.4, PANEL2, 1.0, 40, _border_all(2, AMBER_DIM)))
        for k in range(5):
            it.append(_box(w * 0.22 + k * 40, h * 0.5 + (k % 2) * 8, 22, 32, TEXT, 0.75, 3,
                           _border_all(1, LINE)))
        it.append(_dot(w * 0.8, h * 0.3, 7, AMBER, 0.6))
    elif kind == "garage":
        it.append(_box(0, h - 22, w, 22, PANEL2))
        it.append(_box(w * 0.08, h * 0.35, w * 0.4, 12, AMBER_DIM, 0.9))
        for k in range(4):
            it.append(_box(w * 0.6 + k * 18, 10, 3, h * 0.55, LINE, 0.9))
        for r in (22, 14, 6):
            it.append(_ring(w * 0.78, h * 0.62, r, AMBER, 2, 0.8))
    elif kind == "feed":
        it.append(_box(w * 0.1, 10, w * 0.8, h - 20, BG, 1.0, 6, _border_all(2, CYAN)))
        for k in range(14):
            it.append(_box(w * 0.1 + 2, 14 + k * 8, w * 0.8 - 4, 1, CYAN, 0.18))
        it.append(_dot(w * 0.16, 22, 4, RED))
        it.append(_box(cx - 20, cy, 40, 1.5, RED, 0.7))
        it.append(_box(cx, cy - 20, 1.5, 40, RED, 0.7))
    elif kind == "dock":
        it.append(_box(0, h * 0.62, w, h * 0.38, CYAN, 0.12))
        for k in range(3):
            it.append(_box(12 + k * 34, h * 0.5 - (k % 2) * 12, 30, 22 + (k % 2) * 12, AMBER_DIM, 0.9, 2))
        it.append(_box(w * 0.7, 8, 4, h * 0.55, MUTED, 0.8))
        it.append(_box(w * 0.55, 8, w * 0.3, 3, MUTED, 0.8))
        it.append(_dot(w * 0.7 + 2, 8, 5, RED, 0.9))
    elif kind == "prison":
        for k in range(12):
            it.append(_box(14 + k * (w - 28) / 11, 0, 4, h, MUTED, 0.55))
        it.append(_dot(cx, cy, 40, AMBER, 0.06))
    else:
        for _ in range(18):
            it.append(_dot(rng.uniform(0, w), rng.uniform(0, h), rng.uniform(1, 2.5), MUTED, rng.uniform(0.1, 0.4)))
    if caption:
        it.append(ft.Container(left=10, top=h - 30, content=ft.Text(caption, size=12, color=TEXT,
                                                                    weight=ft.FontWeight.BOLD)))
    return ft.Container(content=ft.Stack(it, width=w, height=h), width=w, height=h, bgcolor=BG2,
                        border_radius=12, border=_border_all(1, LINE),
                        clip_behavior=ft.ClipBehavior.HARD_EDGE)


# ----------------------------------------------------------------------------
# Story data (bilingual en / hi)
# ----------------------------------------------------------------------------
@dataclass
class Chapter:
    id: str
    year: str
    title: dict
    nodes: list
    external: bool = False


def L(who: str, en: str, hi: str) -> dict:
    return {"t": "line", "who": who, "en": en, "hi": hi}


def S(visual: str, en: str = "", hi: str = "") -> dict:
    return {"t": "scene", "visual": visual, "en": en, "hi": hi}


def G(kind: str, d: int = 1) -> dict:
    return {"t": "game", "kind": kind, "d": d}


END = {"t": "end"}

PROLOGUE = Chapter("prologue", "2005", {"en": "Thirty Seconds in the Rain", "hi": "बारिश में तीस सेकंड"}, [
    S("rain", "Vespera City - 2005", "वेस्पेरा सिटी - 2005"),
    L("narr", "The rain in Vespera City never cleaned anything. It only made the blood run thinner.",
      "वेस्पेरा सिटी की बारिश ने कभी कुछ साफ़ नहीं किया। उसने बस ख़ून को और पतला कर दिया।"),
    L("narr", "Beneath the old shipping warehouse, Jord Ramond stood in a narrow corridor. The air smelled of rust, oil, and fear.",
      "पुराने शिपिंग गोदाम के नीचे, एक तंग गलियारे में जॉर्ड रेमंड खड़ा था। हवा में ज़ंग, तेल और डर की गंध थी।"),
    L("narr", "Damon Cross checked his watch for the third time. Silas Vance knelt at the vault door, his fingers steady even though his breathing was not.",
      "डेमन क्रॉस ने तीसरी बार घड़ी देखी। साइलस वेंस तिजोरी के दरवाज़े पर घुटनों के बल बैठा था; उसकी उँगलियाँ स्थिर थीं, भले ही साँसें नहीं।"),
    S("vault", "Victor Hale's vault", "विक्टर हेल की तिजोरी"),
    L("silas", "Thirty seconds.", "तीस सेकंड।"),
    L("narr", "Jord didn't answer. He never needed to. His silence was the language the crew understood best.",
      "जॉर्ड ने जवाब नहीं दिया। उसे कभी ज़रूरत ही नहीं पड़ी। उसकी ख़ामोशी वही भाषा थी जिसे टोली सबसे अच्छी तरह समझती थी।"),
    L("narr", "The vault belonged to Victor Hale, a political bagman who moved money for men who never got their hands dirty. Cash and bearer bonds, in and out before the night shift changed.",
      "तिजोरी विक्टर हेल की थी, एक राजनीतिक दलाल जो उन लोगों के लिए पैसा इधर-उधर करता था जो अपने हाथ कभी मैले नहीं करते। नक़दी और बेयरर बॉन्ड, रात की पाली बदलने से पहले अंदर-बाहर।"),
    G("tumbler", 1),
    L("narr", "The door clicked open. What they found inside was not just money.",
      "दरवाज़ा खटके से खुल गया। अंदर जो मिला वह सिर्फ़ पैसा नहीं था।"),
    L("narr", "Locked metal boxes stood stacked against the back wall. Damon pried one open with a crowbar. Photographs spilled out first, then ledgers, recordings, names, dates, amounts.",
      "पिछली दीवार से सटे ताला लगे धातु के बक्से रखे थे। डेमन ने सरिये से एक बक्सा खोला। पहले तस्वीरें गिरीं, फिर बही-खाते, रिकॉर्डिंग, नाम, तारीख़ें, रकमें।"),
    L("narr", "Enough dirt to bury half the city's power structure. Damon's eyes changed in that moment. Jord saw it happen.",
      "इतना मसाला कि शहर की आधी सत्ता को दफ़ना दे। उसी पल डेमन की आँखें बदल गईं। जॉर्ड ने यह होते देखा।"),
    S("alarm", "Alarms", "अलार्म"),
    L("narr", "Red lights. Boots on concrete. Too many of them. The alarms went from silent to loud.",
      "लाल बत्तियाँ। कंक्रीट पर बूटों की धमक। बहुत सारे लोग। अलार्म ख़ामोशी से चीख़ में बदल गए।"),
    L("narr", "One of Hale's men came around the corner already shooting. Jord answered with two rounds and the man dropped.",
      "हेल का एक आदमी गोली चलाता हुआ मोड़ से आया। जॉर्ड ने दो गोलियों से जवाब दिया और वह गिर पड़ा।"),
    L("narr", "Jord covered them in controlled pairs, buying time. He still thought they were a crew.",
      "जॉर्ड नपी-तुली जोड़ियों में गोलियाँ चलाकर उन्हें ओट देता रहा, वक़्त ख़रीदता रहा। उसे अब भी लगता था कि वे एक टोली हैं।"),
    L("damon", "Someone has to take the fall.", "किसी को तो इल्ज़ाम अपने सिर लेना ही होगा।"),
    L("narr", "Then he and Silas were gone, cases in hand, into the rain and the dark.",
      "फिर वह और साइलस हाथों में बक्से लिए बारिश और अँधेरे में ग़ायब हो गए।"),
    L("narr", "Jord stayed. The alternative was letting the whole thing collapse on all of them.",
      "जॉर्ड रुका रहा। विकल्प यह था कि सब कुछ उन सब पर ढह जाए।"),
    L("narr", "The police found him alone with an empty room, a dead body, and gunpowder in the air. Damon had already made a call. A dirty detective named Rourke kept the story simple: Jord Ramond, mastermind, sole survivor.",
      "पुलिस ने उसे अकेला पाया: ख़ाली कमरा, एक लाश और हवा में बारूद। डेमन पहले ही फ़ोन कर चुका था। रौर्क नाम के एक भ्रष्ट जासूस ने कहानी सीधी रखी: जॉर्ड रेमंड, सरग़ना, इकलौता बचा हुआ।"),
    S("prison", "Seven years of silence", "सात साल की ख़ामोशी"),
    L("narr", "They gave him twelve years. He served seven.", "उन्होंने उसे बारह साल की सज़ा दी। उसने सात साल काटे।"),
    L("narr", "He never spoke a word about the others.", "उसने दूसरों के बारे में कभी एक शब्द नहीं कहा।"),
    END,
])

MISSION1 = Chapter("m1", "2012", {"en": "Grease Under the Nails", "hi": "नाख़ूनों में ग्रीस"}, [
    S("garage", "Edge of the industrial district - 2012", "औद्योगिक इलाक़े का किनारा - 2012"),
    L("narr", "Jord Ramond fixed cars now. Oil under his nails. The honest weight of a wrench. The sound of an engine turning over clean.",
      "जॉर्ड रेमंड अब गाड़ियाँ ठीक करता था। नाख़ूनों में तेल। रिंच का ईमानदार वज़न। इंजन के साफ़ चल पड़ने की आवाज़।"),
    L("narr", "Clara had made the place feel like a life instead of a hiding spot. She was strong in the quiet way, and she knew enough of his past never to push.",
      "क्लारा ने इस जगह को छुपने का ठिकाना नहीं, एक ज़िंदगी जैसा बना दिया था। वह ख़ामोश तरह से मज़बूत थी, और उसका अतीत इतना जानती थी कि कभी कुरेदती नहीं थी।"),
    L("evan", "Dad, how did you get the scars on your hands?", "पापा, आपके हाथों पर ये निशान कैसे पड़े?"),
    L("jord", "Old work, kid. Wrenches bite.", "पुराना काम, बेटा। रिंच भी काटते हैं।"),
    L("narr", "Evan was twelve, sharp-eyed, already too observant for his own good. Jord always answered with something small and true enough to satisfy him.",
      "एवन बारह साल का था, तेज़ नज़र वाला, अपने भले से ज़्यादा चौकन्ना। जॉर्ड हमेशा कोई छोटा-सा सच्चा जवाब दे देता जो उसे संतुष्ट कर दे।"),
    L("narr", "For a while, it almost worked. Then the rain came back.",
      "कुछ समय तक यह लगभग चल गया। फिर बारिश लौट आई।"),
    S("rain", "A Tuesday in late November", "नवंबर के आख़िर का एक मंगलवार"),
    L("narr", "Jord was under a sedan when two men walked in. They didn't speak.",
      "जॉर्ड एक सेडान के नीचे था जब दो आदमी अंदर आए। उन्होंने कुछ नहीं कहा।"),
    S("feed", "Live feed", "सीधा प्रसारण"),
    L("narr", "One of them held up a phone. A live feed: Clara and Evan in the back of a van.",
      "उनमें से एक ने फ़ोन ऊपर उठाया। सीधा प्रसारण: क्लारा और एवन एक वैन के पिछले हिस्से में।"),
    S("garage", "The workbench", "कार्यबेंच"),
    L("narr", "The other left a folded note on the workbench. Then they walked out.",
      "दूसरे ने कार्यबेंच पर तह किया हुआ एक नोट छोड़ा। फिर दोनों चले गए।"),
    L("note", "Pier Nine, South Docks. Come as the man you used to be.",
      "पियर नाइन, साउथ डॉक्स। वैसे आना जैसा तुम कभी हुआ करते थे।"),
    L("narr", "Jord stood in the empty garage for a long time. The rain hammered the metal roof.",
      "जॉर्ड ख़ाली गैराज में बहुत देर तक खड़ा रहा। बारिश टिन की छत पर हथौड़े-सी बरस रही थी।"),
    S("dark", "That night", "उसी रात"),
    L("narr", "He burned the last of his clean papers. The quiet life ended the way it had begun: in silence.",
      "उसने अपने आख़िरी साफ़-सुथरे काग़ज़ जला दिए। शांत ज़िंदगी उसी तरह ख़त्म हुई जैसे शुरू हुई थी: ख़ामोशी में।"),
    L("narr", "Beneath a loose floor plate he found the old thief's roll: picks, tension wrenches, a pocket radio scanner. He had sworn never to open it again.",
      "ढीली फ़र्श-पट्टी के नीचे उसे चोर की पुरानी पोटली मिली: पिक, टेंशन रिंच, एक जेबी रेडियो स्कैनर। उसने क़सम खाई थी कि इसे दोबारा नहीं खोलेगा।"),
    S("dock", "South Docks - Relay Station", "साउथ डॉक्स - रिले स्टेशन"),
    L("narr", "The relay shed above Pier Nine fed Damon's cameras and radios. Break into it and Jord would see the docks the way Damon did.",
      "पियर नाइन के ऊपर बना रिले शेड डेमन के कैमरों और रेडियो को सिग्नल देता था। उसमें सेंध लगा दी तो जॉर्ड डॉक्स को वैसे ही देख पाएगा जैसे डेमन देखता है।"),
    G("decoder", 1),
    S("circuit", "Relay open", "रिले खुला"),
    L("narr", "The relay opened its channels. Pier Nine lit up like a map.",
      "रिले ने अपने चैनल खोल दिए। पियर नाइन किसी नक़्शे की तरह जगमगा उठा।"),
    L("narr", "Damon's machine knew he was coming. But a machine this large had to be built by someone, and Jord knew one man who had watched it being built.",
      "डेमन की मशीन जानती थी कि वह आ रहा है। पर इतनी बड़ी मशीन किसी ने तो बनाई होगी, और जॉर्ड एक ऐसे आदमी को जानता था जिसने उसे बनते देखा था।"),
    END,
])

MISSION2 = Chapter("m2", "2012", {"en": "Whiskey and Trembling Hands", "hi": "व्हिस्की और काँपते हाथ"}, [
    S("cards", "Basement card room", "तहख़ाने का ताश-घर"),
    L("narr", "The underworld had not forgotten the name Jord Ramond. It had only grown careful around it.",
      "अपराध-जगत जॉर्ड रेमंड का नाम भूला नहीं था। बस उसके आसपास सतर्क हो गया था।"),
    L("narr", "He collected small debts first: favors, information, leverage that didn't need blood yet. Word traveled fast. The mechanic was back, and he was looking for Damon Cross.",
      "उसने पहले छोटे कर्ज़ वसूले: एहसान, ख़बरें, ऐसा दबाव जिसमें अभी ख़ून की ज़रूरत नहीं थी। बात तेज़ी से फैली। मिस्त्री लौट आया था, और वह डेमन क्रॉस को ढूँढ रहा था।"),
    L("narr", "Silas Vance was the first real contact. Jord found him in a basement card room that smelled of sweat and cheap whiskey.",
      "साइलस वेंस पहला असली सुराग़ था। जॉर्ड ने उसे पसीने और सस्ती व्हिस्की से महकते एक तहख़ाने के ताश-घर में पाया।"),
    L("narr", "Silas had aged badly. The years had carved him down to nerves and debt. His hands shook as he lit a cigarette.",
      "साइलस बुरी तरह बूढ़ा हो चुका था। सालों ने उसे घिसकर नसों और क़र्ज़ में बदल दिया था। सिगरेट जलाते समय उसके हाथ काँप रहे थे।"),
    L("silas", "I knew you'd come. I told myself if you ever walked out of that prison, I'd put a bullet in my own head before I had to look you in the eye.",
      "मुझे पता था तुम आओगे। मैंने ख़ुद से कहा था कि अगर तुम कभी उस जेल से बाहर निकले तो तुम्हारी आँखों में देखने से पहले मैं अपने सिर में गोली मार लूँगा।"),
    L("jord", "You didn't.", "तुमने नहीं मारी।"),
    L("silas", "No. I didn't.", "नहीं। नहीं मारी।"),
    L("narr", "They talked through the night. Damon hadn't just taken the money. He had taken the files and turned them into a machine.",
      "वे रात भर बात करते रहे। डेमन ने सिर्फ़ पैसा नहीं लिया था। उसने फ़ाइलें लीं और उन्हें एक मशीन में बदल दिया।"),
    L("silas", "Judges. Captains. A state senator. Half the docks, and the other half lives in fear of the first half.",
      "जज। कप्तान। एक राज्य सीनेटर। आधे डॉक्स उसके हैं, और बाक़ी आधे पहले आधे से डरते हैं।"),
    L("narr", "Clara and Evan were leverage, pure and simple. Damon wanted one last job from Jord, something big and dirty enough to either bury him forever or chain him to the machine.",
      "क्लारा और एवन महज़ दबाव का हथियार थे। डेमन जॉर्ड से एक आख़िरी काम चाहता था, इतना बड़ा और गंदा कि या तो उसे हमेशा के लिए दफ़ना दे या मशीन से जकड़ दे।"),
    L("silas", "The full map is in the strongbox under the table. I can't open it, Jord. Not with these hands.",
      "पूरा नक़्शा मेज़ के नीचे वाली तिजोरी में है। मैं उसे नहीं खोल सकता, जॉर्ड। इन हाथों से तो नहीं।"),
    L("narr", "Fear lived louder than guilt in Silas now. Jord took the strongbox himself.",
      "साइलस के भीतर अब अपराध-बोध से ज़्यादा ऊँची आवाज़ में डर रहता था। जॉर्ड ने तिजोरी ख़ुद खोलने का फ़ैसला किया।"),
    G("tumbler", 2),
    S("circuit", "The map", "नक़्शा"),
    L("narr", "Inside, a hand-drawn map: names, locations, the shape of Damon's operation. Judges, captains, a state senator, and the docks tying them together.",
      "अंदर हाथ से बना एक नक़्शा: नाम, ठिकाने, डेमन के धंधे की बनावट। जज, कप्तान, एक राज्य सीनेटर, और उन्हें जोड़ने वाले डॉक्स।"),
    L("silas", "You going to kill him?", "क्या तुम उसे मार डालोगे?"),
    {"t": "choice", "id": "m2_answer", "options": [
        {"en": "Hold his gaze in silence.", "hi": "ख़ामोशी से उसकी आँखों में देखता रहे।",
         "set": {"silas_bond": "silent"},
         "reply": [L("narr", "Jord looked at him for a long time.", "जॉर्ड बहुत देर तक उसे देखता रहा।"),
                   L("jord", "I'm going to get my family back. Everything else is secondary.",
                     "मैं अपने परिवार को वापस लाऊँगा। बाक़ी सब गौण है।")]},
        {"en": "Answer him at once.", "hi": "तुरंत जवाब दे।",
         "set": {"silas_bond": "direct"},
         "reply": [L("jord", "I'm going to get my family back. Everything else is secondary.",
                     "मैं अपने परिवार को वापस लाऊँगा। बाक़ी सब गौण है।")]},
    ]},
    L("narr", "It was the closest thing to a promise Silas would get.",
      "साइलस को इससे बढ़कर वादे जैसा कुछ नहीं मिलने वाला था।"),
    END,
])

MISSION3_SLOT = Chapter("m3", "2012", {"en": "A Jar on the Desk", "hi": "मेज़ पर एक मर्तबान"}, [], external=True)
BUILTIN_CHAPTERS = [PROLOGUE, MISSION1, MISSION2]
VALID_VISUALS = {"rain", "vault", "alarm", "circuit", "wave", "cards", "garage", "feed", "dock", "prison", "dark"}

# ----------------------------------------------------------------------------
# External Mission Pack loader
# ----------------------------------------------------------------------------


def _bi(obj: Any, key: str = "text") -> dict:
    if not isinstance(obj, dict):
        return {"en": str(obj or ""), "hi": str(obj or "")}
    val = obj.get(key)
    if isinstance(val, dict):
        en = str(val.get("en", ""))[:1200]
        hi = str(val.get("hi", "") or en)[:1200]
    else:
        en = str(obj.get("en", val or ""))[:1200]
        hi = str(obj.get("hi", "") or en)[:1200]
    return {"en": en, "hi": hi}


def _norm_line(n: dict) -> dict:
    b = _bi(n, "text")
    return {"t": "line", "who": str(n.get("who", "narr"))[:40], "en": b["en"], "hi": b["hi"]}


def _norm_node(n: Any) -> Optional[dict]:
    if not isinstance(n, dict):
        return None
    t = n.get("t") or n.get("type")
    if t == "scene":
        b = _bi(n, "title")
        v = str(n.get("visual", "dark"))
        return {"t": "scene", "visual": v if v in VALID_VISUALS else "dark", "en": b["en"], "hi": b["hi"]}
    if t == "line":
        return _norm_line(n)
    if t == "game":
        kind = n.get("kind", "tumbler")
        try:
            d = int(n.get("d", 1))
        except (TypeError, ValueError):
            d = 1
        return {"t": "game", "kind": kind if kind in ("tumbler", "decoder") else "tumbler",
                "d": max(1, min(3, d))}
    if t == "choice":
        opts = []
        for o in (n.get("options") or [])[:4]:
            if not isinstance(o, dict):
                continue
            b = _bi(o, "text")
            sets = o.get("set") if isinstance(o.get("set"), dict) else {}
            replies = [_norm_line(r) for r in (o.get("reply") or []) if isinstance(r, dict)]
            opts.append({"en": b["en"], "hi": b["hi"],
                         "set": {str(k)[:40]: str(v)[:80] for k, v in sets.items()}, "reply": replies})
        if len(opts) >= 2:
            return {"t": "choice", "id": str(n.get("id", "choice"))[:40], "options": opts}
        return None
    if t == "end":
        return dict(END)
    return None


def parse_pack_chapter(data: Any) -> Chapter:
    if not isinstance(data, dict):
        raise ValueError("root must be an object")
    missions = data.get("missions")
    if not isinstance(missions, list) or not missions:
        raise ValueError("missions list missing")
    m = next((x for x in missions if isinstance(x, dict) and x.get("id") == "m3"), None)
    if m is None:
        m = next((x for x in missions if isinstance(x, dict)), None)
    if m is None:
        raise ValueError("no mission object")
    nodes = [x for x in (_norm_node(n) for n in (m.get("nodes") or [])[:400]) if x]
    if not nodes:
        raise ValueError("mission has no playable nodes")
    if nodes[-1]["t"] != "end":
        nodes.append(dict(END))
    return Chapter("m3", str(m.get("year", "2012")), _bi(m, "title") if m.get("title") else MISSION3_SLOT.title,
                   nodes, external=True)


def pack_search_paths() -> list[str]:
    paths = []
    if RUNTIME.pack_path:
        paths.append(RUNTIME.pack_path)
    paths.append(os.path.join(BASE_DIR, GROK_PACK_FILE))
    cwd = os.path.join(os.getcwd(), GROK_PACK_FILE)
    if cwd not in paths:
        paths.append(cwd)
    return paths


def load_pack_chapter() -> tuple[Optional[Chapter], str, str]:
    """Returns (chapter, status_key, detail). status_key: pack_loaded / pack_missing / pack_invalid."""
    for p in pack_search_paths():
        if os.path.isfile(p):
            try:
                with open(p, "r", encoding="utf-8") as fh:
                    return parse_pack_chapter(json.load(fh)), "pack_loaded", p
            except Exception as exc:
                return None, "pack_invalid", "%s (%s)" % (p, exc)
    return None, "pack_missing", ""


# ----------------------------------------------------------------------------
# Game state and local JSON save
# ----------------------------------------------------------------------------
@dataclass
class GameState:
    lang: str = "en"
    voice_on: bool = False
    completed: list = field(default_factory=list)
    chapter_id: Optional[str] = None
    node_idx: int = 0
    flags: dict = field(default_factory=dict)
    stats: dict = field(default_factory=lambda: {"taps": 0, "misses": 0, "wins": 0, "fails": 0})

    def to_dict(self) -> dict:
        return {"version": SAVE_VERSION, "lang": self.lang, "voice_on": self.voice_on,
                "completed": list(self.completed), "chapter_id": self.chapter_id,
                "node_idx": self.node_idx, "flags": dict(self.flags), "stats": dict(self.stats)}

    def apply(self, d: dict) -> None:
        if not isinstance(d, dict):
            return
        if d.get("lang") in ("en", "hi"):
            self.lang = d["lang"]
        self.voice_on = bool(d.get("voice_on", False))
        self.completed = [str(x) for x in d.get("completed", []) if isinstance(x, str)]
        cid = d.get("chapter_id")
        self.chapter_id = cid if isinstance(cid, str) else None
        try:
            self.node_idx = max(0, int(d.get("node_idx", 0)))
        except (TypeError, ValueError):
            self.node_idx = 0
        if isinstance(d.get("flags"), dict):
            self.flags = {str(k): v for k, v in d["flags"].items()}
        if isinstance(d.get("stats"), dict):
            for k in self.stats:
                try:
                    self.stats[k] = int(d["stats"].get(k, 0))
                except (TypeError, ValueError):
                    pass

    def has_progress(self) -> bool:
        return bool(self.completed) or self.chapter_id is not None


class SaveStore:
    def __init__(self, path: str):
        self.path = path

    def load(self) -> Optional[dict]:
        try:
            with open(self.path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            return data if isinstance(data, dict) else None
        except Exception:
            return None

    def save(self, state: GameState) -> bool:
        tmp = self.path + ".tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump(state.to_dict(), fh, ensure_ascii=False, indent=2)
            os.replace(tmp, self.path)
            return True
        except Exception:
            return False

    def erase(self) -> None:
        try:
            os.remove(self.path)
        except Exception:
            pass


# ----------------------------------------------------------------------------
# Mini-game base
# ----------------------------------------------------------------------------
class TapGame:
    kind = "base"
    TITLE_KEY = ""
    HELP_KEY = ""
    AI_TICK = 1.8

    def __init__(self, shell: "GameShell", difficulty: int, on_win: Callable):
        self.shell = shell
        self.d = max(1, min(3, int(difficulty or 1)))
        self.on_win = on_win
        self.ai = ProbSecurityAI()
        self.rng = random.Random()
        self.running = False
        self.task: Optional[asyncio.Task] = None
        self.alert = 0.0
        self.fails = 0
        self.time_limit = 60.0
        self.t_start = 0.0
        self.status_key: Optional[str] = None
        self.status_args: tuple = ()
        self.status_color = MUTED
        cw = shell.content_w()
        self.cw = cw
        self.title = ft.Text("", size=20, weight=ft.FontWeight.BOLD, color=AMBER)
        self.help = ft.Text("", size=13, color=MUTED)
        self.status = ft.Text("", size=13, color=MUTED, text_align=ft.TextAlign.CENTER)
        self.alert_meter = Meter(cw * 0.5, RED)
        self.press_meter = Meter(cw * 0.5, CYAN)
        self.time_txt = ft.Text("", size=12, color=MUTED)
        self.alert_lbl = ft.Text("", size=12, color=MUTED)
        self.press_lbl = ft.Text("", size=12, color=MUTED)
        self.hud = ft.Column([
            ft.Row([self.alert_lbl, self.alert_meter.box], alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
            ft.Row([self.press_lbl, self.press_meter.box], alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
            ft.Row([self.time_txt], alignment=ft.MainAxisAlignment.CENTER),
        ], spacing=6)
        self.start_btn = make_button("", self._begin, "PLAY_ARROW")
        self.result_title = ft.Text("", size=16, weight=ft.FontWeight.BOLD, color=TEXT,
                                    text_align=ft.TextAlign.CENTER)
        self.result_btn = make_button("", self._result_action, "REFRESH")
        self.assist_btn = make_button("", self._assist, "ARROW_FORWARD", MUTED, False)
        self.assist_btn.visible = False
        self.result_box = ft.Container(
            content=ft.Column([self.result_title, self.result_btn, self.assist_btn], spacing=10,
                              horizontal_alignment=ft.CrossAxisAlignment.CENTER),
            padding=_pad_all(14), bgcolor=PANEL, border_radius=12, border=_border_all(1, LINE),
            visible=False, width=cw)
        self._result_kind = "fail"

    # -- subclass hooks -----------------------------------------------------
    def build_stage(self) -> ft.Control:
        raise NotImplementedError

    def build_controls(self) -> ft.Control:
        raise NotImplementedError

    def reset_round(self) -> None:
        pass

    def frame(self, now: float, dt: float) -> None:
        pass

    def paint(self) -> None:
        pass

    def progress(self) -> float:
        return 0.0

    def on_decision(self, dec: AIDecision) -> None:
        pass

    def extra_refresh_texts(self) -> None:
        pass

    # -- common --------------------------------------------------------------
    @property
    def lang(self) -> str:
        return self.shell.state.lang

    def build(self) -> list:
        self.controls_block = ft.Container(content=self.build_controls(), visible=False)
        self.stage_holder = ft.Container(content=self.build_stage(), alignment=_center(), width=self.cw)
        self.refresh_texts()
        return [self.title, self.help, self.stage_holder, self.status, self.hud, self.controls_block,
                self.start_btn, self.result_box]

    def refresh_texts(self) -> None:
        lg = self.lang
        self.title.value = tr(self.TITLE_KEY, lg)
        self.help.value = tr(self.HELP_KEY, lg)
        self.alert_lbl.value = tr("alert", lg)
        self.press_lbl.value = tr("pressure", lg)
        self.start_btn.data.value = tr("start", lg)
        self.assist_btn.data.value = tr("skip_assist", lg)
        if self._result_kind == "win":
            self.result_btn.data.value = tr("next_mission", lg)
        else:
            self.result_btn.data.value = tr("retry", lg)
        if self.status_key:
            txt = tr(self.status_key, lg)
            self.status.value = (txt % self.status_args) if self.status_args else txt
        self.status.color = self.status_color
        self.extra_refresh_texts()
        _upd(self.title)
        _upd(self.help)
        _upd(self.status)
        _upd(self.hud)
        _upd(self.start_btn)
        _upd(self.result_box)

    def set_status(self, key: str, color: str = MUTED, *args) -> None:
        self.status_key = key
        self.status_args = args
        self.status_color = color
        txt = tr(key, self.lang)
        self.status.value = (txt % args) if args else txt
        self.status.color = color
        _upd(self.status)

    async def _begin(self) -> None:
        self.start_btn.visible = False
        self.controls_block.visible = True
        self.result_box.visible = False
        _upd(self.start_btn)
        _upd(self.controls_block)
        _upd(self.result_box)
        self.start()

    def start(self) -> None:
        self.alert = 0.0
        self.ai = ProbSecurityAI()
        self.reset_round()
        self.t_start = time.monotonic()
        self.running = True
        self.task = asyncio.ensure_future(self._loop())

    def stop(self) -> None:
        self.running = False
        if self.task and not self.task.done():
            self.task.cancel()
        self.task = None

    async def _loop(self) -> None:
        last_ai = last_ui = last = time.monotonic()
        try:
            while self.running:
                now = time.monotonic()
                dt = now - last
                last = now
                self.frame(now, dt)
                left = self.time_limit - (now - self.t_start)
                if now - last_ai >= self.AI_TICK:
                    last_ai = now
                    self._ai_step(now, max(0.0, left) / self.time_limit, False)
                if left <= 0:
                    self.fail("timeout")
                    break
                if now - last_ui >= 0.2:
                    last_ui = now
                    self.refresh_hud(left)
                self.paint()
                await asyncio.sleep(0.05)
        except asyncio.CancelledError:
            pass

    def _ai_step(self, now: float, frac_left: float, immediate: bool) -> None:
        dec = self.ai.decide(self.alert, frac_left, now, immediate)
        self.add_alert(dec.alert_delta)
        color = RED if dec.action == "lock_on" else (CYAN if dec.slipped else MUTED)
        if dec.action != "lock_on" or not self.status_key or self.status_key not in ("pin_miss", "sig_miss"):
            self.set_status(dec.note_key, color)
        self.on_decision(dec)

    def add_alert(self, delta: float) -> None:
        self.alert = max(0.0, min(100.0, self.alert + delta))
        if self.alert >= 100.0 and self.running:
            self.fail("detected")

    def refresh_hud(self, left: float) -> None:
        self.alert_meter.set(self.alert / 100.0, RED if self.alert > 60 else AMBER)
        self.press_meter.set(self.ai.pressure)
        self.time_txt.value = "%s: %ds" % (tr("time", self.lang), max(0, int(left)))
        _upd(self.hud)

    def register_tap(self, hit: bool, err: float, immediate_ai: bool = True) -> None:
        now = time.monotonic()
        st = self.shell.state.stats
        st["taps"] = st.get("taps", 0) + 1
        self.ai.observe_tap(now, hit, err)
        if not hit:
            st["misses"] = st.get("misses", 0) + 1
            self.add_alert(3.0)
            if immediate_ai and self.running:
                left = max(0.0, self.time_limit - (now - self.t_start)) / self.time_limit
                self._ai_step(now, left, True)

    def win(self) -> None:
        self.running = False
        self.shell.state.stats["wins"] = self.shell.state.stats.get("wins", 0) + 1
        self._result_kind = "win"
        self.result_title.value = tr(self.WIN_KEY, self.lang)
        self.result_title.color = GREEN
        self.result_btn.data.value = tr("next_mission", self.lang)
        self.assist_btn.visible = False
        self.controls_block.visible = False
        self.result_box.visible = True
        self.refresh_hud(max(0.0, self.time_limit - (time.monotonic() - self.t_start)))
        self.paint()
        _upd(self.controls_block)
        _upd(self.result_box)

    def fail(self, why: str) -> None:
        if not self.running:
            return
        self.running = False
        self.fails += 1
        self.shell.state.stats["fails"] = self.shell.state.stats.get("fails", 0) + 1
        self._result_kind = "fail"
        self.result_title.value = tr(why, self.lang)
        self.result_title.color = RED
        self.result_btn.data.value = tr("retry", self.lang)
        self.assist_btn.visible = self.fails >= 3
        self.controls_block.visible = False
        self.result_box.visible = True
        _upd(self.controls_block)
        _upd(self.result_box)

    async def _result_action(self) -> None:
        if self._result_kind == "win":
            self.stop()
            await self.on_win()
        else:
            self.result_box.visible = False
            self.controls_block.visible = True
            _upd(self.result_box)
            _upd(self.controls_block)
            self.start()

    async def _assist(self) -> None:
        self.stop()
        await self.on_win()

    WIN_KEY = "game_won"


def _wrap_pi(a: float) -> float:
    return (a + math.pi) % (2 * math.pi) - math.pi


# ----------------------------------------------------------------------------
# Mini-game (a): SafeTumblerMiniGame
# ----------------------------------------------------------------------------
class SafeTumblerMiniGame(TapGame):
    kind = "tumbler"
    TITLE_KEY = "tumbler_title"
    HELP_KEY = "tumbler_help"
    WIN_KEY = "game_won"
    SIZE = 300
    RADII = (130, 94, 58)

    def __init__(self, shell, difficulty, on_win):
        super().__init__(shell, difficulty, on_win)
        self.time_limit = 55.0
        self.angles = [0.0, 0.0, 0.0]
        self.targets = [0.0, 0.0, 0.0]
        self.speeds = [1.5, -2.0, 2.6]
        self.locked = [False, False, False]
        self.tol = 0.36
        self.t_frame = time.monotonic()

    def _xy(self, r: float, a: float, size: float) -> tuple:
        c = self.SIZE / 2
        return c + r * math.cos(a) - size / 2, c + r * math.sin(a) - size / 2

    def build_stage(self) -> ft.Control:
        c = self.SIZE / 2
        items: list = []
        self.rings, self.target_dots, self.markers = [], [], []
        for k in range(24):
            x, y = self._xy(143, k * math.pi / 12, 4)
            items.append(_box(x, y, 4, 4, MUTED, 0.45, 2))
        for r in self.RADII:
            ring = ft.Container(left=c - r, top=c - r, width=2 * r, height=2 * r, border_radius=r,
                                border=_border_all(5, AMBER_DIM))
            self.rings.append(ring)
            items.append(ring)
        for i in range(3):
            td = ft.Container(width=18, height=18, border_radius=9, bgcolor=GREEN, opacity=0.9,
                              left=0, top=0)
            mk = ft.Container(width=14, height=14, border_radius=7, bgcolor=AMBER, left=0, top=0,
                              border=_border_all(2, BG))
            self.target_dots.append(td)
            self.markers.append(mk)
            items.append(td)
            items.append(mk)
        self.center_txt = ft.Text("0/3", size=20, weight=ft.FontWeight.BOLD, color=AMBER)
        items.append(ft.Container(left=c - 30, top=c - 14, width=60, content=self.center_txt,
                                  alignment=_center()))
        self.stack = ft.Stack(items, width=self.SIZE, height=self.SIZE)

        async def tap(e=None):
            await self._lock_pin()

        return ft.Container(content=self.stack, width=self.SIZE, height=self.SIZE, on_click=tap)

    def build_controls(self) -> ft.Control:
        self.lock_btn = make_button("", self._lock_pin, "LOCK", AMBER, True, width=self.cw)
        return self.lock_btn

    def extra_refresh_texts(self) -> None:
        if hasattr(self, "lock_btn"):
            self.lock_btn.data.value = tr("lock_pin", self.lang)
            _upd(self.lock_btn)

    def reset_round(self) -> None:
        d = self.d
        base = [1.5 + 0.25 * (d - 1), -(2.0 + 0.3 * (d - 1)), 2.6 + 0.35 * (d - 1)]
        self.speeds = base
        self.tol = 0.36 - 0.045 * (d - 1)
        self.targets = [self.rng.uniform(0, 2 * math.pi) for _ in range(3)]
        self.angles = [self.rng.uniform(0, 2 * math.pi) for _ in range(3)]
        self.locked = [False, False, False]
        self.t_frame = time.monotonic()
        for i, ring in enumerate(self.rings):
            ring.border = _border_all(5, AMBER_DIM)
        self.center_txt.value = "0/3"
        self.set_status("pin_miss" if False else "ai_hesitate", MUTED)
        self.status.value = ""
        self.status_key = None

    def progress(self) -> float:
        return sum(self.locked) / 3.0

    def _active(self) -> int:
        for i, v in enumerate(self.locked):
            if not v:
                return i
        return 3

    def frame(self, now: float, dt: float) -> None:
        for i in range(3):
            if not self.locked[i]:
                self.angles[i] = (self.angles[i] + self.speeds[i] * dt) % (2 * math.pi)
        self.t_frame = now

    def paint(self) -> None:
        act = self._active()
        for i in range(3):
            r = self.RADII[i]
            tx, ty = self._xy(r, self.targets[i], 18)
            self.target_dots[i].left, self.target_dots[i].top = tx, ty
            self.target_dots[i].visible = (i == act) or self.locked[i]
            mx, my = self._xy(r, self.angles[i], 14)
            self.markers[i].left, self.markers[i].top = mx, my
            self.markers[i].bgcolor = GREEN if self.locked[i] else (AMBER if i == act else AMBER_DIM)
            self.markers[i].opacity = 1.0 if i == act or self.locked[i] else 0.45
            if self.locked[i]:
                self.rings[i].border = _border_all(5, GREEN)
            elif i == act:
                self.rings[i].border = _border_all(5, CYAN)
            else:
                self.rings[i].border = _border_all(5, AMBER_DIM)
        self.center_txt.value = "%d/3" % sum(self.locked)
        _upd(self.stack)

    async def _lock_pin(self) -> None:
        if not self.running:
            return
        i = self._active()
        if i >= 3:
            return
        now = time.monotonic()
        ang = (self.angles[i] + self.speeds[i] * (now - self.t_frame)) % (2 * math.pi)
        err = abs(_wrap_pi(ang - self.targets[i]))
        hit = err <= self.tol
        self.register_tap(hit, err / math.pi)
        if not self.running:
            return
        if hit:
            self.locked[i] = True
            self.angles[i] = self.targets[i]
            self.set_status("pin_set", GREEN, i + 1)
            if all(self.locked):
                self.paint()
                self.win()
                return
        else:
            self.set_status("pin_miss", RED)
        self.paint()


# ----------------------------------------------------------------------------
# Mini-game (b): SignalDecoderMiniGame
# ----------------------------------------------------------------------------
class SignalDecoderMiniGame(TapGame):
    kind = "decoder"
    TITLE_KEY = "decoder_title"
    HELP_KEY = "decoder_help"
    WIN_KEY = "game_won_sig"
    N = 40
    THRESH = (0.90, 0.92, 0.94)

    def __init__(self, shell, difficulty, on_win):
        super().__init__(shell, difficulty, on_win)
        self.time_limit = 70.0
        self.tf, self.tp, self.pf, self.pp = 2, 0.0, 3, 0.0
        self.sync = 0.0
        self.t_now = time.monotonic()

    @staticmethod
    def wave(x: float, f: float, ph: float) -> float:
        return math.sin(2 * math.pi * (f * x + ph))

    def _strip(self, color: str):
        sw = self.cw
        bw = max(3.0, (sw / self.N) * 0.62)
        step = sw / self.N
        bars = [ft.Container(left=i * step, top=40, width=bw, height=2, bgcolor=color, border_radius=1)
                for i in range(self.N)]
        return bars, ft.Container(content=ft.Stack(bars, width=sw, height=80), width=sw, height=80,
                                  bgcolor=BG2, border_radius=10, border=_border_all(1, LINE),
                                  clip_behavior=ft.ClipBehavior.HARD_EDGE)

    def build_stage(self) -> ft.Control:
        self.t_bars, t_box = self._strip(CYAN)
        self.p_bars, p_box = self._strip(AMBER)
        self.t_lbl = ft.Text("", size=12, color=CYAN)
        self.p_lbl = ft.Text("", size=12, color=AMBER)
        self.sync_txt = ft.Text("", size=16, weight=ft.FontWeight.BOLD, color=TEXT)
        self.sync_meter = Meter(self.cw, GREEN, 10)
        return ft.Column([self.t_lbl, t_box, self.p_lbl, p_box,
                          ft.Row([self.sync_txt], alignment=ft.MainAxisAlignment.CENTER), self.sync_meter.box],
                         spacing=6)

    def build_controls(self) -> ft.Control:
        self.freq_txt = ft.Text("", size=13, color=TEXT, weight=ft.FontWeight.BOLD)
        row1 = ft.Row([
            make_icon_button("KEYBOARD_DOUBLE_ARROW_LEFT", lambda: self._phase(-0.06), AMBER, 22, 52, PANEL2),
            make_icon_button("CHEVRON_LEFT", lambda: self._phase(-0.015), AMBER, 22, 52, PANEL2),
            make_icon_button("CHEVRON_RIGHT", lambda: self._phase(0.015), AMBER, 22, 52, PANEL2),
            make_icon_button("KEYBOARD_DOUBLE_ARROW_RIGHT", lambda: self._phase(0.06), AMBER, 22, 52, PANEL2),
        ], alignment=ft.MainAxisAlignment.CENTER, spacing=12)
        row2 = ft.Row([
            make_icon_button("REMOVE", lambda: self._freq(-1), CYAN, 22, 52, PANEL2),
            ft.Container(content=self.freq_txt, width=130, alignment=_center()),
            make_icon_button("ADD", lambda: self._freq(1), CYAN, 22, 52, PANEL2),
        ], alignment=ft.MainAxisAlignment.CENTER, spacing=12)
        self.phase_lbl = ft.Text("", size=12, color=MUTED, text_align=ft.TextAlign.CENTER)
        self.lock_btn = make_button("", self._lock_signal, "LOCK", AMBER, True, width=self.cw)
        return ft.Column([self.phase_lbl, row1, row2, self.lock_btn], spacing=10,
                         horizontal_alignment=ft.CrossAxisAlignment.CENTER)

    def extra_refresh_texts(self) -> None:
        lg = self.lang
        if hasattr(self, "t_lbl"):
            self.t_lbl.value = tr("incoming", lg)
            self.p_lbl.value = tr("decoder", lg)
            self.phase_lbl.value = tr("phase", lg)
            self.lock_btn.data.value = tr("lock_signal", lg)
            self.freq_txt.value = "%s: %d" % (tr("freq", lg), self.pf)
            self.sync_txt.value = "%s: %d%%" % (tr("sync", lg), int(self.sync * 100))
            for c in (self.t_lbl, self.p_lbl, self.phase_lbl, self.lock_btn, self.freq_txt, self.sync_txt):
                _upd(c)

    def reset_round(self) -> None:
        d = self.d
        pool = {1: [2, 3], 2: [2, 3, 4], 3: [3, 4, 5]}[d]
        self.tf = self.rng.choice(pool)
        self.pf = max(1, min(6, self.tf + self.rng.choice([-1, 1])))
        self.tp = self.rng.random()
        self.pp = self.rng.random()
        self.thresh = self.THRESH[d - 1]
        self.t_now = time.monotonic()
        self.status_key = None
        self.status.value = ""
        self.compute_sync()

    def compute_sync(self) -> float:
        pts = 64
        total = 0.0
        for k in range(pts):
            x = k / pts
            total += abs(self.wave(x, self.tf, self.tp) - self.wave(x, self.pf, self.pp))
        self.sync = max(0.0, 1.0 - (total / pts) / 1.2)
        return self.sync

    def progress(self) -> float:
        return self.sync

    def frame(self, now: float, dt: float) -> None:
        self.t_now = now
        self.tp = (self.tp + 0.006 * self.d * dt) % 1.0
        self.compute_sync()

    def on_decision(self, dec: AIDecision) -> None:
        if dec.action == "lock_on":
            self.tp = (self.tp + self.rng.choice([-1, 1]) * self.rng.uniform(0.04, 0.09)) % 1.0
            self.set_status("jammed", RED)

    def paint(self) -> None:
        amp = 34.0
        for i in range(self.N):
            x = i / self.N
            jitter = 0.93 + 0.07 * math.sin(i * 1.7 + self.t_now * 6.0)
            yt = self.wave(x, self.tf, self.tp) * jitter
            yp = self.wave(x, self.pf, self.pp)
            for bars, y in ((self.t_bars, yt), (self.p_bars, yp)):
                b = bars[i]
                h = abs(y) * amp + 2
                b.height = h
                b.top = 40 - (y * amp if y > 0 else 0) - 1
        self.sync_meter.set(self.sync, GREEN if self.sync >= self.thresh else AMBER)
        self.sync_txt.value = "%s: %d%%" % (tr("sync", self.lang), int(self.sync * 100))
        self.freq_txt.value = "%s: %d" % (tr("freq", self.lang), self.pf)
        _upd(self.t_bars[0].parent if False else self.stage_holder)

    def _note_tap(self) -> None:
        now = time.monotonic()
        self.ai.observe_tap(now, True, 0.0)
        st = self.shell.state.stats
        st["taps"] = st.get("taps", 0) + 1

    async def _phase(self, delta: float) -> None:
        if not self.running:
            return
        self._note_tap()
        self.pp = (self.pp + delta) % 1.0
        self.compute_sync()
        self.paint()

    async def _freq(self, delta: int) -> None:
        if not self.running:
            return
        self._note_tap()
        self.pf = max(1, min(6, self.pf + delta))
        self.compute_sync()
        self.paint()

    async def _lock_signal(self) -> None:
        if not self.running:
            return
        self.compute_sync()
        hit = self.sync >= self.thresh
        self.register_tap(hit, 1.0 - self.sync)
        if not self.running:
            return
        if hit:
            self.paint()
            self.win()
        else:
            self.set_status("sig_miss", RED)
            self.paint()


# ----------------------------------------------------------------------------
# Game shell: screens, story runner, settings
# ----------------------------------------------------------------------------
class _Done:
    def __await__(self):
        return iter(())


class GameShell:
    def __init__(self, page: ft.Page, cfg: RuntimeConfig):
        self.page = page
        self.cfg = cfg
        self.store = SaveStore(cfg.save_path)
        self.state = GameState()
        saved = self.store.load()
        if saved:
            self.state.apply(saved)
        self.voice = DefaultVoiceNarration(page, self.state.voice_on, cfg.custom_ai_tts_endpoint)
        self.pack_chapter: Optional[Chapter] = None
        self.pack_status = "pack_missing"
        self.pack_detail = ""
        self.language_shown = False
        self.new_game_armed = False
        self._tasks: set = set()
        self._view = "none"
        self._flash: dict = {}
        # story runner
        self.chapter: Optional[Chapter] = None
        self.queue: deque = deque()
        self.idx = 0
        self.cur_idx = 0
        self.cur_node: Optional[dict] = None
        self.scene: dict = {"visual": "dark", "en": "", "hi": ""}
        self.active_game: Optional[TapGame] = None
        self.busy = False
        # chrome
        self.top = ft.Container(padding=_pad_sym(12, 6), bgcolor=BG2, border=ft.Border(
            bottom=ft.BorderSide(1, LINE)))
        self.body = ft.Container(expand=True, padding=_pad_all(12))
        self.layout = ft.Column([self.top, self.body], spacing=0, expand=True)

    # -- plumbing -------------------------------------------------------------
    @property
    def lang(self) -> str:
        return self.state.lang

    def t(self, key: str) -> str:
        return tr(key, self.lang)

    def content_w(self) -> float:
        w = getattr(self.page, "width", None) or 360
        try:
            w = float(w)
        except (TypeError, ValueError):
            w = 360.0
        return max(280.0, min(420.0, w - 24))

    def spawn(self, coro) -> None:
        task = asyncio.ensure_future(coro)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    def save(self) -> bool:
        self.state.voice_on = self.voice.enabled
        return self.store.save(self.state)

    def attach(self) -> None:
        if self.layout not in self.page.controls:
            _page_reset(self.page)
            self.page.add(self.layout)
        self.render_top()

    def set_body(self, controls: list) -> None:
        self.attach()
        col = ft.Column(controls, scroll=ft.ScrollMode.AUTO, spacing=12,
                        horizontal_alignment=ft.CrossAxisAlignment.CENTER, expand=True)
        self.body.content = col
        self.page.update()

    def leave_game(self) -> None:
        if self.active_game:
            self.active_game.stop()
            self.active_game = None

    # -- top bar --------------------------------------------------------------
    def render_top(self) -> None:
        lang_label = "EN" if self.lang == "hi" else "हिंदी"
        chip = ft.Container(
            content=ft.Row([ft.Icon(_ic("TRANSLATE"), color=BG, size=16),
                            ft.Text(lang_label, color=BG, size=13, weight=ft.FontWeight.BOLD)],
                           spacing=4, tight=True),
            bgcolor=AMBER, border_radius=16, padding=_pad_sym(10, 6), on_click=self._toggle_lang_click)
        voice_icon = "VOLUME_UP" if self.voice.enabled else "VOLUME_OFF"
        self.top.content = ft.Row([
            ft.Text(self.t("app_title"), size=15, weight=ft.FontWeight.BOLD, color=AMBER, expand=True),
            chip,
            make_icon_button(voice_icon, self._toggle_voice, GREEN if self.voice.enabled else MUTED),
            make_icon_button("SETTINGS", self.show_settings, TEXT),
            make_icon_button("HOME", self.show_menu, TEXT),
        ], spacing=4, vertical_alignment=ft.CrossAxisAlignment.CENTER)

    async def _toggle_lang_click(self, e=None) -> None:
        await self.set_lang("en" if self.lang == "hi" else "hi")

    async def set_lang(self, lang: str) -> None:
        if lang not in ("en", "hi"):
            return
        self.state.lang = lang
        self.save()
        self.render_top()
        if self._view == "story":
            self._refresh_story_view()
        elif self._view == "game" and self.active_game:
            self.active_game.refresh_texts()
        elif self._view in ("menu", "settings", "pack", "chapter_card", "chapter_done", "lang"):
            self._rebuild_current_view()
        self.page.update()

    async def _toggle_voice(self) -> None:
        self.voice.enabled = not self.voice.enabled
        self.save()
        if not self.voice.enabled:
            await self.voice.stop()
        self.render_top()
        if self._view == "settings":
            self.show_settings()
        else:
            self.page.update()

    def _rebuild_current_view(self) -> None:
        v = self._view
        if v == "menu":
            self.show_menu()
        elif v == "settings":
            self.show_settings()
        elif v == "pack":
            self.show_pack_ready()
        elif v == "chapter_card" and self.chapter:
            self.show_chapter_card(self.chapter)
        elif v == "chapter_done" and self.chapter:
            self.show_chapter_done(self.chapter)
        elif v == "lang":
            self.show_language_screen()

    # -- boot / language ------------------------------------------------------
    async def boot(self) -> None:
        self.page.title = "Jord Ramond - QDot Games"
        self.page.bgcolor = BG
        self.page.padding = 0
        try:
            self.page.theme_mode = ft.ThemeMode.DARK
        except Exception:
            pass
        await play_qdot_heist_intro(self.page, on_complete=self.show_language_screen)
        if not self.language_shown:
            await self.show_language_screen()

    async def show_language_screen(self, *_a, **_k):
        self.language_shown = True
        self._view = "lang"
        self.leave_game()

        async def choose(lang: str):
            await self.set_lang(lang)
            self.show_menu()

        body = [
            build_backdrop("vault", self.content_w(), 150),
            ft.Text("ONE BULLET TRUTH", size=28, weight=ft.FontWeight.BOLD, color=AMBER),
            ft.Text("%s  |  %s" % (tr("choose_lang", "en"), tr("choose_lang", "hi")), size=14, color=MUTED,
                    text_align=ft.TextAlign.CENTER),
            make_button("English (Default)", lambda: choose("en"), "TRANSLATE", AMBER, True,
                        width=self.content_w(), size=16),
            make_button("हिंदी (Hindi)", lambda: choose("hi"), "TRANSLATE", CYAN, False,
                        width=self.content_w(), size=16),
            ft.Text(tr("studio", "en"), size=12, color=MUTED),
        ]
        self.set_body(body)
        return _Done()

    # -- menu -------------------------------------------------------------------
    def chapters(self) -> list:
        return BUILTIN_CHAPTERS + [self.pack_chapter or MISSION3_SLOT]

    def chapter_by_id(self, cid: Optional[str]) -> Optional[Chapter]:
        for c in self.chapters():
            if c.id == cid:
                return c
        return None

    def is_unlocked(self, i: int) -> bool:
        if i == 0:
            return True
        prev = self.chapters()[i - 1]
        return prev.id in self.state.completed

    def refresh_pack(self) -> None:
        self.pack_chapter, self.pack_status, self.pack_detail = load_pack_chapter()

    def show_menu(self, *_a) -> None:
        self.leave_game()
        self._view = "menu"
        self.refresh_pack()
        cw = self.content_w()
        lg = self.lang
        body: list = [
            build_backdrop("vault", cw, 140),
            ft.Text(self.t("app_title"), size=28, weight=ft.FontWeight.BOLD, color=AMBER),
            ft.Text(self.t("subtitle"), size=13, color=MUTED),
        ]
        cur = self.chapter_by_id(self.state.chapter_id)
        if cur:
            body.append(make_button(self.t("continue"), self.continue_game, "PLAY_ARROW", AMBER, True, width=cw))
        elif not self.state.completed:
            body.append(make_button(self.t("new_game"), self.new_game, "PLAY_ARROW", AMBER, True, width=cw))
        body.append(ft.Text(self.t("chapters"), size=16, weight=ft.FontWeight.BOLD, color=TEXT))
        for i, ch in enumerate(self.chapters()):
            body.append(self._chapter_tile(i, ch, cw))
        if self.state.has_progress():
            label = self.t("new_game_confirm") if self.new_game_armed else self.t("new_game")
            body.append(make_button(label, self.new_game, "REFRESH", RED if self.new_game_armed else MUTED,
                                    False, width=cw))
        flash = self._flash.pop("menu", "")
        if flash:
            body.append(ft.Text(flash, size=12, color=AMBER))
        self.set_body(body)

    def _chapter_tile(self, i: int, ch: Chapter, cw: float):
        lg = self.lang
        unlocked = self.is_unlocked(i)
        done = ch.id in self.state.completed
        if done:
            icon, col, status = "CHECK_CIRCLE", GREEN, self.t("completed")
        elif unlocked:
            icon, col, status = "LOCK_OPEN", AMBER, self.t("available")
        else:
            icon, col, status = "LOCK", MUTED, self.t("locked")
        title = pick(ch.title, lg)
        if ch.external and not self.pack_chapter:
            status = self.t("ready_pack") if unlocked else self.t("locked")
        label = "Prologue" if (ch.id == "prologue" and lg == "en") else ("प्रस्तावना" if ch.id == "prologue" else
                                                                         ("%s %d" % ("Mission" if lg == "en" else "मिशन", i)))

        async def open_it():
            if not unlocked:
                self._flash["menu"] = self.t("locked_hint")
                self.show_menu()
                return
            if ch.external and not self.pack_chapter:
                self.show_pack_ready()
                return
            self.start_chapter_card(ch)

        return ft.Container(
            content=ft.Row([
                ft.Icon(_ic(icon), color=col, size=26),
                ft.Column([
                    ft.Text("%s - %s" % (label, ch.year), size=11, color=MUTED),
                    ft.Text(title, size=15, weight=ft.FontWeight.BOLD, color=TEXT if unlocked else MUTED),
                    ft.Text(status, size=11, color=col),
                ], spacing=1, expand=True),
            ], spacing=12, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            bgcolor=PANEL, border_radius=12, border=_border_all(1, LINE), padding=_pad_all(12),
            width=cw, on_click=self._async(open_it))

    @staticmethod
    def _async(fn: Callable):
        async def h(e=None):
            res = fn()
            if inspect.isawaitable(res):
                await res
        return h

    async def new_game(self) -> None:
        if self.state.has_progress() and not self.new_game_armed:
            self.new_game_armed = True
            self.show_menu()
            return
        self.new_game_armed = False
        lang, voice = self.state.lang, self.voice.enabled
        self.state = GameState(lang=lang, voice_on=voice)
        self.save()
        self.start_chapter_card(PROLOGUE)

    async def continue_game(self) -> None:
        ch = self.chapter_by_id(self.state.chapter_id)
        if not ch or not ch.nodes:
            self.show_menu()
            return
        await self.start_chapter(ch, self.state.node_idx)

    # -- chapter card / story runner --------------------------------------------
    def start_chapter_card(self, ch: Chapter) -> None:
        self.leave_game()
        self.chapter = ch
        self.show_chapter_card(ch)

    def show_chapter_card(self, ch: Chapter) -> None:
        self._view = "chapter_card"
        cw = self.content_w()
        body = [
            build_backdrop("rain" if ch.id == "prologue" else "dark", cw, 150),
            ft.Text(ch.year, size=36, weight=ft.FontWeight.BOLD, color=AMBER),
            ft.Text(pick(ch.title, self.lang), size=22, weight=ft.FontWeight.BOLD, color=TEXT,
                    text_align=ft.TextAlign.CENTER),
            make_button(self.t("begin"), lambda: self.start_chapter(ch, 0), "PLAY_ARROW", AMBER, True, width=cw),
        ]
        self.set_body(body)

    async def start_chapter(self, ch: Chapter, idx: int = 0) -> None:
        self.leave_game()
        self.chapter = ch
        self.queue.clear()
        self.idx = max(0, min(idx, len(ch.nodes) - 1))
        self.cur_idx = self.idx
        self.scene = {"visual": "dark", "en": "", "hi": ""}
        for n in ch.nodes[: self.idx]:
            if n.get("t") == "scene":
                self.scene = n
        self.state.chapter_id = ch.id
        self.state.node_idx = self.idx
        self.save()
        self._mount_story()
        await self._step()

    def _mount_story(self) -> None:
        self._view = "story"
        cw = self.content_w()
        self.sv_back = ft.Container(width=cw)
        self.sv_who = ft.Text("", size=14, weight=ft.FontWeight.BOLD, color=AMBER)
        self.sv_text = ft.Text("", size=16, color=TEXT)
        self.sv_hint = ft.Text("", size=11, color=MUTED)
        self.sv_prog = ft.Text("", size=11, color=MUTED)
        self.sv_choices = ft.Column([], spacing=8)
        self.sv_panel = ft.Container(
            content=ft.Column([ft.Row([self.sv_who, self.sv_prog], alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
                               self.sv_text, self.sv_choices, self.sv_hint], spacing=10),
            bgcolor=PANEL, border_radius=12, border=_border_all(1, LINE), padding=_pad_all(14), width=cw,
            on_click=self._panel_tap)
        self._apply_backdrop()
        self.set_body([self.sv_back, self.sv_panel])
        self._refresh_story_view()

    def _apply_backdrop(self) -> None:
        cw = self.content_w()
        cap = pick({"en": self.scene.get("en", ""), "hi": self.scene.get("hi", "")}, self.lang)
        self.sv_back.content = build_backdrop(self.scene.get("visual", "dark"), cw, 150, cap)

    def _refresh_story_view(self) -> None:
        if not hasattr(self, "sv_back"):
            return
        self._apply_backdrop()
        n = self.cur_node
        total = len(self.chapter.nodes) if self.chapter else 1
        self.sv_prog.value = "%d / %d" % (min(self.cur_idx + 1, total), total)
        self.sv_hint.value = self.t("tap_continue")
        if n and n.get("t") == "line":
            name, col = speaker_info(n["who"], self.lang)
            self.sv_who.value = name
            self.sv_who.color = col
            self.sv_text.value = pick(n, self.lang)
            self.sv_choices.controls = []
            self.sv_hint.visible = True
        elif n and n.get("t") == "choice":
            self._build_choices(n)
        self.page.update()

    def _build_choices(self, node: dict) -> None:
        self.sv_who.value = ""
        self.sv_text.value = ""
        self.sv_hint.visible = False
        btns = []
        for opt in node["options"]:
            async def pick_opt(o=opt):
                await self._choose(node, o)
            btns.append(make_button(pick(opt, self.lang), pick_opt, None, AMBER, False,
                                    width=self.content_w() - 30, size=14))
        self.sv_choices.controls = btns

    async def _choose(self, node: dict, opt: dict) -> None:
        for k, v in opt.get("set", {}).items():
            self.state.flags[k] = v
        for line in reversed(opt.get("reply", [])):
            self.queue.appendleft(line)
        await self._step()

    async def _panel_tap(self, e=None) -> None:
        if self._view != "story" or self.busy:
            return
        if self.cur_node and self.cur_node.get("t") == "choice":
            return
        await self._step()

    def _pop(self) -> Optional[dict]:
        if self.queue:
            return self.queue.popleft()
        if not self.chapter or self.idx >= len(self.chapter.nodes):
            return None
        n = self.chapter.nodes[self.idx]
        self.cur_idx = self.idx
        self.idx += 1
        return n

    async def _step(self) -> None:
        self.busy = True
        try:
            await self.voice.stop()
            while True:
                node = self._pop()
                if node is None or node.get("t") == "end":
                    await self._finish_chapter()
                    return
                t = node["t"]
                if t == "scene":
                    self.scene = node
                    continue
                self.cur_node = node
                self.state.node_idx = self.cur_idx
                self.save()
                if t == "line":
                    self._refresh_story_view()
                    name, _c = speaker_info(node["who"], self.lang)
                    await self.voice.speak(pick(node, self.lang), self.lang)
                    return
                if t == "choice":
                    self._refresh_story_view()
                    return
                if t == "game":
                    self._start_game(node)
                    return
        finally:
            self.busy = False

    def _start_game(self, node: dict) -> None:
        cls = SafeTumblerMiniGame if node.get("kind") == "tumbler" else SignalDecoderMiniGame
        g = cls(self, node.get("d", 1), self._game_won)
        self.active_game = g
        self._view = "game"
        self.set_body(g.build())

    async def _game_won(self) -> None:
        self.leave_game()
        self.save()
        self._mount_story()
        await self._step()

    async def _finish_chapter(self) -> None:
        ch = self.chapter
        if ch and ch.id not in self.state.completed:
            self.state.completed.append(ch.id)
        self.state.chapter_id = None
        self.state.node_idx = 0
        self.save()
        if ch:
            self.show_chapter_done(ch)
        else:
            self.show_menu()

    def show_chapter_done(self, ch: Chapter) -> None:
        self._view = "chapter_done"
        cw = self.content_w()
        body = [
            build_backdrop("dark", cw, 120),
            ft.Text(self.t("chapter_done"), size=22, weight=ft.FontWeight.BOLD, color=GREEN),
            ft.Text(pick(ch.title, self.lang), size=16, color=TEXT, text_align=ft.TextAlign.CENTER),
        ]
        chs = self.chapters()
        nxt = None
        for i, c in enumerate(chs):
            if c.id == ch.id and i + 1 < len(chs):
                nxt = chs[i + 1]
        if nxt is not None:
            async def go_next():
                self.refresh_pack()
                nx = self.chapter_by_id(nxt.id)
                if nx and nx.external and not self.pack_chapter:
                    self.show_pack_ready()
                elif nx:
                    self.start_chapter_card(nx)
            body.append(make_button(self.t("next_mission"), go_next, "ARROW_FORWARD", AMBER, True, width=cw))
        body.append(make_button(self.t("menu"), self.show_menu, "HOME", MUTED, False, width=cw))
        self.set_body(body)

    # -- Mission 3 slot -----------------------------------------------------------
    def show_pack_ready(self, *_a) -> None:
        self.leave_game()
        self._view = "pack"
        cw = self.content_w()
        lg = self.lang
        status = self.t(self.pack_status)
        detail = self.pack_detail
        body: list = [
            build_backdrop("circuit", cw, 140),
            ft.Text(self.t("ready_pack"), size=20, weight=ft.FontWeight.BOLD, color=AMBER,
                    text_align=ft.TextAlign.CENTER),
            ft.Text(self.t("ready_pack_help"), size=13, color=MUTED),
            ft.Text(status + (" " + detail if self.pack_status == "pack_invalid" else ""), size=12, color=TEXT),
            ft.Text(self.t("searched"), size=12, color=MUTED),
        ]
        for p in pack_search_paths():
            body.append(ft.Text(p, size=11, color=MUTED, selectable=True))

        async def reload_pack():
            self.refresh_pack()
            if self.pack_chapter and self.is_unlocked(3):
                self.start_chapter_card(self.pack_chapter)
            else:
                self.show_pack_ready()

        async def save_now():
            self._flash["pack"] = self.t("saved") if self.save() else self.t("save_fail")
            self.show_pack_ready()

        async def resume_save():
            data = self.store.load()
            if not data:
                self._flash["pack"] = self.t("no_save")
                self.show_pack_ready()
                return
            self.state.apply(data)
            self.voice.enabled = self.state.voice_on
            self.show_menu()

        body += [
            make_button(self.t("reload_pack"), reload_pack, "REFRESH", AMBER, True, width=cw),
            make_button(self.t("save_now"), save_now, "SAVE", CYAN, False, width=cw),
            make_button(self.t("resume_save"), resume_save, "FOLDER_OPEN", CYAN, False, width=cw),
            make_button(self.t("menu"), self.show_menu, "HOME", MUTED, False, width=cw),
        ]
        flash = self._flash.pop("pack", "")
        if flash:
            body.append(ft.Text(flash, size=12, color=AMBER))
        self.set_body(body)

    # -- settings -------------------------------------------------------------------
    def show_settings(self, *_a) -> None:
        if self._view != "settings":
            self._return_view = self._view
        self.leave_game()
        self._view = "settings"
        cw = self.content_w()
        lg = self.lang
        if self.voice.js_ok is True:
            js = self.t("js_ok")
        elif self.voice.js_ok is False:
            js = self.t("js_bad")
        else:
            js = self.t("js_unknown")
        mode = self.t("tts_mode_custom") if self.voice.custom_ai_tts_endpoint else self.t("tts_mode_default")

        async def test_voice():
            await self.voice.speak(self.t("voice_test_line"), self.lang, force=True)
            self.show_settings()

        async def reset_save():
            self.store.erase()
            lang, voice = self.state.lang, self.voice.enabled
            self.state = GameState(lang=lang, voice_on=voice)
            self.chapter = None
            self._flash["menu"] = self.t("reset_done")
            self.show_menu()

        body = [
            ft.Text(self.t("settings"), size=22, weight=ft.FontWeight.BOLD, color=AMBER),
            make_button(self.voice.label(lg), self._toggle_voice,
                        "VOLUME_UP" if self.voice.enabled else "VOLUME_OFF",
                        GREEN if self.voice.enabled else MUTED, self.voice.enabled, width=cw, size=13),
            ft.Text(self.t("voice_note"), size=12, color=MUTED),
            ft.Text(mode, size=12, color=TEXT),
            ft.Text(js, size=12, color=TEXT),
            make_button(self.t("voice_test"), test_voice, "PLAY_ARROW", CYAN, False, width=cw),
            ft.Text(self.t("language"), size=14, weight=ft.FontWeight.BOLD, color=TEXT),
            ft.Row([
                make_button("English", lambda: self.set_lang("en"), None, AMBER, self.lang == "en", width=cw / 2 - 6),
                make_button("हिंदी", lambda: self.set_lang("hi"), None, AMBER, self.lang == "hi", width=cw / 2 - 6),
            ], spacing=12),
            make_button(self.t("save_now"), self._save_flash, "SAVE", CYAN, False, width=cw),
            make_button(self.t("reset_save"), reset_save, "REFRESH", RED, False, width=cw),
            make_button(self.t("menu"), self.show_menu, "HOME", MUTED, False, width=cw),
        ]
        flash = self._flash.pop("settings", "")
        if flash:
            body.append(ft.Text(flash, size=12, color=AMBER))
        self.set_body(body)

    async def _save_flash(self) -> None:
        self._flash["settings"] = self.t("saved") if self.save() else self.t("save_fail")
        self.show_settings()


# ----------------------------------------------------------------------------
# Intro (external module with safe fallback)
# ----------------------------------------------------------------------------
try:
    from qdot_heist_intro import play_qdot_heist_intro  # type: ignore
except Exception:  # module missing or broken: use the built-in fallback intro
    async def play_qdot_heist_intro(page, on_complete=None):  # type: ignore[no-redef]
        _page_reset(page)
        page.bgcolor = BG
        title = ft.Text("QDOT GAMES", size=34, weight=ft.FontWeight.BOLD, color=AMBER, opacity=0)
        sub = ft.Text("presents", size=14, color=MUTED, opacity=0)
        mark = ft.Stack([_ring(60, 60, r, AMBER, 3, 0.9 - i * 0.2) for i, r in enumerate((54, 38, 22))]
                        + [_dot(60, 60, 4, AMBER)], width=120, height=120)
        page.add(ft.Container(
            content=ft.Column([mark, title, sub], alignment=ft.MainAxisAlignment.CENTER,
                              horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=14),
            alignment=_center(), expand=True))
        page.update()
        for o in (0.3, 0.6, 1.0):
            title.opacity = o
            sub.opacity = o
            page.update()
            await asyncio.sleep(0.35)
        await asyncio.sleep(0.8)
        if on_complete:
            res = on_complete()
            if inspect.isawaitable(res):
                await res


# ----------------------------------------------------------------------------
# Entry points
# ----------------------------------------------------------------------------
async def main(page: ft.Page):
    shell = GameShell(page, RUNTIME)
    await shell.boot()


def run_game(custom_ai_tts_endpoint: Optional[str] = None, save_path: Optional[str] = None,
             pack_path: Optional[str] = None, web: bool = False, port: int = 8550) -> None:
    """Launcher hook. The operator can pass a custom AI TTS endpoint without editing the game."""
    if custom_ai_tts_endpoint:
        RUNTIME.custom_ai_tts_endpoint = custom_ai_tts_endpoint
    if save_path:
        RUNTIME.save_path = save_path
    if pack_path:
        RUNTIME.pack_path = pack_path
    kwargs: dict = {}
    if web:
        kwargs = {"view": ft.AppView.WEB_BROWSER, "port": port}
    if hasattr(ft, "run"):
        ft.run(main, **kwargs)
    else:  # pragma: no cover - older Flet
        ft.app(target=main, **kwargs)


if __name__ == "__main__":
    _web = "--web" in sys.argv
    _port = 8550
    if "--port" in sys.argv:
        try:
            _port = int(sys.argv[sys.argv.index("--port") + 1])
        except (IndexError, ValueError):
            pass
    run_game(web=_web, port=_port)
