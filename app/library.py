"""PokéHub library: finds the GBA and DS games, reads what each one shows, builds the launch commands.

No SDL here: everything is plain Python so it can be tested anywhere.
"""
import binascii
import colorsys
import datetime
import json
import os
import re
import struct
import time
import unicodedata

# xml.etree and shutil load where they are used: at start they cost time on the R36S and are only needed by the
# game scan (which runs in its own thread) and by save backups.

DS_LANG_SPANISH = 5
GBA_EXTS = (".gba",)
DS_EXTS = (".nds",)
R36S_PAD_GUID = "19003982010000008811000088010000"


class Game:
    __slots__ = ("system", "path", "name", "image", "icon", "code", "has_save", "subtitle", "hack", "saved_at")

    def __init__(self, system, path, name, image=None, icon=None, code="", has_save=False, subtitle="",
                 hack=False, saved_at=None):
        self.system = system      # "ds" or "gba"
        self.path = path          # absolute ROM path
        self.name = name          # what the list shows
        self.image = image        # cover file (GBA) or None
        self.icon = icon          # 32x32 RGBA bytes (DS banner icon) or None
        self.code = code          # 4-letter game code (DS)
        self.has_save = has_save
        self.subtitle = subtitle
        self.hack = hack          # a fan-made game
        self.saved_at = saved_at  # time of the newest save file, or None

    def __repr__(self):
        return "Game(%r, %r)" % (self.system, self.name)


# ---------------------------------------------------------------- DS

def _bgr555_to_rgb(v):
    r = (v & 0x1F) * 255 // 31
    g = ((v >> 5) & 0x1F) * 255 // 31
    b = ((v >> 10) & 0x1F) * 255 // 31
    return r, g, b


def parse_nds(path):
    """Code, Spanish banner title and 32x32 RGBA icon of a DS ROM; None if it can't be read."""
    try:
        with open(path, "rb") as f:
            head = f.read(0x200)
            if len(head) < 0x6C:
                return None
            code = head[12:16].decode("ascii", "replace")
            banner_off = struct.unpack_from("<I", head, 0x68)[0]
            if banner_off == 0:
                return None
            f.seek(banner_off)
            banner = f.read(0x840)
    except OSError:
        return None
    if len(banner) < 0x840 or not re.fullmatch(r"[A-Z0-9]{4}", code):
        return None
    # icon: 4x4 tiles of 8x8 pixels, 4 bits per pixel, palette of 16 BGR555 colours (0 = transparent)
    pal = []
    for i in range(16):
        r, g, b = _bgr555_to_rgb(struct.unpack_from("<H", banner, 0x220 + 2 * i)[0])
        pal.append(bytes((r, g, b, 0 if i == 0 else 255)))
    bitmap = bytes(banner[0x20:0x220])
    idx = bytearray(1024)                      # palette index of each pixel, in the ROM's tile order
    idx[0::2] = bitmap.translate(_LOW_NIBBLE)
    idx[1::2] = bitmap.translate(_HIGH_NIBBLE)
    icon = b"".join([pal[idx[q]] for q in _ICON_ORDER])
    raw = banner[0x240 + DS_LANG_SPANISH * 0x100:0x240 + (DS_LANG_SPANISH + 1) * 0x100]
    text = raw.decode("utf-16-le", "replace").split("\0", 1)[0]
    lines = [l.strip() for l in text.split("\n") if l.strip()]
    if not lines:
        return None
    # The banner's first line is the title; a three-line banner has "Pokémon" / "Edición X" / maker.
    title = " ".join(lines[:-1]) if len(lines) >= 3 else lines[0]
    return {"code": code, "title": title, "lines": lines, "icon": icon}


