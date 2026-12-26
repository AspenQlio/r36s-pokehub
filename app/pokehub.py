#!/usr/bin/env python3
"""PokéHub: the GBA and DS Pokémon games of a R36S on one 640x480 screen.

Exit codes: 0 back to EmulationStation, 10 a game was chosen (its command is in LAUNCH_FILE; PokeHub.sh runs it
and opens the hub again), anything else an error (PokeHub.sh then goes back to EmulationStation).
"""
import ctypes
import json
import math
import os
import sys
import threading
import time
import traceback

T0 = time.time()
APP_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, APP_DIR)
sys.path.insert(0, os.path.join(APP_DIR, "vendor"))
if "PYSDL2_DLL_PATH" not in os.environ and os.path.exists("/usr/lib/libSDL2-2.0.so.0"):
    os.environ["PYSDL2_DLL_PATH"] = "/usr/lib"

# sdlmin binds only the SDL functions PokéHub uses (PySDL2 took about 2 s to import on the R36S). If it cannot
# load, the full PySDL2 in app/vendor does the same job. POKEHUB_SDL=pysdl2 forces PySDL2.
SDL_NOTE = ""
try:
    if os.environ.get("POKEHUB_SDL") == "pysdl2":
        raise ImportError("POKEHUB_SDL=pysdl2")
    import sdlmin as sdl2  # noqa: E402
    sdlimage = sdlttf = sdl2
except Exception as _e:  # noqa: BLE001
    SDL_NOTE = "sdlmin no cargó (%s): uso PySDL2" % _e
    import sdl2  # noqa: E402
    from sdl2 import sdlimage, sdlttf  # noqa: E402

import library  # noqa: E402
import sound  # noqa: E402

T_IMPORTS = time.time()

W, H = 640, 480
EXIT_LAUNCH = 10
EXIT_POWEROFF = 20         # PokeHub.sh turns the console off

ROMS = os.environ.get("POKEHUB_ROMS", "/storage/roms")
FULLDEX_DIR = os.environ.get("POKEHUB_FULLDEX", os.path.join(ROMS, "ports", "fulldex"))
DS_DIR = os.environ.get("POKEHUB_DS_DIR", os.path.join(FULLDEX_DIR, "roms"))
DS_SAVES = os.environ.get("POKEHUB_DS_SAVES", os.path.join(FULLDEX_DIR, "saves"))
GBA_DIR = os.environ.get("POKEHUB_GBA_DIR", os.path.join(ROMS, "gba"))
DS_STATES = os.environ.get("POKEHUB_DS_STATES", os.path.join(FULLDEX_DIR, "states"))
NDS_DIR = os.environ.get("POKEHUB_NDS_DIR", os.path.join(ROMS, "nds"))   # DraStic's saves
GBA_STATES = os.environ.get("POKEHUB_GBA_STATES", os.path.join(ROMS, "savestates", "gba"))
ASIDE_DIR = "pokehub-aparte"           # inside each states folder: the auto-save set aside by "Menú del juego"
FULLDEX_CFG = os.environ.get("POKEHUB_FULLDEX_CFG", os.path.join(FULLDEX_DIR, "settings.cfg"))
STATE_FILE = os.environ.get("POKEHUB_STATE", os.path.join(APP_DIR, "state.json"))
CACHE_FILE = os.path.join(os.path.dirname(os.path.abspath(STATE_FILE)), "cache.json")   # what the DS ROMs show
LAUNCH_FILE = os.environ.get("POKEHUB_LAUNCH", "/tmp/pokehub-launch.json")
ENDED_FILE = os.environ.get("POKEHUB_ENDED", "/tmp/pokehub-ended")     # PokeHub.sh writes when the game ended
BACKUPS = os.environ.get("POKEHUB_BACKUPS", os.path.join(APP_DIR, "backups"))
KEEP_BACKUPS = 5
LOW_BATTERY = 15
FONT_DIR = os.path.join(APP_DIR, "assets", "fonts")
SYSTEM_CFG = os.environ.get("POKEHUB_SYSTEM_CFG", "/storage/.config/system/configs/system.cfg")
PORT_SH = os.environ.get("POKEHUB_PORT_SH", os.path.join(ROMS, "ports", "PokeHub.sh"))   # as ES names it

# Colours
BG = (14, 20, 31)
PANEL = (24, 33, 48)
PANEL2 = (35, 47, 67)
LINE = (49, 63, 86)
RED = (226, 54, 26)
YELLOW = (255, 204, 0)
TEXT = (241, 245, 251)
DIM = (146, 159, 180)
GOOD = (88, 204, 128)
SYS_COL = {"ds": (74, 132, 255), "gba": (152, 98, 236)}
SYS_NAME = {"ds": "Nintendo DS", "gba": "Game Boy Advance"}
TABS = ["ds", "gba"]
TAB_LABEL = {"ds": "DS", "gba": "GBA"}
TAB_COL = {"ds": SYS_COL["ds"], "gba": SYS_COL["gba"]}

# FullDex for a 640x480 screen: the 3D world at the screen's own height, 4:3, no widened scenery
# (it costs time and RAM and a 4:3 view does not show it), the GPU world off (it needs OpenGL 4.3).
R36S_PRESET = {"wide_lines": "480", "aspect": "4:3", "ff_low_res": "1", "wide": "0", "wide_gpu": "0"}

SETTINGS = [
    {"label": "Resolución 3D (DS)", "where": "fulldex", "key": "wide_lines", "default": "480",
     "choices": [("360", "360p (más fluido)"), ("480", "480p (la pantalla)"), ("720", "720p")]},
    {"label": "Mostrar FPS (DS)", "where": "fulldex", "key": "show_fps", "default": "0",
     "choices": [("0", "No"), ("1", "Sí")]},
    {"label": "Escenario ensanchado (DS)", "where": "fulldex", "key": "wide", "default": "0",
     "choices": [("0", "No (recomendado)"), ("1", "Sí")]},
    {"label": "Avance rápido liviano (DS)", "where": "fulldex", "key": "ff_low_res", "default": "1",
     "choices": [("1", "Sí"), ("0", "No")]},
    {"label": "Orden de la lista", "where": "state", "key": "order", "default": "recent",
     "choices": [("recent", "Recientes primero"), ("az", "A-Z"), ("time", "Más jugados")]},
    {"label": "Juegos ocultos", "where": "state", "key": "show_hidden", "default": "0",
     "choices": [("0", "No mostrar"), ("1", "Mostrar")]},
    {"label": "Encender en PokéHub", "where": "boot", "key": "boot", "default": "0",
     "choices": [("1", "Sí"), ("0", "No (EmulationStation)")]},
    {"label": "Sonidos del menú", "where": "state", "key": "sfx", "default": "1", "reload": False,
     "choices": [("1", "Sí"), ("0", "No")]},
    {"label": "Música de fondo", "where": "state", "key": "music", "default": "1", "reload": False,
     "choices": [("1", "Sí"), ("0", "No")]},
    {"label": "Probar botones", "where": "action", "key": "buttons", "default": "", "choices": [("", "Abrir")]},
]

ROW_H = 50
LIST_X, LIST_Y, LIST_W = 10, 52, 368
ROWS = 7
CARD_X, CARD_Y, CARD_W, CARD_H = 388, 52, 242, 386
PIC_MAX_W, PIC_MAX_H = 202, 148        # the card's picture box: covers are kept at this size
SET_ROWS = 7                           # settings rows on screen at once
# how deep each screen is: going deeper sounds "open", coming back sounds "back"
DEPTH = {"list": 0, "settings": 1, "menu": 1, "confirm": 1, "battery": 1, "resume": 1, "backups": 2, "buttons": 2,
         "poweroff": 2,
         "restore": 3}

# R36S joystick buttons when SDL has no controller mapping for it (es_input.cfg / gamecontrollerdb)
RAW_BUTTONS = {1: "a", 0: "b", 2: "x", 3: "y", 4: "l", 5: "r", 6: "l2", 7: "r2", 8: "select", 9: "start",
               13: "up", 14: "down", 15: "left", 16: "right"}
HATS = {sdl2.SDL_HAT_UP: "up", sdl2.SDL_HAT_DOWN: "down", sdl2.SDL_HAT_LEFT: "left", sdl2.SDL_HAT_RIGHT: "right"}
BUTTON_NAMES = {"a": "A", "b": "B", "x": "X", "y": "Y", "l": "L", "r": "R", "l2": "L2", "r2": "R2",
                "select": "SELECT", "start": "START", "up": "↑", "down": "↓", "left": "←", "right": "→"}
PAD_BUTTONS = {
    sdl2.SDL_CONTROLLER_BUTTON_A: "a", sdl2.SDL_CONTROLLER_BUTTON_B: "b",
    sdl2.SDL_CONTROLLER_BUTTON_X: "x", sdl2.SDL_CONTROLLER_BUTTON_Y: "y",
    sdl2.SDL_CONTROLLER_BUTTON_LEFTSHOULDER: "l", sdl2.SDL_CONTROLLER_BUTTON_RIGHTSHOULDER: "r",
    sdl2.SDL_CONTROLLER_BUTTON_BACK: "select", sdl2.SDL_CONTROLLER_BUTTON_START: "start",
    sdl2.SDL_CONTROLLER_BUTTON_DPAD_UP: "up", sdl2.SDL_CONTROLLER_BUTTON_DPAD_DOWN: "down",
    sdl2.SDL_CONTROLLER_BUTTON_DPAD_LEFT: "left", sdl2.SDL_CONTROLLER_BUTTON_DPAD_RIGHT: "right",
}
KEYS = {
    sdl2.SDLK_UP: "up", sdl2.SDLK_DOWN: "down", sdl2.SDLK_LEFT: "left", sdl2.SDLK_RIGHT: "right",
    sdl2.SDLK_RETURN: "a", sdl2.SDLK_SPACE: "a", sdl2.SDLK_z: "a", sdl2.SDLK_x: "b",
    sdl2.SDLK_ESCAPE: "b", sdl2.SDLK_BACKSPACE: "b", sdl2.SDLK_y: "y", sdl2.SDLK_s: "y",
    sdl2.SDLK_a: "x", sdl2.SDLK_c: "start", sdl2.SDLK_v: "select",
    sdl2.SDLK_q: "l", sdl2.SDLK_e: "r", sdl2.SDLK_TAB: "r",
    sdl2.SDLK_1: "l2", sdl2.SDLK_3: "r2", sdl2.SDLK_PAGEUP: "l2", sdl2.SDLK_PAGEDOWN: "r2",
}
REPEATING = ("up", "down", "left", "right")