def _icon_order():
    """For each pixel of the 32x32 icon, left to right and top to bottom, its place in the tile order."""
    order = [0] * 1024
    for tile in range(16):
        tx, ty = (tile % 4) * 8, (tile // 4) * 8
        for p in range(64):
            order[(ty + p // 8) * 32 + tx + p % 8] = tile * 64 + p
    return order


_ICON_ORDER = _icon_order()
_LOW_NIBBLE = bytes(i & 0xF for i in range(256))
_HIGH_NIBBLE = bytes(i >> 4 for i in range(256))


def _file_key(path):
    try:
        st = os.stat(path)
    except OSError:
        return None
    return [st.st_size, st.st_mtime_ns]


def parse_nds_cached(path, cache):
    """parse_nds, kept in `cache` (a dict saved between starts) while the file's size and time stay the same."""
    if cache is None:
        return parse_nds(path)
    key = _file_key(path)
    hit = cache.get(path)
    if key and hit and hit.get("key") == key:
        info = hit.get("info")
        if not info:
            return None
        try:
            return dict(info, icon=binascii.a2b_base64(info["icon"]))
        except (KeyError, TypeError, ValueError):
            pass
    info = parse_nds(path)
    cache[path] = {"key": key, "info": dict(info, icon=binascii.b2a_base64(info["icon"], newline=False).decode()) if info else None}
    cache["_changed"] = True
    return info


def load_cache(path):
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict) and data.get("version") == CACHE_VERSION:
            return data.get("roms", {})
    except (OSError, ValueError):
        pass
    return {}


def save_cache(path, cache, keep):
    """Writes the cache if something changed, with only the ROMs in `keep` (the ones that still exist)."""
    if not cache.pop("_changed", False) and set(cache) <= set(keep):
        return
    roms = {k: v for k, v in cache.items() if k in keep}
    try:
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"version": CACHE_VERSION, "roms": roms}, f)
        os.replace(tmp, path)
    except OSError:
        pass


CACHE_VERSION = 1