def when_text(ts):
    if not ts:
        return "Sin jugar todavía"
    days = int((time.time() - ts) // 86400)
    if days <= 0:
        return "Jugado hoy"
    if days == 1:
        return "Jugado ayer"
    return "Jugado hace %d días" % days


def battery():
    """(percent, charging) of the first battery found, or (None, False)."""
    fake = os.environ.get("POKEHUB_BATTERY")          # laptop preview: POKEHUB_BATTERY=12
    if fake:
        return int(fake), False
    base = "/sys/class/power_supply"
    try:
        for n in sorted(os.listdir(base)):
            cap = os.path.join(base, n, "capacity")
            if os.path.exists(cap):
                with open(cap) as f:
                    pct = int(f.read().strip())
                status = ""
                try:
                    with open(os.path.join(base, n, "status")) as f:
                        status = f.read().strip()
                except OSError:
                    pass
                return max(0, min(100, pct)), status == "Charging"
    except (OSError, ValueError):
        pass
    return None, False


class Gfx:
    """Drawing on a SDL renderer at a fixed 640x480: rectangles, rounded shapes, cached text and pictures."""

    def __init__(self, renderer):
        self.r = renderer
        self.fonts = {}
        self.text_cache = {}
        self.tex_cache = {}
        self.accents = {}
        self.fit_cache = {}

    def accent(self, g):
        """The game's main colour (from its DS icon or its cover), or None."""
        if g.path not in self.accents:
            c = None
            cover = library.ds_cover(g.name) if g.system == "ds" else None
            if cover and cover["top"]:
                c = cover["bottom"] if cover["light"] else cover["top"]
            elif g.icon:
                c = library.accent_color(g.icon, 32, 32, 128)
            elif g.image:
                self.picture(g.image)
                c = self.accents.get(("img", g.image))
            self.accents[g.path] = c
        return self.accents[g.path]

    def font(self, size, bold=False):
        k = (size, bold)
        if k not in self.fonts:
            path = os.path.join(FONT_DIR, "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf")
            f = sdlttf.TTF_OpenFont(path.encode(), size)
            if not f:
                raise RuntimeError("font %s: %s" % (path, sdlttf.TTF_GetError()))
            self.fonts[k] = f
        return self.fonts[k]

    def color(self, c, a=255):
        sdl2.SDL_SetRenderDrawColor(self.r, c[0], c[1], c[2], a)

    def fill(self, x, y, w, h, c, a=255):
        self.color(c, a)
        sdl2.SDL_RenderFillRect(self.r, sdl2.SDL_Rect(int(x), int(y), int(w), int(h)))

    def _poly(self, pts, c, a=255, c2=None, y0=0, y1=1):
        """A convex polygon as a triangle fan; with c2, a vertical gradient from c (at y0) to c2 (at y1)."""
        n = len(pts)
        verts = (sdl2.SDL_Vertex * n)()
        col = sdl2.SDL_Color(c[0], c[1], c[2], a)
        for i, (x, y) in enumerate(pts):
            verts[i].position = sdl2.SDL_FPoint(x, y)
            if c2 is None:
                verts[i].color = col
            else:
                m = mix(c, c2, max(0.0, min(1.0, (y - y0) / max(1, y1 - y0))))
                verts[i].color = sdl2.SDL_Color(m[0], m[1], m[2], a)
        idx = (ctypes.c_int * (3 * (n - 2)))()
        for i in range(n - 2):
            idx[3 * i], idx[3 * i + 1], idx[3 * i + 2] = 0, i + 1, i + 2
        sdl2.SDL_RenderGeometry(self.r, None, verts, n, idx, 3 * (n - 2))

    def rrect(self, x, y, w, h, rad, c, a=255, c2=None):
        rad = max(0, min(rad, w / 2, h / 2))
        if rad < 1 and c2 is None:
            return self.fill(x, y, w, h, c, a)
        pts = []
        for cx, cy, start in ((x + w - rad, y + rad, -90), (x + w - rad, y + h - rad, 0),
                              (x + rad, y + h - rad, 90), (x + rad, y + rad, 180)):
            for s in range(7):
                ang = math.radians(start + s * 15)
                pts.append((cx + rad * math.cos(ang), cy + rad * math.sin(ang)))
        self._poly(pts, c, a, c2, y, y + h)

    def clip(self, x=None, y=0, w=0, h=0):
        """Draw only inside this box; clip() draws everywhere again."""
        sdl2.SDL_RenderSetClipRect(self.r, None if x is None else sdl2.SDL_Rect(int(x), int(y), int(w), int(h)))

    def circle(self, cx, cy, rad, c, a=255, start=0, end=360):
        steps = max(12, int(abs(end - start) / 10))
        pts = [(cx, cy)] if (end - start) < 360 else []
        for s in range(steps + 1):
            ang = math.radians(start + (end - start) * s / steps)
            pts.append((cx + rad * math.cos(ang), cy + rad * math.sin(ang)))
        self._poly(pts, c, a)

    def pokeball(self, cx, cy, rad):
        self.circle(cx, cy, rad, (20, 20, 24))
        self.circle(cx, cy, rad - 2, (245, 245, 245))
        self.circle(cx, cy, rad - 2, RED, start=180, end=360)
        self.fill(cx - rad + 2, cy - 1.5, 2 * rad - 4, 3, (20, 20, 24))
        self.circle(cx, cy, rad * 0.38, (20, 20, 24))
        self.circle(cx, cy, rad * 0.24, (245, 245, 245))

    def text_tex(self, s, size, c, bold=False):
        k = (s, size, c, bold)
        hit = self.text_cache.get(k)
        if hit:
            return hit
        if len(self.text_cache) > 400:
            self.clear_text()
        surf = sdlttf.TTF_RenderUTF8_Blended(self.font(size, bold), s.encode("utf-8"), sdl2.SDL_Color(*c, 255))
        if not surf:
            return None
        tex = sdl2.SDL_CreateTextureFromSurface(self.r, surf)
        w, h = surf.contents.w, surf.contents.h
        sdl2.SDL_FreeSurface(surf)
        self.text_cache[k] = (tex, w, h)
        return self.text_cache[k]

    def clear_text(self):
        for tex, _, _ in self.text_cache.values():
            sdl2.SDL_DestroyTexture(tex)
        self.text_cache.clear()

    def text_w(self, s, size, bold=False):
        w, h = ctypes.c_int(), ctypes.c_int()
        sdlttf.TTF_SizeUTF8(self.font(size, bold), s.encode("utf-8"), ctypes.byref(w), ctypes.byref(h))
        return w.value

    def fit(self, s, size, maxw, bold=False):
        k = (s, size, maxw, bold)
        hit = self.fit_cache.get(k)
        if hit is not None:
            return hit
        out = s
        if self.text_w(s, size, bold) > maxw:
            # the longest start of s that fits with "…": a binary search, not one measure per letter
            lo, hi = 0, len(s)
            while lo < hi:
                mid = (lo + hi + 1) // 2
                if self.text_w(s[:mid] + "…", size, bold) <= maxw:
                    lo = mid
                else:
                    hi = mid - 1
            out = s[:lo].rstrip() + "…"
        if len(self.fit_cache) > 2000:
            self.fit_cache.clear()
        self.fit_cache[k] = out
        return out

    def wrap(self, s, size, maxw, bold=False, max_lines=3):
        words, lines, cur = s.split(), [], ""
        for wd in words:
            t = (cur + " " + wd).strip()
            if self.text_w(t, size, bold) <= maxw or not cur:
                cur = t
            else:
                lines.append(cur)
                cur = wd
        if cur:
            lines.append(cur)
        if len(lines) > max_lines:
            lines = lines[:max_lines]
            lines[-1] = self.fit(lines[-1] + " …", size, maxw, bold)
        return [self.fit(l, size, maxw, bold) for l in lines]

    def text(self, s, x, y, size, c=TEXT, bold=False, align="left", maxw=None):
        if not s:
            return 0
        if maxw:
            s = self.fit(s, size, maxw, bold)
        t = self.text_tex(s, size, c, bold)
        if not t:
            return 0
        tex, w, h = t
        if align == "center":
            x -= w / 2
        elif align == "right":
            x -= w
        sdl2.SDL_RenderCopy(self.r, tex, None, sdl2.SDL_Rect(int(x), int(y), w, h))
        return w

    def picture(self, path):
        """A texture from a PNG/JPG file (cached), or None."""
        if path in self.tex_cache:
            return self.tex_cache[path]
        tex = None
        surf = sdlimage.IMG_Load(path.encode("utf-8")) if path else None
        if surf:
            conv = sdl2.SDL_ConvertSurfaceFormat(surf, sdl2.SDL_PIXELFORMAT_RGBA32, 0)
            sdl2.SDL_FreeSurface(surf)
            if conv:
                c = conv.contents
                data = ctypes.string_at(c.pixels, c.pitch * c.h)
                self.accents[("img", path)] = library.accent_color(data, c.w, c.h, c.pitch)
                # Covers are often 640x480 or more and are shown at most in the card's box: keeping them at that
                # size saves video memory, which the R36S's GPU shares with the 1 GB of the whole console.
                k = min(1.0, PIC_MAX_W / c.w, PIC_MAX_H / c.h)
                src = conv
                if k < 1.0:
                    small = sdl2.SDL_CreateRGBSurfaceWithFormat(0, max(1, int(c.w * k)), max(1, int(c.h * k)), 32,
                                                                sdl2.SDL_PIXELFORMAT_RGBA32)
                    if small and sdl2.SDL_SoftStretchLinear(conv, None, small, None) == 0:
                        src = small
                    elif small:
                        sdl2.SDL_FreeSurface(small)
                t = sdl2.SDL_CreateTextureFromSurface(self.r, src)
                if t:
                    tex = (t, src.contents.w, src.contents.h)
                if src is not conv:
                    sdl2.SDL_FreeSurface(src)
                sdl2.SDL_FreeSurface(conv)
        self.tex_cache[path] = tex
        return tex

    def icon(self, key, rgba):
        """A texture from 32x32 RGBA bytes (a DS banner icon), drawn with sharp pixels."""
        k = ("icon", key)
        if k in self.tex_cache:
            return self.tex_cache[k]
        buf = ctypes.create_string_buffer(rgba, len(rgba))
        surf = sdl2.SDL_CreateRGBSurfaceWithFormatFrom(buf, 32, 32, 32, 32 * 4, sdl2.SDL_PIXELFORMAT_RGBA32)
        tex = None
        if surf:
            t = sdl2.SDL_CreateTextureFromSurface(self.r, surf)
            sdl2.SDL_FreeSurface(surf)
            sdl2.SDL_SetTextureScaleMode(t, sdl2.SDL_ScaleModeNearest)
            tex = (t, 32, 32)
        self.tex_cache[k] = tex
        return tex

    def blit_fit(self, tex, x, y, w, h):
        """Draws a (texture, w, h) inside the box, keeping its proportions, centred."""
        t, tw, th = tex
        k = min(w / tw, h / th)
        dw, dh = int(tw * k), int(th * k)
        sdl2.SDL_RenderCopy(self.r, t, None, sdl2.SDL_Rect(int(x + (w - dw) / 2), int(y + (h - dh) / 2), dw, dh))

    def destroy(self):
        self.clear_text()
        for v in self.tex_cache.values():
            if v:
                sdl2.SDL_DestroyTexture(v[0])
        self.tex_cache.clear()
        for f in self.fonts.values():
            sdlttf.TTF_CloseFont(f)
        self.fonts.clear()


def mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def ago_text(ts, now=None):
    secs = (now if now is not None else time.time()) - ts
    if secs < 120:
        return "hace un momento"
    if secs < 3600:
        return "hace %d min" % (secs // 60)
    if secs < 86400:
        return "hace %d h" % (secs // 3600)
    d = int(secs // 86400)
    return "hace 1 día" if d == 1 else "hace %d días" % d


def sane_state(st):
    """state.json as the hub expects it, whatever a power cut or a hand edit left in it."""
    out = {}
    for k in ("last_played", "play_time"):
        v = st.get(k)
        if isinstance(v, dict):
            out[k] = {p: int(t) for p, t in v.items() if isinstance(p, str) and isinstance(t, (int, float))}
    v = st.get("ds_emulator")
    if isinstance(v, dict):
        out["ds_emulator"] = {p: e for p, e in v.items() if isinstance(p, str) and e in library.DS_EMULATORS}
    for k in ("favorites", "hidden"):
        v = st.get(k)
        if isinstance(v, list):
            out[k] = [p for p in v if isinstance(p, str)]
    for k in ("tab", "order", "show_hidden", "last_path", "sfx", "music"):
        if isinstance(st.get(k), str):
            out[k] = st[k]
    run = st.get("running")
    if isinstance(run, dict) and isinstance(run.get("path"), str) and isinstance(run.get("start"), (int, float)):
        out["running"] = run
    if st.get("preset_applied"):
        out["preset_applied"] = 1
    return out


class Hub:
    def __init__(self):
        self.state = sane_state(library.load_state(STATE_FILE))
        had_session = "running" in self.state
        library.finish_session(self.state, ENDED_FILE)
        self.tab = self.state.get("tab", "ds")
        if self.tab not in TABS:
            self.tab = "ds"
        self.sel = {t: 0 for t in TABS}
        self.top = {t: 0 for t in TABS}
        self.screen = "list"           # list | settings | confirm | menu | backups | restore | battery | resume
        self.resume_sel = 0
        self.set_sel = 0
        self.set_top = 0
        self.exit_sel = 0
        self.cue = None                # the menu sound the last button asks for
        self.menu_sel = 0
        self.menu_game = None
        self.backups = []
        self.bk_sel = 0
        self.pending = None
        self.launching = None
        self.toast, self.toast_until = "", 0
        self.letter, self.letter_until = "", 0
        self.pressed, self.seen, self.last_raw = set(), set(), ""
        self.games = {}
        self.all_games = []
        self.ds_cache = library.load_cache(CACHE_FILE)
        self.held = None
        self.next_repeat = 0
        self.battery = (None, False)
        self.battery_at = 0
        self.apply_preset_once()
        self.load_games()
        if had_session:
            self.save_state()
        self.select_path(self.state.get("last_path"))

    # ------------------------------------------------------------ data
    def order(self):
        return self.state.get("order", "recent")

    def load_games(self):
        ds = library.scan_ds(DS_DIR, DS_SAVES, self.ds_cache)
        library.save_cache(CACHE_FILE, self.ds_cache, {g.path for g in ds})
        gba = library.scan_gba(GBA_DIR)
        self.all_games = ds + gba
        hidden = set(self.state.get("hidden", []))
        show = self.state.get("show_hidden", "0") == "1"
        vis = [g for g in self.all_games if show or g.path not in hidden]
        o = self.order()
        self.games = {
            "ds": library.sort_games([g for g in vis if g.system == "ds"], self.state, o),
            "gba": library.sort_games([g for g in vis if g.system == "gba"], self.state, o),
        }

    def reload_keep(self):
        g = self.current()
        self.load_games()
        self.select_path(g.path if g else None)

    def select_path(self, path):
        for i, g in enumerate(self.games.get(self.tab, [])):
            if g.path == path:
                self.sel[self.tab] = i
        self.scroll_into_view()

    def apply_preset_once(self):
        if self.state.get("preset_applied"):
            return
        if os.path.isdir(FULLDEX_DIR):
            try:
                library.update_kv_cfg(FULLDEX_CFG, R36S_PRESET)
                self.state["preset_applied"] = 1
                self.save_state()
            except OSError as e:
                print("[hub] preset: %s" % e, flush=True)

    def save_state(self):
        try:
            library.save_state(STATE_FILE, self.state)
        except OSError as e:
            print("[hub] state: %s" % e, flush=True)

    def setting_value(self, s):
        if s["where"] == "action":
            return ""
        if s["where"] == "state":
            return self.state.get(s["key"], s["default"])
        if s["where"] == "boot":
            return "1" if library.boot_enabled(SYSTEM_CFG, PORT_SH) else "0"
        return library.read_kv_cfg(FULLDEX_CFG).get(s["key"], s["default"])

    def change_setting(self, s, step):
        values = [v for v, _ in s["choices"]]
        cur = self.setting_value(s)
        i = values.index(cur) if cur in values else 0
        new = values[(i + step) % len(values)]
        if s["where"] == "boot":
            try:
                library.set_boot(SYSTEM_CFG, PORT_SH, new == "1")
            except OSError:
                self.flash("No encontré la configuración de ArchR")
                return
            self.flash("Al encender: PokéHub ✓" if new == "1" else "Al encender: EmulationStation ✓")
            return
        if s["where"] == "state" and s.get("reload") is False:
            self.state[s["key"]] = new
            self.save_state()
        elif s["where"] == "state":
            self.state[s["key"]] = new
            self.save_state()
            keep = self.current().path if self.current() else None
            self.load_games()
            for t in TABS:
                self.sel[t] = 0
                self.top[t] = 0
            self.select_path(keep)
        else:
            try:
                library.update_kv_cfg(FULLDEX_CFG, {s["key"]: new})
            except OSError as e:
                self.flash("No se pudo guardar: %s" % e.strerror)
                return
        self.flash("Guardado ✓")

    def flash(self, msg, secs=1.8):
        self.toast, self.toast_until = msg, time.time() + secs

    def current(self):
        lst = self.games.get(self.tab, [])
        if not lst:
            return None
        return lst[max(0, min(self.sel[self.tab], len(lst) - 1))]

    def last_game(self):
        last = self.state.get("last_path")
        return next((g for g in self.all_games if g.path == last), None)

    def scroll_into_view(self):
        t = self.tab
        n = len(self.games.get(t, []))
        self.sel[t] = max(0, min(self.sel[t], n - 1)) if n else 0
        if self.sel[t] < self.top[t]:
            self.top[t] = self.sel[t]
        if self.sel[t] >= self.top[t] + ROWS:
            self.top[t] = self.sel[t] - ROWS + 1
        self.top[t] = max(0, min(self.top[t], max(0, n - ROWS)))

    def ds_emulator(self, g):
        return self.state.get("ds_emulator", {}).get(g.path, "fulldex") if g.system == "ds" else None

    def launch_command(self, g):
        if g.system == "ds":
            if self.ds_emulator(g) == "drastic":
                return library.drastic_command(g.path)
            return library.ds_command(FULLDEX_DIR, g.path)
        return library.gba_command(g.path)

    def emu_label(self, g):
        if g.system == "ds":
            return "DraStic" if self.ds_emulator(g) == "drastic" else "FullDex"
        return "mGBA"

    def save_paths(self, g):
        if g.system == "ds":
            if self.ds_emulator(g) == "drastic":
                return library.drastic_save_paths(g.path, NDS_DIR)
            return library.ds_save_paths(DS_SAVES, g.path, g.code, g.hack)
        return library.gba_save_paths(g.path)

    def states_dir(self, g):
        return DS_STATES if g.system == "ds" else GBA_STATES

    def auto_states(self, g):
        if self.ds_emulator(g) == "drastic":
            return []                  # DraStic loads no state by itself
        return library.auto_state_files(g.system, g.path, self.states_dir(g), g.code, g.hack)

    def resume_items(self):
        return [("continue", "Continuar donde quedé"), ("menu", "Menú del juego")]

    def backup_list(self, g):
        return library.list_backups(BACKUPS, library.game_key(g.path))

    def is_fav(self, g):
        return g.path in self.state.get("favorites", [])

    def is_hidden(self, g):
        return g.path in self.state.get("hidden", [])

    def toggle_list(self, key, g):
        lst = self.state.setdefault(key, [])
        if g.path in lst:
            lst.remove(g.path)
            on = False
        else:
            lst.append(g.path)
            on = True
        self.save_state()
        return on

    # ------------------------------------------------------------ input
    def action(self, a):
        """Handles one button; returns None to keep going, or an exit code. Leaves the sound to play in cue."""
        before = (self.screen, self.tab, self.sel[self.tab], self.set_sel, self.menu_sel, self.bk_sel,
                  self.toast_until, self.exit_sel, self.resume_sel)
        code = getattr(self, "act_" + self.screen)(a)
        self.cue = self.pick_cue(before, code)
        return code

    def pick_cue(self, before, code):
        screen, tab, sel, set_sel, menu_sel, bk_sel, toast_until, exit_sel, resume_sel = before
        if code == EXIT_LAUNCH:
            return "launch"
        if code is not None:
            return "back"
        if self.screen != screen:
            return "open" if DEPTH.get(self.screen, 1) > DEPTH.get(screen, 1) else "back"
        if self.tab != tab:
            return "tab"
        if self.toast_until != toast_until:
            return "ok"
        if (self.sel[self.tab], self.set_sel, self.menu_sel, self.bk_sel, self.exit_sel, self.resume_sel) != \
                (sel, set_sel, menu_sel, bk_sel, exit_sel, resume_sel):
            return "move"
        return None

    def sound_settings(self):
        return self.state.get("sfx", "1") == "1", self.state.get("music", "1") == "1"

    def exit_items(self):
        return [("es", "Ir a EmulationStation"), ("off", "Apagar la consola"), ("cancel", "Cancelar")]

    def act_confirm(self, a):
        """The exit menu (B on the list)."""
        items = self.exit_items()
        if a == "up":
            self.exit_sel = (self.exit_sel - 1) % len(items)
        elif a == "down":
            self.exit_sel = (self.exit_sel + 1) % len(items)
        elif a in ("a", "start"):
            kind = items[self.exit_sel][0]
            if kind == "es":
                return 0
            self.screen = "poweroff" if kind == "off" else "list"
        elif a in ("b", "select"):
            self.screen = "list"
        return None

    def act_poweroff(self, a):
        if a in ("a", "start"):
            return EXIT_POWEROFF
        if a in ("b", "select"):
            self.screen = "confirm"
        return None

    def act_settings(self, a):
        if a == "up":
            self.set_sel = (self.set_sel - 1) % len(SETTINGS)
        elif a == "down":
            self.set_sel = (self.set_sel + 1) % len(SETTINGS)
        elif SETTINGS[self.set_sel]["where"] == "action":
            if a == "a":
                self.pressed, self.seen, self.last_raw = set(), set(), ""
                self.screen = "buttons"
            elif a in ("b", "y", "select"):
                self.screen = "list"
        elif a in ("left", "right", "a"):
            self.change_setting(SETTINGS[self.set_sel], -1 if a == "left" else 1)
        elif a in ("b", "y", "select"):
            self.screen = "list"
        self.set_top = max(min(self.set_top, self.set_sel), self.set_sel - SET_ROWS + 1)
        return None

    def act_buttons(self, a):
        """The button test reads every press itself (on_button); scripted steps just count as seen."""
        self.seen.add(a)
        return None

    def on_button(self, name, down, raw):
        """Every button press and release, before act_*: only the button test uses it. True = handled."""
        if self.screen != "buttons":
            return False
        self.last_raw = raw + (" → " + BUTTON_NAMES[name] if name in BUTTON_NAMES else " → (sin asignar)")
        if name:
            if down:
                self.pressed.add(name)
                self.seen.add(name)
            else:
                self.pressed.discard(name)
        if {"select", "start"} <= self.pressed:
            self.pressed.clear()
            self.screen = "settings"
        return True

    def act_list(self, a):
        lst = self.games.get(self.tab, [])
        if a == "up" and lst:
            self.sel[self.tab] = (self.sel[self.tab] - 1) % len(lst)
        elif a == "down" and lst:
            self.sel[self.tab] = (self.sel[self.tab] + 1) % len(lst)
        elif a == "left" and lst:
            self.sel[self.tab] = max(0, self.sel[self.tab] - ROWS)
        elif a == "right" and lst:
            self.sel[self.tab] = min(len(lst) - 1, self.sel[self.tab] + ROWS)
        elif a in ("l", "r"):
            self.tab = TABS[(TABS.index(self.tab) + (1 if a == "r" else -1)) % len(TABS)]
            self.state["tab"] = self.tab
        elif a in ("l2", "r2") and lst:
            self.sel[self.tab] = library.letter_jump(lst, self.sel[self.tab], 1 if a == "r2" else -1)
            self.letter, self.letter_until = library.initial(lst[self.sel[self.tab]].name), time.time() + 0.7
        elif a == "y":
            self.screen = "settings"
            self.set_sel = 0
        elif a == "x":
            g = self.current()
            if g:
                self.menu_game, self.menu_sel, self.screen = g, 0, "menu"
        elif a == "select":
            g = self.current()
            if g:
                on = self.toggle_list("favorites", g)
                self.reload_keep()
                self.flash("★ En favoritos" if on else "Quitado de favoritos")
        elif a == "b":
            self.screen, self.exit_sel = "confirm", 0
        elif a == "a":
            g = self.current()
            if g:
                return self.choose(g)
        elif a == "start":
            g = self.last_game() or self.current()
            if g:
                return self.choose(g)
        self.scroll_into_view()
        return None

    def menu_items(self, g):
        items = [("fav", "Favorito", "Sí" if self.is_fav(g) else "No")]
        n = len(self.backup_list(g))
        items.append(("backups", "Copias de la partida", "%d" % n if n else "Ninguna"))
        items.append(("backup_now", "Respaldar ahora", ""))
        items.append(("hide", "Ocultar juego", "Sí" if self.is_hidden(g) else "No"))
        if g.system == "ds":
            items.append(("emu", "Emulador", self.emu_label(g)))
        return items

    def act_menu(self, a):
        g = self.menu_game
        items = self.menu_items(g)
        if a == "up":
            self.menu_sel = (self.menu_sel - 1) % len(items)
            return None
        if a == "down":
            self.menu_sel = (self.menu_sel + 1) % len(items)
            return None
        if a in ("b", "x"):
            self.screen = "list"
            return None
        kind = items[min(self.menu_sel, len(items) - 1)][0]
        if a != "a":
            return None
        if kind == "fav":
            on = self.toggle_list("favorites", g)
            self.reload_keep()
            self.flash("★ En favoritos" if on else "Quitado de favoritos")
        elif kind == "backups":
            self.backups = self.backup_list(g)
            if self.backups:
                self.bk_sel, self.screen = 0, "backups"
            else:
                self.flash("Aún no hay copias: se hace una antes de cada partida")
        elif kind == "backup_now":
            files = self.save_paths(g)
            if not files:
                self.flash("Este juego aún no tiene partida")
                return None
            try:
                made = library.backup_saves(files, BACKUPS, library.game_key(g.path), KEEP_BACKUPS)
                self.flash("Copia guardada ✓" if made else "La última copia ya es igual")
            except OSError as e:
                self.flash("No se pudo copiar: %s" % e.strerror)
        elif kind == "emu":
            emus = self.state.setdefault("ds_emulator", {})
            new = "fulldex" if self.ds_emulator(g) == "drastic" else "drastic"
            if new == "fulldex":
                emus.pop(g.path, None)
            else:
                emus[g.path] = new
            self.save_state()
            self.flash("Abre con %s (cada emulador tiene su propia partida)" % self.emu_label(g), 2.8)
        elif kind == "hide":
            on = self.toggle_list("hidden", g)
            self.reload_keep()
            if on and self.state.get("show_hidden", "0") != "1":
                self.screen = "list"
                self.flash("Oculto. Se puede mostrar en Ajustes (Y)", 2.6)
            else:
                self.flash("Oculto" if on else "Ya no está oculto")
        return None

    def act_backups(self, a):
        if a == "up":
            self.bk_sel = (self.bk_sel - 1) % len(self.backups)
        elif a == "down":
            self.bk_sel = (self.bk_sel + 1) % len(self.backups)
        elif a == "a":
            self.screen = "restore"
        elif a in ("b", "x"):
            self.screen = "menu"
        return None

    def act_restore(self, a):
        if a == "a":
            g = self.menu_game
            folder, _ = self.backups[self.bk_sel]
            try:
                library.restore_backup(folder, BACKUPS, library.game_key(g.path), self.save_paths(g), KEEP_BACKUPS)
                self.flash("Partida restaurada ✓", 2.4)
            except OSError as e:
                self.flash("No se pudo restaurar: %s" % (e.strerror or e), 3)
            self.reload_keep()
            self.screen = "menu"
        elif a == "b":
            self.screen = "backups"
        return None

    def act_battery(self, a):
        if a in ("a", "start"):
            g, self.pending = self.pending, None
            self.screen = "list"
            return self.choose(g, confirmed=True) if g else None
        if a == "b":
            self.pending, self.screen = None, "list"
        return None

    def act_resume(self, a):
        """Continue from the emulator's auto-save, or start at the game's own menu (Continuar / Nueva partida)."""
        items = self.resume_items()
        if a == "up":
            self.resume_sel = (self.resume_sel - 1) % len(items)
        elif a == "down":
            self.resume_sel = (self.resume_sel + 1) % len(items)
        elif a in ("a", "start"):
            g, self.pending = self.pending, None
            self.screen = "list"
            return self.choose(g, confirmed=True, resume=items[self.resume_sel][0]) if g else None
        elif a == "b":
            self.pending, self.screen = None, "list"
        return None

    def choose(self, g, confirmed=False, resume=None):
        if self.ds_emulator(g) == "fulldex" and not os.path.exists(os.path.join(FULLDEX_DIR, "pokemon-ds-wide")):
            self.flash("Falta FullDex en roms/ports/fulldex", 3)
            return None
        if not confirmed:
            pct, charging = battery()
            if pct is not None and pct <= LOW_BATTERY and not charging:
                self.pending, self.screen = g, "battery"
                return None
        if resume is None and self.auto_states(g):
            self.pending, self.resume_sel, self.screen = g, 0, "resume"
            return None
        if resume == "menu":
            files = self.auto_states(g)
            try:
                library.set_aside(files, os.path.join(self.states_dir(g), ASIDE_DIR, library.game_key(g.path)))
                print("[hub] %s: auto-save apartado (%d archivos), abre en el menú del juego" % (g.name, len(files)),
                      flush=True)
            except OSError as e:
                print("[hub] no se pudo apartar el auto-save de %s: %s" % (g.name, e), flush=True)
                self.flash("No se pudo apartar el auto-save: %s" % (e.strerror or e), 3)
                return None
        try:
            library.backup_saves(self.save_paths(g), BACKUPS, library.game_key(g.path), KEEP_BACKUPS)
        except OSError as e:
            print("[hub] copia de %s: %s" % (g.name, e), flush=True)
        cmd = self.launch_command(g)
        now = int(time.time())
        self.state.setdefault("last_played", {})[g.path] = now
        self.state["last_path"] = g.path
        self.state["tab"] = self.tab
        self.state["running"] = {"path": g.path, "start": now}
        self.save_state()
        tmp = LAUNCH_FILE + ".tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(cmd, f)
            os.replace(tmp, LAUNCH_FILE)
        except OSError as e:
            print("[hub] no se pudo preparar %s: %s" % (g.name, e), flush=True)
            self.state.pop("running", None)
            self.flash("No se pudo abrir: %s" % (e.strerror or e), 3)
            return None
        self.launching = g
        print("[hub] lanzar %s: %s" % (g.name, cmd["argv"]), flush=True)
        return EXIT_LAUNCH

    # ------------------------------------------------------------ drawing
    def draw(self, gx):
        gx.fill(0, 0, W, H, BG)
        self.draw_header(gx)
        if self.screen == "settings":
            self.draw_settings(gx)
        elif self.screen == "buttons":
            self.draw_buttons(gx)
        else:
            self.draw_list(gx)
            self.draw_card(gx)
        self.draw_footer(gx)
        if self.screen == "list" and self.letter and time.time() < self.letter_until:
            cx, cy = LIST_X + LIST_W / 2, LIST_Y + ROWS * ROW_H / 2
            gx.rrect(cx - 44, cy - 44, 88, 88, 18, (0, 0, 0), 190)
            gx.text(self.letter, cx, cy - 30, 48, YELLOW, True, "center")
        if self.screen in ("menu", "backups", "restore"):
            self.draw_menu(gx)
        if self.screen in ("backups", "restore"):
            self.draw_backups(gx)
        if self.screen == "restore":
            when = time.strftime("%d/%m %H:%M", time.localtime(self.backups[self.bk_sel][1]))
            self.dialog(gx, "¿Restaurar la copia del %s?" % when,
                        ["Tu partida actual se guarda antes como copia."], "Restaurar", "Cancelar")
        if self.screen == "battery":
            pct = battery()[0]
            self.dialog(gx, "Batería baja (%s %%)" % (pct if pct is not None else "?"),
                        ["Conecta el cargador o guarda seguido:", "si se apaga, se pierde lo no guardado."],
                        "Jugar igual", "Volver")
        if self.screen == "resume" and self.pending:
            self.draw_resume(gx)
        if self.screen in ("confirm", "poweroff"):
            self.draw_exit(gx)
        if self.screen == "poweroff":
            self.dialog(gx, "¿Apagar la consola?", ["Se apaga en unos segundos."], "Apagar", "Cancelar")
        if self.toast and time.time() < self.toast_until:
            if self.screen == "settings":
                w = gx.text_w(self.toast, 14, True) + 28
                gx.rrect(W - 30 - w, 62, w, 28, 14, GOOD)
                gx.text(self.toast, W - 30 - w / 2, 67, 14, (16, 40, 24), True, "center")
            else:
                w = min(W - 40, gx.text_w(self.toast, 15, True) + 32)
                gx.rrect((W - w) / 2, H - 80, w, 34, 17, YELLOW)
                gx.text(self.toast, W / 2, H - 72, 15, (30, 30, 30), True, "center", maxw=w - 24)

    def draw_header(self, gx):
        gx.fill(0, 0, W, 44, PANEL)
        gx.fill(0, 44, W, 2, RED)
        gx.pokeball(26, 22, 14)
        gx.text("PokéHub", 48, 10, 20, TEXT, True)
        x = 162
        if self.screen in ("settings", "buttons"):
            gx.rrect(x, 8, 104, 28, 14, YELLOW)
            gx.text("Ajustes", x + 52, 13, 15, (30, 30, 30), True, "center")
        else:
            gx.text("L", x, 14, 13, DIM, True)
            x += 14
            for t in TABS:
                lab = "%s %d" % (TAB_LABEL[t], len(self.games.get(t, [])))
                w = gx.text_w(lab, 14, True) + 22
                active = self.tab == t
                gx.rrect(x, 9, w, 26, 13, TAB_COL[t] if active else PANEL2)
                gx.text(lab, x + w / 2, 14, 14, TEXT if active else DIM, True, "center")
                x += w + 6
            gx.text("R", x, 14, 13, DIM, True)
        # clock and battery
        now = time.time()
        if now - self.battery_at > 30:
            self.battery, self.battery_at = battery(), now
        rx = W - 12
        gx.text(time.strftime("%H:%M"), rx, 12, 17, TEXT, True, "right")
        rx -= 58
        pct, charging = self.battery
        if pct is not None:
            col = GOOD if pct > 30 else YELLOW if pct > LOW_BATTERY else RED
            gx.text("%d%%" % pct, rx, 13, 15, col if pct <= LOW_BATTERY else DIM, pct <= LOW_BATTERY, "right")
            bx = rx - gx.text_w("%d%%" % pct, 15, pct <= LOW_BATTERY) - 34
            gx.rrect(bx, 15, 26, 14, 3, DIM)
            gx.rrect(bx + 2, 17, 22, 10, 2, PANEL)
            gx.fill(bx + 26, 19, 3, 6, DIM)
            gx.rrect(bx + 3, 18, max(2, 20 * pct / 100), 8, 1, YELLOW if charging else col)

    def draw_list(self, gx):
        lst = self.games.get(self.tab, [])
        if not lst:
            gx.rrect(LIST_X, LIST_Y, LIST_W, ROWS * ROW_H + 30, 12, PANEL)
            where = {"ds": "roms/ports/fulldex/roms", "gba": "roms/gba"}[self.tab]
            gx.text("No hay juegos aquí todavía", LIST_X + LIST_W / 2, 190, 18, TEXT, True, "center")
            gx.text("Pon las ROMs en " + where, LIST_X + LIST_W / 2, 220, 15, DIM, False, "center")
            if self.state.get("hidden"):
                gx.text("(hay juegos ocultos: Ajustes)", LIST_X + LIST_W / 2, 246, 13, DIM, False, "center")
            return
        t = self.tab
        played = self.state.get("last_played", {})
        ptime = self.state.get("play_time", {})
        favs = set(self.state.get("favorites", []))
        hidden = set(self.state.get("hidden", []))
        for row in range(ROWS):
            i = self.top[t] + row
            if i >= len(lst):
                break
            g = lst[i]
            y = LIST_Y + row * ROW_H + 4
            sel = i == self.sel[t]
            if sel:
                gx.rrect(LIST_X, y - 2, LIST_W, ROW_H - 4, 10, PANEL2)
                gx.rrect(LIST_X, y - 2, 5, ROW_H - 4, 2, TAB_COL[t])
            px, py = LIST_X + 12, y + 3
            pic = gx.icon(g.path, g.icon) if g.icon else (gx.picture(g.image) if g.image else None)
            if pic:
                gx.blit_fit(pic, px, py, 38, 38)
            else:
                gx.rrect(px, py, 38, 38, 8, LINE)
                gx.pokeball(px + 19, py + 19, 13)
            tx = px + 50
            right = LIST_X + LIST_W - 10
            if g.path in favs:
                gx.text("★", right, y + 2, 17, YELLOW, True, "right")
                right -= 22
            name_col = TEXT if sel else (205, 213, 226)
            if g.path in hidden:
                name_col = DIM
            gx.text(g.name, tx, y + 3, 17, name_col, sel, maxw=right - tx)
            sub = when_text(played.get(g.path))
            if ptime.get(g.path):
                sub += " · " + library.duration_text(ptime[g.path])
            if g.path in hidden:
                sub = "Oculto · " + sub
            if g.has_save:
                gx.circle(tx + 4, y + 33, 4, GOOD)
                gx.text(sub, tx + 14, y + 25, 13, DIM, maxw=LIST_X + LIST_W - tx - 24)
            else:
                gx.text(sub, tx, y + 25, 13, DIM, maxw=LIST_X + LIST_W - tx - 10)
        n = len(lst)
        if n > ROWS:
            track_y, track_h = LIST_Y + 2, ROWS * ROW_H - 6
            gx.rrect(LIST_X + LIST_W + 2, track_y, 4, track_h, 2, PANEL2)
            bh = max(24, track_h * ROWS / n)
            by = track_y + (track_h - bh) * self.top[t] / max(1, n - ROWS)
            gx.rrect(LIST_X + LIST_W + 2, by, 4, bh, 2, DIM)
        gx.text("%d / %d" % (self.sel[t] + 1, n), LIST_X + LIST_W, LIST_Y + ROWS * ROW_H + 6, 13, DIM,
                align="right")

    def draw_card(self, gx):
        g = self.current()
        acc = gx.accent(g) if g else None
        gx.rrect(CARD_X, CARD_Y, CARD_W, CARD_H, 14, mix(PANEL, acc, 0.22) if acc else PANEL)
        if not g:
            return
        art_x, art_y, art_w, art_h = CARD_X + 14, CARD_Y + 14, CARD_W - 28, 160
        art_bg = (19, 27, 40)
        gx.rrect(art_x, art_y, art_w, art_h, 10, mix(art_bg, acc, 0.16) if acc else art_bg)
        if g.system == "ds":
            self.draw_ds_cover(gx, g, art_x, art_y, art_w, art_h)
        else:
            pic = gx.picture(g.image) if g.image else None
            if pic:
                gx.blit_fit(pic, art_x + 6, art_y + 6, art_w - 12, art_h - 12)
            else:
                gx.pokeball(art_x + art_w / 2, art_y + art_h / 2, 46)
        if self.is_fav(g):
            gx.text("★", art_x + art_w - 8, art_y + 6, 20, YELLOW, True, "right")
        y = art_y + art_h + 12
        for line in gx.wrap(g.name, 19, CARD_W - 28, True, 2):
            gx.text(line, CARD_X + 14, y, 19, TEXT, True)
            y += 25
        y += 4
        badge = SYS_NAME[g.system] + ("  ·  " + g.subtitle if g.subtitle else "")
        bw = gx.text_w(badge, 13, True) + 20
        gx.rrect(CARD_X + 14, y, bw, 24, 12, SYS_COL[g.system])
        gx.text(badge, CARD_X + 24, y + 4, 13, TEXT, True)
        y += 34
        if g.has_save:
            gx.circle(CARD_X + 20, y + 9, 5, GOOD)
            gx.text(library.saved_text(g.saved_at) or "Partida guardada", CARD_X + 32, y, 15, TEXT,
                    maxw=CARD_W - 46)
        else:
            gx.circle(CARD_X + 20, y + 9, 5, LINE)
            gx.text("Partida nueva", CARD_X + 32, y, 15, DIM)
        y += 24
        gx.text(when_text(self.state.get("last_played", {}).get(g.path)), CARD_X + 14, y, 14, DIM)
        y += 22
        pt = self.state.get("play_time", {}).get(g.path)
        if pt:
            gx.text("Tiempo jugado: " + library.duration_text(pt), CARD_X + 14, y, 14, DIM, maxw=CARD_W - 28)
            y += 22
        gx.text("Emulador: " + self.emu_label(g), CARD_X + 14, y, 14, DIM, maxw=CARD_W - 28)

    def draw_ds_cover(self, gx, g, x, y, w, h):
        """A box-art style cover for a DS game: its version colours, its name and its own icon."""
        cov = library.ds_cover(g.name, fallback=gx.accent(g) if g.icon else None)
        top = cov["top"] or (60, 80, 120)
        bottom = cov["bottom"] or (20, 28, 44)
        ink = (24, 26, 32) if cov["light"] else TEXT
        gx.rrect(x, y, w, h, 10, top, c2=bottom)
        gx.clip(x, y, w, h - 8)
        gx.circle(x + w - 34, y + h - 26, 74, (255, 255, 255), 26)          # a big faint ball behind
        gx.circle(x + w - 34, y + h - 26, 30, top, 60)
        gx.clip()
        gx.rrect(x, y, w, 22, 10, (0, 0, 0), 70)                             # the DS strip on top
        gx.fill(x, y + 12, w, 10, (0, 0, 0), 70)
        gx.text("NINTENDO DS", x + 10, y + 3, 12, (255, 255, 255), True)
        size, step, ic = 26, 31, 64
        lines = gx.wrap(cov["title"], size, w - 24, True, 2)
        if len(lines) > 1:                  # two lines: smaller, so the icon below stays clear
            size, step, ic = 22, 26, 52
            lines = gx.wrap(cov["title"], size, w - 24, True, 2)
        gx.text("Pokémon", x + 12, y + 30, 15, ink, True)
        ty = y + 49
        for line in lines:
            gx.text(line, x + 12, ty, size, ink, True)
            ty += step
        pic = gx.icon(g.path, g.icon) if g.icon else None
        if pic:
            gx.rrect(x + w - ic - 18, y + h - ic - 18, ic + 8, ic + 8, 10, (0, 0, 0), 60)
            gx.blit_fit(pic, x + w - ic - 14, y + h - ic - 14, ic, ic)

    def draw_settings(self, gx):
        gx.rrect(10, 52, W - 20, 386, 14, PANEL)
        gx.text("Ajustes", 30, 66, 20, TEXT, True)
        hint = "Vale desde el próximo encendido de la consola." if SETTINGS[self.set_sel]["where"] == "boot" \
            else "Los ajustes (DS) se guardan en FullDex y valen desde el próximo juego de DS."
        gx.text(hint, 30, 94, 13, DIM, maxw=W - 60)
        y = 122
        top = max(0, min(self.set_top, len(SETTINGS) - SET_ROWS))
        if len(SETTINGS) > SET_ROWS:
            track_h = SET_ROWS * 44 - 8
            bh = track_h * SET_ROWS / len(SETTINGS)
            gx.rrect(W - 16, y - 6, 4, track_h, 2, PANEL2)
            gx.rrect(W - 16, y - 6 + (track_h - bh) * top / (len(SETTINGS) - SET_ROWS), 4, bh, 2, DIM)
        for i, s in list(enumerate(SETTINGS))[top:top + SET_ROWS]:
            sel = i == self.set_sel
            if sel:
                gx.rrect(20, y - 6, W - 40, 40, 10, PANEL2)
                gx.rrect(20, y - 6, 5, 40, 2, YELLOW)
            gx.text(s["label"], 38, y + 4, 16, TEXT if sel else (205, 213, 226), sel)
            val = dict(s["choices"]).get(self.setting_value(s), self.setting_value(s))
            vx = W - 40
            col = YELLOW if sel else DIM
            if s["where"] == "action":
                gx.text("›", vx, y + 1, 20, col, True, "right")
                gx.text(val, vx - 22, y + 4, 16, col, sel, "right")
            else:
                gx.text("›", vx, y + 1, 20, col, True, "right")
                w = gx.text(val, vx - 22, y + 4, 16, col, sel, "right")
                gx.text("‹", vx - 30 - w, y + 1, 20, col, True, "right")
            y += 44

    def draw_buttons(self, gx):
        gx.rrect(10, 52, W - 20, 386, 14, PANEL)
        gx.text("Probar botones", 30, 64, 20, TEXT, True)
        gx.text("Pulsa cada botón: se enciende mientras lo mantienes y queda en verde.", 30, 92, 13, DIM)

        def key(name, x, y, w=44, h=34):
            on = name in self.pressed
            seen = name in self.seen
            gx.rrect(x, y, w, h, 10, YELLOW if on else (GOOD if seen else PANEL2))
            lab = BUTTON_NAMES[name]
            gx.text(lab, x + w / 2, y + h / 2 - 10, 15, (30, 30, 30) if (on or seen) else TEXT, True, "center")

        key("l2", 40, 124, 70)
        key("l", 40, 164, 70)
        key("r2", W - 110, 124, 70)
        key("r", W - 110, 164, 70)
        cx, cy = 150, 270                                 # d-pad
        key("up", cx - 22, cy - 62)
        key("down", cx - 22, cy + 28)
        key("left", cx - 70, cy - 17)
        key("right", cx + 26, cy - 17)
        cx = W - 150                                      # face buttons, R36S layout
        key("x", cx - 22, cy - 62)
        key("b", cx - 22, cy + 28)
        key("y", cx - 70, cy - 17)
        key("a", cx + 26, cy - 17)
        key("select", W / 2 - 104, 196, 96, 30)
        key("start", W / 2 + 8, 196, 96, 30)
        n = len(self.seen & set(BUTTON_NAMES))
        gx.text("%d de %d botones probados" % (n, len(BUTTON_NAMES)), W / 2, 350, 15,
                GOOD if n == len(BUTTON_NAMES) else DIM, True, "center")
        gx.text("Último: " + (self.last_raw or "—"), W / 2, 386, 14, DIM, False, "center", maxw=W - 60)
        gx.text("Si un botón no se enciende o enciende otro, envía el archivo pokehub.log", W / 2, 408, 13, DIM,
                False, "center")

    def draw_menu(self, gx):
        g = self.menu_game
        items = self.menu_items(g)
        gx.fill(0, 0, W, H, (0, 0, 0), 140)
        x, w = 110, 420
        h = 76 + len(items) * 42
        y0 = (H - h) / 2 - 10
        gx.rrect(x, y0, w, h, 16, PANEL2)
        gx.text(g.name, x + 22, y0 + 18, 18, TEXT, True, maxw=w - 44)
        y = y0 + 56
        active = self.screen == "menu"
        for i, (kind, label, value) in enumerate(items):
            sel = active and i == self.menu_sel
            if sel:
                gx.rrect(x + 10, y - 4, w - 20, 38, 9, LINE)
                gx.rrect(x + 10, y - 4, 4, 38, 2, YELLOW)
            gx.text(label, x + 26, y + 5, 16, TEXT if sel else (205, 213, 226), sel)
            col = YELLOW if sel else DIM
            if value:
                gx.text(value, x + w - 26, y + 5, 15, col, sel, "right")
            y += 42

    def draw_exit(self, gx):
        items = self.exit_items()
        gx.fill(0, 0, W, H, (0, 0, 0), 140)
        x, w = 150, 340
        h = 70 + len(items) * 44
        y0 = (H - h) / 2 - 10
        gx.rrect(x, y0, w, h, 16, PANEL2)
        gx.text("Salir", x + 22, y0 + 18, 18, TEXT, True)
        y = y0 + 54
        active = self.screen == "confirm"
        for i, (kind, label) in enumerate(items):
            sel = active and i == self.exit_sel
            if sel:
                gx.rrect(x + 10, y - 4, w - 20, 40, 9, LINE)
                gx.rrect(x + 10, y - 4, 4, 40, 2, YELLOW)
            if kind == "off":                                  # a small power symbol
                c = (255, 120, 100) if sel else (220, 110, 96)
                gx.circle(x + 36, y + 16, 9, c)
                gx.circle(x + 36, y + 16, 6, LINE if sel else PANEL2)
                gx.fill(x + 33, y + 3, 6, 10, LINE if sel else PANEL2)
                gx.fill(x + 35, y + 4, 2, 11, c)
            elif kind == "es":
                gx.rrect(x + 27, y + 8, 18, 14, 3, DIM if not sel else TEXT)
                gx.fill(x + 33, y + 22, 6, 3, DIM if not sel else TEXT)
            gx.text(label, x + 58, y + 6, 16, TEXT if sel else (205, 213, 226), sel)
            y += 44

    def draw_resume(self, gx):
        items = self.resume_items()
        gx.fill(0, 0, W, H, (0, 0, 0), 140)
        x, w = 130, 380
        h = 96 + len(items) * 44
        y0 = (H - h) / 2 - 10
        gx.rrect(x, y0, w, h, 16, PANEL2)
        gx.text(gx.fit(self.pending.name, 18, w - 44, True), x + 22, y0 + 16, 18, TEXT, True)
        gx.text("En el menú del juego puedes elegir Nueva partida", x + 22, y0 + 44, 12, DIM,
                maxw=w - 44)
        y = y0 + 74
        for i, (kind, label) in enumerate(items):
            sel = i == self.resume_sel
            if sel:
                gx.rrect(x + 10, y - 4, w - 20, 40, 9, LINE)
                gx.rrect(x + 10, y - 4, 4, 40, 2, YELLOW)
            gx.text(label, x + 30, y + 6, 16, TEXT if sel else (205, 213, 226), sel)
            y += 44

    def draw_backups(self, gx):
        g = self.menu_game
        gx.fill(0, 0, W, H, (0, 0, 0), 120)
        x, w = 90, 460
        h = 92 + len(self.backups) * 40
        y0 = (H - h) / 2 - 10
        gx.rrect(x, y0, w, h, 16, PANEL2)
        gx.text("Copias de la partida", x + 22, y0 + 16, 18, TEXT, True)
        gx.text("Se hace una antes de cada partida y quedan las %d últimas." % KEEP_BACKUPS, x + 22, y0 + 42, 13,
                DIM, maxw=w - 44)
        y = y0 + 72
        active = self.screen == "backups"
        for i, (folder, ts) in enumerate(self.backups):
            sel = active and i == self.bk_sel
            if sel:
                gx.rrect(x + 10, y - 4, w - 20, 36, 9, LINE)
                gx.rrect(x + 10, y - 4, 4, 36, 2, YELLOW)
            gx.text(time.strftime("%d/%m/%Y  %H:%M", time.localtime(ts)), x + 26, y + 4, 16,
                    TEXT if sel else (205, 213, 226), sel)
            gx.text(ago_text(ts), x + w - 26, y + 5, 14, YELLOW if sel else DIM, False, "right")
            y += 40

    def dialog(self, gx, title, lines, yes, no):
        gx.fill(0, 0, W, H, (0, 0, 0), 150)
        w = max(360, gx.text_w(title, 18, True) + 60)
        h = 110 + 22 * len(lines)
        x, y = (W - w) / 2, (H - h) / 2
        gx.rrect(x, y, w, h, 16, PANEL2)
        gx.text(title, W / 2, y + 24, 18, TEXT, True, "center")
        ly = y + 56
        for l in lines:
            gx.text(l, W / 2, ly, 14, DIM, False, "center")
            ly += 22
        bw = gx.text_w(yes, 14) + gx.text_w(no, 14) + 110
        bx = W / 2 - bw / 2
        bx = self.hint(gx, bx, y + h - 40, "A", yes, GOOD) + 30
        self.hint(gx, bx, y + h - 40, "B", no, RED)

    def hint(self, gx, x, y, btn, label, col=PANEL2):
        w = max(24, gx.text_w(btn, 13, True) + 14)
        gx.rrect(x, y, w, 24, 12, col)
        gx.text(btn, x + w / 2, y + 4, 13, TEXT, True, "center")
        return x + w + 7 + gx.text(label, x + w + 7, y + 3, 14, TEXT)

    def draw_footer(self, gx):
        gx.fill(0, H - 34, W, 34, PANEL)
        x = 12
        s = self.screen
        if s == "settings":
            if SETTINGS[self.set_sel]["where"] == "action":
                items = [("A", "Abrir"), ("B", "Volver")]
            else:
                items = [("◀▶", "Cambiar"), ("B", "Volver")]
        elif s == "buttons":
            items = [("SELECT + START", "Salir de la prueba")]
        elif s in ("menu", "confirm"):
            items = [("A", "Elegir"), ("B", "Volver")]
        elif s == "poweroff":
            items = [("A", "Apagar"), ("B", "Cancelar")]
        elif s == "backups":
            items = [("A", "Restaurar"), ("B", "Volver")]
        else:
            items = [("A", "Jugar"), ("X", "Opciones"), ("Y", "Ajustes")]
            if self.last_game():
                items.append(("START", "Continuar"))
            items.append(("B", "Salir"))
        for btn, label in items:
            col = RED if btn == "A" else PANEL2
            x = self.hint(gx, x, H - 29, btn, label, col) + 16

    def draw_launching(self, gx, g):
        gx.fill(0, 0, W, H, BG)
        gx.pokeball(W / 2, 190, 46)
        gx.text("Abriendo", W / 2, 260, 16, DIM, False, "center")
        gx.text(g.name, W / 2, 284, 22, TEXT, True, "center", maxw=W - 60)
        gx.text("Al salir del juego vuelves aquí", W / 2, 322, 14, DIM, False, "center")


def log(msg):
    print("[hub] " + msg, flush=True)


def guid_text(guid):
    buf = ctypes.create_string_buffer(33)
    sdl2.SDL_JoystickGetGUIDString(guid, buf, 33)
    return buf.value.decode()


def log_system(ren):
    v = sdl2.SDL_version()
    sdl2.SDL_GetVersion(ctypes.byref(v))
    drv = sdl2.SDL_GetCurrentVideoDriver()
    info = sdl2.SDL_RendererInfo()
    sdl2.SDL_GetRendererInfo(ren, ctypes.byref(info))
    flags = []
    if info.flags & sdl2.SDL_RENDERER_ACCELERATED:
        flags.append("gpu")
    if info.flags & sdl2.SDL_RENDERER_SOFTWARE:
        flags.append("software")
    if info.flags & sdl2.SDL_RENDERER_PRESENTVSYNC:
        flags.append("vsync")
    log("SDL %d.%d.%d (%s), video %s, renderer %s (%s), python %s" % (
        v.major, v.minor, v.patch, "PySDL2" if SDL_NOTE else "sdlmin", drv.decode() if drv else "?",
        info.name.decode(), ",".join(flags), sys.version.split()[0]))
    if SDL_NOTE:
        log(SDL_NOTE)
    n = sdl2.SDL_NumJoysticks()
    log("mandos: %d" % n)
    for i in range(n):
        name = sdl2.SDL_JoystickNameForIndex(i)
        log("  %d: %s, guid %s, %s" % (i, name.decode("utf-8", "replace") if name else "?",
                                       guid_text(sdl2.SDL_JoystickGetDeviceGUID(i)),
                                       "con mapa de SDL" if sdl2.SDL_IsGameController(i) else "sin mapa: botones crudos"))


def save_png(renderer, path):
    surf = sdl2.SDL_CreateRGBSurfaceWithFormat(0, W, H, 32, sdl2.SDL_PIXELFORMAT_ARGB8888)
    sdl2.SDL_RenderReadPixels(renderer, None, sdl2.SDL_PIXELFORMAT_ARGB8888, surf.contents.pixels, surf.contents.pitch)
    sdlimage.IMG_SavePNG(surf, path.encode())
    sdl2.SDL_FreeSurface(surf)


def open_pads():
    pads = []
    for i in range(sdl2.SDL_NumJoysticks()):
        if sdl2.SDL_IsGameController(i):
            c = sdl2.SDL_GameControllerOpen(i)
            if c:
                pads.append(("pad", c))
                continue
        j = sdl2.SDL_JoystickOpen(i)
        if j:
            pads.append(("joy", j))
    return pads


def read_buttons(ev, pads_state):
    """[(button name or None, down, what SDL said)] for one event. pads_state keeps axis/hat positions."""
    t = ev.type
    out = []
    if t in (sdl2.SDL_CONTROLLERBUTTONDOWN, sdl2.SDL_CONTROLLERBUTTONUP):
        b = ev.cbutton.button
        out.append((PAD_BUTTONS.get(b), t == sdl2.SDL_CONTROLLERBUTTONDOWN, "mando: botón %d" % b))
    elif t in (sdl2.SDL_JOYBUTTONDOWN, sdl2.SDL_JOYBUTTONUP):
        if not sdl2.SDL_IsGameController(ev.jbutton.which):
            b = ev.jbutton.button
            out.append((RAW_BUTTONS.get(b), t == sdl2.SDL_JOYBUTTONDOWN, "joystick: botón %d" % b))
    elif t == sdl2.SDL_JOYHATMOTION:
        if not sdl2.SDL_IsGameController(ev.jhat.which):
            old = pads_state.get(("hat", ev.jhat.hat), 0)
            new = ev.jhat.value
            pads_state[("hat", ev.jhat.hat)] = new
            for bit, name in HATS.items():
                if (new & bit) != (old & bit):
                    out.append((name, bool(new & bit), "joystick: cruceta %d = %d" % (ev.jhat.hat, new)))
    elif t == sdl2.SDL_CONTROLLERAXISMOTION:
        a, v = ev.caxis.axis, ev.caxis.value
        pairs = {sdl2.SDL_CONTROLLER_AXIS_LEFTY: ("up", "down"),
                 sdl2.SDL_CONTROLLER_AXIS_TRIGGERLEFT: (None, "l2"),
                 sdl2.SDL_CONTROLLER_AXIS_TRIGGERRIGHT: (None, "r2")}
        if a in pairs:
            neg, pos = pairs[a]
            old = pads_state.get(("axis", a), 0)
            new = -1 if v < -20000 else 1 if v > 20000 else 0 if -12000 < v < 12000 else old
            if new != old:
                pads_state[("axis", a)] = new
                desc = "mando: eje %d = %d" % (a, v)
                if old == -1 and neg:
                    out.append((neg, False, desc))
                if old == 1:
                    out.append((pos, False, desc))
                if new == -1 and neg:
                    out.append((neg, True, desc))
                if new == 1:
                    out.append((pos, True, desc))
    elif t in (sdl2.SDL_KEYDOWN, sdl2.SDL_KEYUP):
        if not (t == sdl2.SDL_KEYDOWN and ev.key.repeat):
            k = ev.key.keysym.sym
            out.append((KEYS.get(k), t == sdl2.SDL_KEYDOWN, "teclado: %s" % sdl2.SDL_GetKeyName(k).decode()))
    return out


def cfg_stamp():
    try:
        st = os.stat(SYSTEM_CFG)
        return st.st_mtime_ns, st.st_size
    except OSError:
        return None


def system_volume():
    """ArchR's volume (audio.volume in system.cfg, 0-100), or None if it can't be read."""
    v = library.read_kv_cfg(SYSTEM_CFG).get("audio.volume", "").strip()
    try:
        return int(float(v))
    except ValueError:
        return None


def start_hub():
    """Builds the Hub (reads the state and finds the games) in a thread, while SDL opens the window and the GPU:
    SDL's calls let Python run meanwhile, so the two waits overlap. .get() returns the Hub or raises its error."""
    box = {}

    def work():
        try:
            box["hub"] = Hub()
        except BaseException as e:           # re-raised in the main thread by get()
            box["error"] = e
        box["at"] = time.time()

    t = threading.Thread(target=work, name="hub-scan", daemon=True)
    t.start()

    class Pending:
        @staticmethod
        def get():
            t.join()
            if "error" in box:
                raise box["error"]
            return box["hub"], box["at"]
    return Pending


def start_times():
    """When PokeHub.sh started python (POKEHUB_T_SH, seconds), or None."""
    try:
        return float(os.environ.get("POKEHUB_T_SH", ""))
    except ValueError:
        return None


def run():
    marks = [("imports", T_IMPORTS)]
    pending = start_hub()
    sdl2.SDL_SetHint(b"SDL_RENDER_SCALE_QUALITY", b"1")
    if sdl2.SDL_Init(sdl2.SDL_INIT_VIDEO | sdl2.SDL_INIT_GAMECONTROLLER | sdl2.SDL_INIT_JOYSTICK) != 0:
        log("SDL_Init: %s" % sdl2.SDL_GetError().decode())
        return 1
    sdlttf.TTF_Init()
    sdlimage.IMG_Init(sdlimage.IMG_INIT_PNG | sdlimage.IMG_INIT_JPG)
    marks.append(("SDL", time.time()))
    shot_dir = os.environ.get("POKEHUB_SHOT")
    flags = sdl2.SDL_WINDOW_SHOWN
    if not shot_dir and not os.environ.get("POKEHUB_WINDOWED"):
        flags |= sdl2.SDL_WINDOW_FULLSCREEN_DESKTOP
    scale = max(1, int(os.environ.get("POKEHUB_SCALE", "1") or 1))   # laptop preview: a bigger window
    if scale > 1:
        flags |= sdl2.SDL_WINDOW_RESIZABLE
    win = sdl2.SDL_CreateWindow(b"PokeHub", sdl2.SDL_WINDOWPOS_CENTERED, sdl2.SDL_WINDOWPOS_CENTERED,
                                W * scale, H * scale, flags)
    if not win:
        log("window: %s" % sdl2.SDL_GetError().decode())
        return 1
    marks.append(("ventana", time.time()))
    ren = None
    if os.environ.get("POKEHUB_RENDER") != "software":   # PokeHub.sh's second try draws without the GPU
        ren = sdl2.SDL_CreateRenderer(win, -1, sdl2.SDL_RENDERER_ACCELERATED | sdl2.SDL_RENDERER_PRESENTVSYNC)
        if not ren:
            log("renderer GPU: %s; sigo por software" % sdl2.SDL_GetError().decode())
    if not ren:
        ren = sdl2.SDL_CreateRenderer(win, -1, sdl2.SDL_RENDERER_SOFTWARE)
    if not ren:
        log("renderer: %s" % sdl2.SDL_GetError().decode())
        return 1
    marks.append(("GPU", time.time()))
    log_system(ren)
    sdl2.SDL_RenderSetLogicalSize(ren, W, H)
    sdl2.SDL_SetRenderDrawBlendMode(ren, sdl2.SDL_BLENDMODE_BLEND)
    if not os.environ.get("POKEHUB_WINDOWED"):
        sdl2.SDL_ShowCursor(sdl2.SDL_DISABLE)
    gx = Gfx(ren)
    t_wait = time.time()
    hub, t_hub = pending.get()
    marks.append(("esperar juegos", time.time()))
    log("%d juegos de DS, %d de GBA" % (len(hub.games["ds"]), len(hub.games["gba"])))
    pads = open_pads()
    pads_state = {}
    code = None
    script_text = os.environ.get("POKEHUB_SCRIPT", "")
    script_file = os.environ.get("POKEHUB_SCRIPT_FILE")   # tests: one line of buttons per start of the hub
    if script_file:
        with open(script_file) as f:
            lines = f.read().splitlines()
        script_text = lines[0] if lines else ""
        with open(script_file, "w") as f:
            f.write("\n".join(lines[1:]))
    script = [s for s in script_text.split(",") if s]
    shot_n = 0
    ev = sdl2.SDL_Event()
    dirty = True
    last_clock = ""
    first_frame = True
    logged_buttons = 0
    snd = sound.Sound(log, sdl=None if SDL_NOTE else sdl2)
    vol_check, vol_seen = 0, None

    drawn_at = [0.0]

    def render():
        hub.draw(gx)
        drawn_at[0] = time.time()
        sdl2.SDL_RenderPresent(ren)

    while code is None:
        if shot_dir:
            render()
            save_png(ren, os.path.join(shot_dir, "%02d.png" % shot_n))
            shot_n += 1
            if not script:
                code = 0
                break
            step = script.pop(0)
            if step.startswith("+") or step.startswith("-"):      # a raw press/release, for the button test
                hub.on_button(step[1:], step[0] == "+", "guion: " + step[1:])
            else:
                code = hub.action(step)
            continue
        if dirty:
            render()
            dirty = False
            if first_frame:
                first_frame = False
                now = time.time()
                marks.append(("primer dibujo", drawn_at[0]))   # building the screen (text, covers)
                marks.append(("mostrar", now))                  # SDL_RenderPresent: the GPU puts it on screen
                log("primera pantalla a los %d ms" % ((now - T0) * 1000))
                log(phase_text(start_times(), marks, t_hub - t_wait))
                if not os.environ.get("POKEHUB_MUTE"):     # after the first screen: opening audio takes a moment
                    snd.open()
                    vol_seen = cfg_stamp()
                    snd.set_system_volume(system_volume())
                    snd.apply(*hub.sound_settings())
        timeout = 40 if hub.held else 500
        got = sdl2.SDL_WaitEventTimeout(ctypes.byref(ev), timeout)
        acts = []
        while got:
            t = ev.type
            if t == sdl2.SDL_QUIT:
                code = 0
            elif t == sdl2.SDL_CONTROLLERDEVICEADDED or t == sdl2.SDL_JOYDEVICEADDED:
                for kind, h in pads:
                    (sdl2.SDL_GameControllerClose if kind == "pad" else sdl2.SDL_JoystickClose)(h)
                pads = open_pads()
            elif t in (sdl2.SDL_WINDOWEVENT, sdl2.SDL_RENDER_TARGETS_RESET, sdl2.SDL_RENDER_DEVICE_RESET):
                dirty = True
            for name, down, raw in read_buttons(ev, pads_state):
                if logged_buttons < 300:
                    logged_buttons += 1
                    log("botón %s %s → %s" % (raw, "pulsado" if down else "soltado", name or "(sin asignar)"))
                if hub.on_button(name, down, raw):
                    dirty = True
                    hub.held = None
                    continue
                if not name:
                    continue
                if down:
                    acts.append(name)
                elif hub.held == name:
                    hub.held = None
            got = sdl2.SDL_PollEvent(ctypes.byref(ev))
        now = time.time()
        for a in acts:
            if a in REPEATING:
                hub.held, hub.next_repeat = a, now + 0.32
            code = hub.action(a)
            snd.play(hub.cue)
            snd.apply(*hub.sound_settings())
            dirty = True
            if code is not None:
                break
        if code is None and hub.held and not acts and now >= hub.next_repeat:
            code = hub.action(hub.held)
            snd.play(hub.cue)
            hub.next_repeat = now + 0.075
            dirty = True
        if snd.ok and now >= vol_check:          # the volume buttons write audio.volume to system.cfg
            vol_check = now + 0.5
            st = cfg_stamp()
            if st != vol_seen:
                vol_seen = st
                snd.set_system_volume(system_volume())
        clock = time.strftime("%H:%M")
        if clock != last_clock or (hub.toast and now < hub.toast_until + 0.6) or \
                (hub.letter and now < hub.letter_until + 0.6):
            last_clock = clock
            dirty = True

    if code == EXIT_POWEROFF:
        gx.fill(0, 0, W, H, BG)
        gx.pokeball(W / 2, H / 2 - 30, 34)
        gx.text("Apagando…", W / 2, H / 2 + 22, 20, TEXT, True, "center")
        sdl2.SDL_RenderPresent(ren)
        if shot_dir:
            save_png(ren, os.path.join(shot_dir, "%02d.png" % shot_n))
        log("apagar la consola")
    if code == EXIT_LAUNCH:
        g = getattr(hub, "launching", None)
        if g:
            hub.draw_launching(gx, g)
            sdl2.SDL_RenderPresent(ren)
            if shot_dir:
                save_png(ren, os.path.join(shot_dir, "%02d.png" % shot_n))
    hub.save_state()
    if code == EXIT_LAUNCH:                 # let the "launch" sound finish
        end = time.time() + 0.6
        while snd.busy() and time.time() < end:
            sdl2.SDL_Delay(20)
    snd.close(fade_ms=150 if code == EXIT_LAUNCH else 0)
    # Everything goes before the game starts: the window, the textures, SDL itself.
    gx.destroy()
    for kind, h in pads:
        (sdl2.SDL_GameControllerClose if kind == "pad" else sdl2.SDL_JoystickClose)(h)
    sdl2.SDL_DestroyRenderer(ren)
    sdl2.SDL_DestroyWindow(win)
    sdlimage.IMG_Quit()
    sdlttf.TTF_Quit()
    sdl2.SDL_Quit()
    return code


def phase_text(t_sh, marks, scan_left):
    """One log line with how long each step of the start took, to find what makes it slow on the console."""
    parts = []
    if t_sh is not None:
        parts.append("python %d" % round((T0 - t_sh) * 1000))
    prev = T0
    for name, t in marks:
        parts.append("%s %d" % (name, round((t - prev) * 1000)))
        prev = t
    total = round((prev - (t_sh if t_sh is not None else T0)) * 1000)
    note = "los juegos estaban listos antes" if scan_left <= 0 else "los juegos tardaron %d más" % round(scan_left * 1000)
    return "arranque (ms): %s; total %d (%s)" % (", ".join(parts), total, note)


def main():
    try:
        return run()
    except Exception:          # the traceback goes to pokehub.log; PokeHub.sh then tries without the GPU
        log("error:\n" + traceback.format_exc())
        return 1


if __name__ == "__main__":
    sys.exit(main())