def _norm(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    return re.findall(r"[a-z0-9]+", s)


def plain_name(fname):
    """The file name without extension and (region)/[tag] parts, as EmulationStation shows it."""
    base = os.path.splitext(os.path.basename(fname))[0]
    base = re.sub(r"\s*[\(\[][^\)\]]*[\)\]]", "", base)
    return base.strip(" -_") or os.path.splitext(os.path.basename(fname))[0]


def clean_filename(fname):
    base = os.path.splitext(os.path.basename(fname))[0]
    base = re.sub(r"\s*[\(\[][^\)\]]*[\)\]]", "", base)       # (EUR) [HACK] ...
    base = re.sub(r"^\s*pok[eé]mon\s*-?\s*", "", base, flags=re.I)
    return base.strip(" -_") or os.path.splitext(os.path.basename(fname))[0]


def ds_display_name(fname, banner_title):
    """The banner's Spanish title, unless the file name says it is something else (a hack keeps its base's banner)."""
    cleaned = clean_filename(fname)
    words = [w for w in _norm(cleaned) if w not in ("pokemon", "edicion", "version")]
    title_words = set(_norm(banner_title or ""))
    if banner_title and words and all(w in title_words for w in words):
        return banner_title
    return pretty_name(plain_name(fname))


# FullDex's own save names (launcher.h KnownGames), for the games it knows by code.
KNOWN_DS_SAVES = {
    "IRBO": "black.sav", "IRBS": "black-es.sav", "IRBF": "black-fr.sav",
    "IRAO": "white.sav", "IRAS": "white-es.sav", "IRAF": "white-fr.sav",
    "IREO": "black2.sav", "IRES": "black2-es.sav", "IREF": "black2-fr.sav",
    "IRDO": "white2.sav", "IRDS": "white2-es.sav", "IRDF": "white2-fr.sav",
    "IPKE": "heartgold.sav", "IPKF": "heartgold-fr.sav", "IPKS": "heartgold-es.sav", "IPKI": "heartgold-it.sav",
    "IPGE": "soulsilver.sav", "IPGF": "soulsilver-fr.sav", "IPGS": "soulsilver-es.sav",
    "CPUE": "platinum.sav", "CPUS": "platinum-es.sav", "CPUF": "platinum-fr.sav",
    "ADAE": "diamond.sav", "ADAS": "diamond-es.sav", "ADAD": "diamond-de.sav", "ADAI": "diamond-it.sav",
    "APAE": "pearl.sav", "APAS": "pearl-es.sav", "APAF": "pearl-fr.sav", "APAD": "pearl-de.sav",
}


def hack_save_name(rom):
    """FullDex's save name for a hack or an unknown ROM (launcher.h HackSave)."""
    stem = os.path.splitext(os.path.basename(rom))[0].lower()
    k = "".join(c if c.isascii() and c.isalnum() else "-" for c in stem)
    while "--" in k:
        k = k.replace("--", "-")
    k = k.strip("-")
    return "hack-%s.sav" % (k or "game")


def ds_save_paths(saves_dir, rom, code, is_hack):
    """The save files FullDex has for this ROM (those that exist)."""
    names = [hack_save_name(rom)]
    if not is_hack and code in KNOWN_DS_SAVES:
        names.append(KNOWN_DS_SAVES[code])
    names.append(os.path.splitext(os.path.basename(rom))[0] + ".sav")
    return [os.path.join(saves_dir, n) for n in names if os.path.isfile(os.path.join(saves_dir, n))]


def auto_state_files(system, rom, states_dir, code="", is_hack=True):
    """The emulator's auto-save state for this game: what it loads on start to continue where it was left.
    FullDex names it after the save (<save>.state.auto-<crc>-<size>, plus .save/.previous), RetroArch after
    the ROM (<rom>.state.auto, plus .png)."""
    try:
        names = os.listdir(states_dir)
    except OSError:
        return []
    stem = os.path.splitext(os.path.basename(rom))[0]
    if system == "ds":
        saves = [hack_save_name(rom)]
        if not is_hack and code in KNOWN_DS_SAVES:
            saves.append(KNOWN_DS_SAVES[code])
        saves.append(stem + ".sav")
        prefixes = tuple(s + ".state.auto" for s in saves)
    else:
        prefixes = (stem + ".state.auto",)
    return sorted(os.path.join(states_dir, n) for n in names
                  if n.startswith(prefixes) and os.path.isfile(os.path.join(states_dir, n)))


def set_aside(files, folder):
    """Moves the files into folder, which keeps only the last set-aside (an earlier one there is removed).
    The emulator then finds no auto-save state and starts at the game's own title menu."""
    os.makedirs(folder, exist_ok=True)
    for n in os.listdir(folder):
        p = os.path.join(folder, n)
        if os.path.isfile(p):
            os.remove(p)
    moved = []
    for f in files:
        dest = os.path.join(folder, os.path.basename(f))
        os.replace(f, dest)
        moved.append(dest)
    return moved


def ds_has_save(saves_dir, rom, code, is_hack):
    return bool(ds_save_paths(saves_dir, rom, code, is_hack))


def scan_ds(folder, saves_dir=None, cache=None):
    if saves_dir is None:
        saves_dir = os.path.join(os.path.dirname(folder), "saves")
    games = []
    try:
        names = sorted(os.listdir(folder))
    except OSError:
        return games
    for n in names:
        if not n.lower().endswith(DS_EXTS):
            continue
        p = os.path.join(folder, n)
        info = parse_nds_cached(p, cache)
        title = info["title"] if info else None
        name = ds_display_name(n, title)
        code = info["code"] if info else ""
        is_hack = name != title
        is_hack = is_hack and bool(info)
        saves = ds_save_paths(saves_dir, p, code, is_hack)
        games.append(Game("ds", p, name, icon=info["icon"] if info else None, code=code,
                          has_save=bool(saves), subtitle="Hack" if is_hack else "", hack=is_hack,
                          saved_at=last_saved(saves)))
    return games


# ---------------------------------------------------------------- GBA

def parse_gamelist(path):
    """{file name: {"name", "image"}} from an EmulationStation gamelist.xml."""
    import xml.etree.ElementTree as ET
    out = {}
    try:
        root = ET.parse(path).getroot()
    except (OSError, ET.ParseError):
        return out
    base = os.path.dirname(path)
    for g in root.iter("game"):
        p = (g.findtext("path") or "").strip()
        if not p:
            continue
        fname = os.path.basename(p)
        img = (g.findtext("image") or g.findtext("thumbnail") or "").strip()
        out[fname] = {
            "name": (g.findtext("name") or "").strip() or plain_name(fname),
            "image": os.path.normpath(os.path.join(base, img)) if img else None,
        }
    return out


_ACCENTS = {"pokemon": "Pokémon", "edicion": "Edición", "rubi": "Rubí", "purpura": "Púrpura",
            "version": "Versión", "cristal": "Cristal"}


def pretty_name(name):
    """How a name is shown: the accents file names leave out (Pokemon Edicion Rubi -> Pokémon Edición Rubí)."""
    name = re.sub(r"^(pok[eé]mon)\s*-\s*", r"\1 ", name, flags=re.I)
    return re.sub(r"[A-Za-z]+", lambda m: _ACCENTS.get(m.group(0).lower(), m.group(0))
                  if m.group(0)[0].isupper() else m.group(0), name)


# The GBA games Nintendo released in Spanish (and their English names); anything else is a hack.
OFFICIAL_GBA = {"rubi", "zafiro", "esmeralda", "rojo fuego", "verde hoja", "pinball rubi zafiro",
                "mundo misterioso equipo de rescate rojo", "ruby", "sapphire", "emerald", "fire red", "firered",
                "leaf green", "leafgreen", "pinball ruby sapphire", "mystery dungeon red rescue team"}


def gba_is_hack(name):
    words = [w for w in _norm(name) if w not in ("pokemon", "edicion", "version")]
    return " ".join(words) not in OFFICIAL_GBA


def gba_save_paths(rom, names=None):
    """RetroArch keeps the save next to the ROM (savefiles_in_content_dir); Mednafen adds a hash to the name.
    `names` is the folder's listing when the caller already has it."""
    folder = os.path.dirname(rom)
    if names is None:
        try:
            names = os.listdir(folder)
        except OSError:
            names = []
    stem = os.path.basename(os.path.splitext(rom)[0])
    have = set(names)
    out = [os.path.join(folder, n) for n in (stem + ".srm", stem + ".sav") if n in have]
    prefix = stem + ".mednafen."
    out += [os.path.join(folder, f) for f in sorted(names) if f.startswith(prefix) and f.endswith(".sav")]
    return [p for p in out if os.path.isfile(p)]


def gba_has_save(rom):
    return bool(gba_save_paths(rom))


def scan_gba(folder):
    games = []
    gl = parse_gamelist(os.path.join(folder, "gamelist.xml"))
    pics = None                 # the images folder's listing, read the first time a cover is missing
    try:
        names = sorted(os.listdir(folder))
    except OSError:
        return games
    for n in names:
        if not n.lower().endswith(GBA_EXTS):
            continue
        p = os.path.join(folder, n)
        meta = gl.get(n, {})
        image = meta.get("image")
        if not image or not os.path.exists(image):
            image = None
            stem = os.path.splitext(n)[0]
            if pics is None:
                try:
                    pics = set(os.listdir(os.path.join(folder, "images")))
                except OSError:
                    pics = set()
            for cand in (stem + ".png", stem + ".jpg", stem + "-image.jpg", stem + "-image.png", stem + "-thumb.jpg"):
                if cand in pics:
                    image = os.path.join(folder, "images", cand)
                    break
        name = pretty_name(meta.get("name") or plain_name(n))
        hack = gba_is_hack(name)
        saves = gba_save_paths(p, names)
        games.append(Game("gba", p, name, image=image, has_save=bool(saves), subtitle="Hack" if hack else "",
                          hack=hack, saved_at=last_saved(saves)))
    return games


# ---------------------------------------------------------------- settings files

def read_kv_cfg(path):
    out = {}
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f:
                line = line.rstrip("\r\n").replace("\0", "")
                if "=" in line:
                    k, v = line.split("=", 1)
                    out[k] = v
    except OSError:
        pass
    return out


def update_kv_cfg(path, changes):
    """Set keys in a key=value file, keeping every other line and their order. A value of None removes the key."""
    lines = []
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            lines = [l.rstrip("\r\n").replace("\0", "") for l in f]
    except OSError:
        pass
    pending = dict(changes)
    for i, l in enumerate(lines):
        if "=" in l:
            k = l.split("=", 1)[0]
            if k in pending:
                v = pending.pop(k)
                lines[i] = "" if v is None else "%s=%s" % (k, v)
    for k, v in pending.items():
        if v is not None:
            lines.append("%s=%s" % (k, v))
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write("".join(l + "\n" for l in lines if l != ""))
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


# ---------------------------------------------------------------- save backups

def game_key(rom):
    """A folder name for a game's backups."""
    return hack_save_name(rom)[len("hack-"):-len(".sav")]


def list_backups(root, key):
    """This game's backups, newest first: [(folder, unix time)]."""
    folder = os.path.join(root, key)
    out = []
    try:
        names = os.listdir(folder)
    except OSError:
        return out
    for n in names:
        m = re.fullmatch(r"(\d{8}-\d{6})(-\d+)?", n)
        p = os.path.join(folder, n)
        if m and os.path.isfile(os.path.join(p, "manifest.json")):
            try:
                ts = time.mktime(time.strptime(m.group(1), "%Y%m%d-%H%M%S"))
            except ValueError:
                continue
            out.append((p, ts))
    out.sort(key=lambda x: os.path.basename(x[0]), reverse=True)
    return out


def _manifest(folder):
    try:
        with open(os.path.join(folder, "manifest.json"), encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _same_as(folder, files):
    man = _manifest(folder)
    if sorted(man.values()) != sorted(files):
        return False
    for stored, orig in man.items():
        try:
            with open(os.path.join(folder, stored), "rb") as a, open(orig, "rb") as b:
                if a.read() != b.read():
                    return False
        except OSError:
            return False
    return True


def backup_saves(files, root, key, keep=5, now=None):
    """Copies the save files into root/key/<date>/, unless the newest backup already holds the same bytes.
    Keeps the newest `keep`. Returns the new folder, or None."""
    import shutil
    files = [f for f in files if os.path.isfile(f)]
    if not files:
        return None
    existing = list_backups(root, key)
    if existing and _same_as(existing[0][0], files):
        return None
    stamp = time.strftime("%Y%m%d-%H%M%S", time.localtime(now if now is not None else time.time()))
    dest = os.path.join(root, key, stamp)
    n = 2
    while os.path.exists(dest):
        dest = os.path.join(root, key, "%s-%d" % (stamp, n))
        n += 1
    tmp = dest + ".tmp"
    shutil.rmtree(tmp, ignore_errors=True)
    try:
        os.makedirs(tmp)
        man = {}
        for i, f in enumerate(files):
            stored = "%d-%s" % (i, os.path.basename(f))
            shutil.copy2(f, os.path.join(tmp, stored))
            man[stored] = f
        with open(os.path.join(tmp, "manifest.json"), "w", encoding="utf-8") as fh:
            json.dump(man, fh, ensure_ascii=False, indent=1)
        os.replace(tmp, dest)
    except OSError:
        shutil.rmtree(tmp, ignore_errors=True)   # a full card leaves no half copy behind
        raise
    for old, _ in list_backups(root, key)[keep:]:
        shutil.rmtree(old, ignore_errors=True)
    _sync()
    return dest


def restore_backup(folder, root, key, current_files, keep=5):
    """Puts a backup's files back where they were. The current save is backed up first, so this can be undone."""
    man = _manifest(folder)
    if not man:
        raise OSError("la copia está incompleta")
    data = {}
    for stored, orig in man.items():
        with open(os.path.join(folder, stored), "rb") as f:
            data[orig] = f.read()
    backup_saves(current_files, root, key, keep=keep)
    for orig, blob in data.items():
        os.makedirs(os.path.dirname(orig), exist_ok=True)
        tmp = orig + ".pokehub-tmp"
        with open(tmp, "wb") as f:
            f.write(blob)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, orig)
    _sync()


def _sync():
    try:
        os.sync()
    except (AttributeError, OSError):
        pass


# ---------------------------------------------------------------- play time

MAX_SESSION = 12 * 3600


def finish_session(state, ended_file):
    """Adds the last game's time: from when the hub opened it (state["running"]) to when PokeHub.sh saw it end
    (ended_file). With no end time (the console was turned off mid-game) the session is not counted."""
    run = state.pop("running", None)
    ended = None
    try:
        with open(ended_file) as f:
            ended = int(f.read().strip())
    except (OSError, ValueError):
        pass
    try:
        os.remove(ended_file)
    except OSError:
        pass
    if not isinstance(run, dict) or ended is None:
        return 0
    dur = ended - int(run.get("start", 0))
    if not 0 < dur <= MAX_SESSION:
        return 0
    pt = state.setdefault("play_time", {})
    pt[run.get("path", "")] = pt.get(run.get("path", ""), 0) + dur
    return dur


def duration_text(secs):
    mins = int(secs // 60)
    if mins < 1:
        return "menos de 1 min"
    h, m = divmod(mins, 60)
    if not h:
        return "%d min" % m
    return "%d h" % h if not m else "%d h %d min" % (h, m)


# ---------------------------------------------------------------- colours

def accent_color(data, w, h, pitch, samples=40):
    """The main colour of a picture (RGBA bytes): the hue with the most strong colour, or None if it is grey."""
    bins = [[0.0, 0.0, 0.0, 0.0] for _ in range(12)]
    sx, sy = max(1, w // samples), max(1, h // samples)
    total = 0
    for y in range(0, h, sy):
        row = y * pitch
        for x in range(0, w, sx):
            o = row + x * 4
            r, g, b, a = data[o], data[o + 1], data[o + 2], data[o + 3]
            if a < 128:
                continue
            total += 1
            hh, ss, vv = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
            if ss < 0.3 or vv < 0.25:
                continue
            wgt = ss * vv
            bn = bins[int(hh * 12) % 12]
            bn[0] += wgt
            bn[1] += r * wgt
            bn[2] += g * wgt
            bn[3] += b * wgt
    best = max(bins, key=lambda bn: bn[0])
    if not total or best[0] < 0.05 * total:
        return None
    return tuple(int(best[i] / best[0]) for i in (1, 2, 3))


# ---------------------------------------------------------------- launch commands

MEASURE_FLAG = "pokehub-medir"


def measure_args(fulldex_dir, rom, now=None):
    """With <fulldex>/pokehub-medir present: FullDex writes a per-frame timing CSV and a sampling profile
    (SSR_SAMPLE) to <fulldex>/medidas (SSR_TEST_ARGS is split on spaces, so the file name is a slug).
    Not SSR_EMU_PROF nor --log-sections: the first reads the clock some 45000 times a frame (+28% on a
    PC, more on the console) and the second writes a log line every frame; both slowed the game measured."""
    if not os.path.exists(os.path.join(fulldex_dir, MEASURE_FLAG)):
        return {}
    folder = os.path.join(fulldex_dir, "medidas")
    try:
        os.makedirs(folder, exist_ok=True)
    except OSError:
        return {}
    stem = unicodedata.normalize("NFKD", os.path.splitext(os.path.basename(rom))[0])
    slug = re.sub(r"[^a-z0-9]+", "-", stem.encode("ascii", "ignore").decode().lower()).strip("-") or "juego"
    stamp = (now or datetime.datetime.now()).strftime("%Y%m%d-%H%M%S")
    csv = os.path.join(folder, "%s-%s.csv" % (slug, stamp))
    return {"SSR_TEST_ARGS": "--timing %s" % csv, "SSR_SAMPLE": csv[:-len(".csv")] + ".muestras"}


def ds_command(fulldex_dir, rom, now=None):
    # FullDex's direct mode needs exactly "--rom <file>" (pc_launcher.cpp: argc == 3); it then quits with the game.
    env = {
        "SDL_VIDEODRIVER": "wayland",
        "SDL_RENDER_DRIVER": "opengles2",
        "XDG_RUNTIME_DIR": os.environ.get("XDG_RUNTIME_DIR", "/var/run/0-runtime-dir"),
        "WAYLAND_DISPLAY": os.environ.get("WAYLAND_DISPLAY", "wayland-1"),
        "SSR_PERF": "1",
    }
    env.update(measure_args(fulldex_dir, rom, now))
    # "kill": what ArchR's Select+Start hotkey closes while it runs (FullDex's game runs as the same program).
    return {"argv": ["./pokemon-ds-wide", "--rom", rom], "cwd": fulldex_dir, "env": env, "kill": "pokemon-ds-wide"}


# Every GBA game runs in mGBA (RetroArch): it keeps the clock hacks like Unbound need, and runs at full speed here.
GBA_EMULATOR, GBA_CORE = "retroarch", "mgba"


def gba_command(rom, emulator=GBA_EMULATOR, core=GBA_CORE, guid=R36S_PAD_GUID):
    return {"argv": ["/usr/bin/runemu.sh", rom, "-Pgba", "--core=%s" % core, "--emulator=%s" % emulator,
                     "--controllers=", "-p1index", "0", "-p1guid", guid], "cwd": "/", "env": {}}


# DraStic (ArchR's own DS emulator) through runemu.sh, like EmulationStation starts it. FullDex has no function
# data for HeartGold/SoulSilver, so their hacks (Sacred Gold) run slowly there; DraStic plays them at full speed.
DS_EMULATORS = ("fulldex", "drastic")


def drastic_command(rom, guid=R36S_PAD_GUID):
    return {"argv": ["/usr/bin/runemu.sh", rom, "-Pnds", "--core=drastic-sa", "--emulator=drastic",
                     "--controllers=", "-p1index", "0", "-p1guid", guid], "cwd": "/", "env": {}}


def drastic_save_paths(rom, nds_dir):
    """start_drastic.sh links DraStic's save folder to roms/nds: the save is <rom name>.dsv there."""
    p = os.path.join(nds_dir, os.path.splitext(os.path.basename(rom))[0] + ".dsv")
    return [p] if os.path.isfile(p) else []


# ---------------------------------------------------------------- state

def load_state(path):
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_state(path, state):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=1)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


_LEADING = ("pokemon", "edicion", "version")


def sort_name(name):
    """The name as it sorts and as L2/R2 jump: without "Pokémon", "Edición"... in front (Esmeralda under E)."""
    words = name.split()
    while len(words) > 1 and (_norm(words[0]) or [""])[0] in _LEADING:
        words = words[1:]
    words[0] = words[0].lstrip("-·:")
    return " ".join(w for w in words if w).lower() or name.lower()


def sort_games(games, state, order):
    """Favourites first, then by last played (recent), most played (time) or by name (az)."""
    played = state.get("last_played", {})
    ptime = state.get("play_time", {})
    favs = set(state.get("favorites", []))
    if order == "recent":
        return sorted(games, key=lambda g: (g.path not in favs, -played.get(g.path, 0), sort_name(g.name)))
    if order == "time":
        return sorted(games, key=lambda g: (g.path not in favs, -ptime.get(g.path, 0), -played.get(g.path, 0),
                                            sort_name(g.name)))
    return sorted(games, key=lambda g: (g.path not in favs, sort_name(g.name)))


def initial(name):
    c = sort_name(name)[:1]
    c = unicodedata.normalize("NFKD", c).encode("ascii", "ignore").decode().upper()
    return c if c.isalpha() else "#"


def letter_jump(games, i, step):
    """Index of the first game of the next (step 1) or previous (step -1) letter."""
    if not games:
        return 0
    i = max(0, min(i, len(games) - 1))
    cur = initial(games[i].name)
    if step > 0:
        for j in range(i + 1, len(games)):
            if initial(games[j].name) != cur:
                return j
        return i
    j = i
    while j > 0 and initial(games[j - 1].name) == cur:   # to the start of this letter first
        j -= 1
    if j != i:
        return j
    if j == 0:
        return 0
    prev = initial(games[j - 1].name)
    while j > 0 and initial(games[j - 1].name) == prev:
        j -= 1
    return j


# ---------------------------------------------------------------- when the game was saved

def last_saved(paths):
    """Modification time of the newest of these files, or None."""
    times = []
    for p in paths:
        try:
            times.append(os.path.getmtime(p))
        except OSError:
            pass
    return max(times) if times else None


def saved_text(ts, now=None):
    """ "Guardada hoy, 18:40", "ayer", "hace 3 días" or the date; None without a save."""
    if ts is None:
        return None
    now = time.time() if now is None else now
    if ts > now + 60:                     # the clock is behind the file: say nothing wrong
        return "Partida guardada"
    t, n = time.localtime(ts), time.localtime(now)
    days = (datetime.date(n.tm_year, n.tm_mon, n.tm_mday) - datetime.date(t.tm_year, t.tm_mon, t.tm_mday)).days
    if days == 0:
        return "Guardada hoy, " + time.strftime("%H:%M", t)
    if days == 1:
        return "Guardada ayer, " + time.strftime("%H:%M", t)
    if days < 7:
        return "Guardada hace %d días" % days
    return "Guardada el " + time.strftime("%d/%m/%Y", t)


# ---------------------------------------------------------------- start in PokéHub
# EmulationStation's "launch this game at startup": it runs global.bootgame.cmd before showing its menu, and
# shows the menu when that ends. The command is the one ES itself writes for a game of Ports.

BOOT_PATH_KEY, BOOT_CMD_KEY = "global.bootgame.path", "global.bootgame.cmd"


def boot_command(port_sh):
    """EmulationStation runs this at start. It has to go through runemu.sh: what runemu.sh sets up (GPU in
    performance mode, high priority, background services paused) is inherited by the DS games PokéHub opens.
    Skipping it (2026-12-24) left DS games slow and GBA games not opening."""
    return ('/usr/bin/runemu.sh %s -Pports --core=portmaster --emulator=portmaster '
            '--controllers="%%CONTROLLERSCONFIG%%"' % port_sh)


def boot_enabled(cfg, port_sh):
    return read_kv_cfg(cfg).get(BOOT_PATH_KEY) == port_sh


def set_boot(cfg, port_sh, on):
    """Turns starting in PokéHub on or off in ArchR's system.cfg and its .backup (ArchR puts the backup back when
    system.cfg looks damaged). Turning it off leaves another start-up game alone."""
    if not os.path.isfile(cfg):
        raise FileNotFoundError(2, "no existe", cfg)
    for p in (cfg, cfg + ".backup"):
        if not os.path.isfile(p):
            continue
        if on:
            update_kv_cfg(p, {BOOT_PATH_KEY: port_sh, BOOT_CMD_KEY: boot_command(port_sh)})
        elif read_kv_cfg(p).get(BOOT_PATH_KEY) == port_sh:
            update_kv_cfg(p, {BOOT_PATH_KEY: None, BOOT_CMD_KEY: None})


# ---------------------------------------------------------------- DS covers
# No DS box art on the card: the card draws one from the game's version name and colours.

DS_COVER_COLOURS = [              # (words in the name, top colour, bottom colour)
    (("renegade",), (176, 46, 52), (52, 14, 22)),
    (("sacred",), (226, 170, 52), (120, 62, 18)),
    (("blanca", "2"), (238, 240, 244), (232, 132, 64)),
    (("negra", "2"), (52, 58, 72), (28, 74, 150)),
    (("blanca",), (246, 246, 248), (172, 178, 192)),
    (("negra",), (58, 58, 64), (12, 12, 16)),
    (("platino",), (150, 150, 162), (74, 58, 40)),
    (("diamante",), (84, 128, 222), (26, 44, 112)),
    (("perla",), (238, 160, 198), (148, 70, 120)),
    (("heartgold",), (240, 196, 64), (164, 100, 18)),
    (("soulsilver",), (206, 214, 228), (96, 108, 136)),
]


def _light(c):
    return c is not None and (0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2]) > 150


def ds_cover(name, fallback=None):
    """Title ("Blanca 2"), top and bottom colours (None when unknown and no fallback) and whether it is light."""
    words = name.split()
    while len(words) > 1 and (_norm(words[0]) or [""])[0] in _LEADING:
        words = words[1:]
    title = " ".join(words)
    norm = _norm(name)
    top = bottom = None
    for keys, t, b in DS_COVER_COLOURS:
        if all(k in norm for k in keys):
            top, bottom = t, b
            break
    if top is None and fallback is not None:
        top = tuple(fallback)
        bottom = tuple(int(v * 0.35) for v in fallback)
    return {"title": title, "top": top, "bottom": bottom, "light": _light(top)}
