import datetime
import os
import struct
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))

import library  # noqa: E402


def make_nds(path, code=b"CPUS", title_es="Pokémon Platino\nNintendo", icon_index=1):
    """A minimal NDS file: header + banner with a 32x32 icon and a Spanish title."""
    banner_off = 0x1000
    data = bytearray(0x1000 + 0xA00)
    data[0:12] = b"POKEMON PL\0\0"
    data[12:16] = code
    struct.pack_into("<I", data, 0x68, banner_off)
    struct.pack_into("<H", data, banner_off, 1)  # banner version 1
    # icon: every pixel uses palette index `icon_index`
    byte = (icon_index & 0xF) | ((icon_index & 0xF) << 4)
    for i in range(512):
        data[banner_off + 0x20 + i] = byte
    # palette: index 1 = pure red (BGR555: R in low 5 bits)
    struct.pack_into("<H", data, banner_off + 0x220 + 2 * 1, 0x001F)
    titles = ["JP", "EN", "FR", "DE", "IT", title_es]
    for lang, t in enumerate(titles):
        raw = t.encode("utf-16-le")
        off = banner_off + 0x240 + lang * 0x100
        data[off:off + len(raw)] = raw
    with open(path, "wb") as f:
        f.write(data)


class NdsTests(unittest.TestCase):
    def test_reads_code_spanish_title_and_icon(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "x.nds")
            make_nds(p)
            info = library.parse_nds(p)
            self.assertEqual(info["code"], "CPUS")
            self.assertEqual(info["title"], "Pokémon Platino")
            self.assertEqual(len(info["icon"]), 32 * 32 * 4)
            # pixel (0,0) is opaque red in RGBA
            self.assertEqual(tuple(info["icon"][0:4]), (255, 0, 0, 255))

    def test_palette_index_zero_is_transparent(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "x.nds")
            make_nds(p, icon_index=0)
            info = library.parse_nds(p)
            self.assertEqual(info["icon"][3], 0)

    def test_broken_file_gives_none(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "x.nds")
            with open(p, "wb") as f:
                f.write(b"\0" * 100)
            self.assertIsNone(library.parse_nds(p))

    def test_real_platinum_if_present(self):
        p = os.environ.get("POKEHUB_REAL_PLATINUM", "")
        if not p or not os.path.exists(p):
            self.skipTest("POKEHUB_REAL_PLATINUM no apunta a una ROM de Platino")
        info = library.parse_nds(p)
        self.assertEqual(info["code"], "CPUS")
        self.assertIn("Platino", info["title"])


class DsSaveTests(unittest.TestCase):
    def test_hack_save_name_matches_fulldex(self):
        # launcher.h HackSave: lower-case stem, non-alphanumerics to "-", no doubles, no ends
        self.assertEqual(library.hack_save_name("/r/Pokemon - Renegade Platinum (ESP).nds"),
                         "hack-pokemon-renegade-platinum-esp.sav")

    def test_known_game_save(self):
        with tempfile.TemporaryDirectory() as d:
            open(os.path.join(d, "platinum-es.sav"), "wb").close()
            self.assertTrue(library.ds_has_save(d, "/r/Pokemon - Edicion Platino (EUR).nds", "CPUS", False))
            self.assertFalse(library.ds_has_save(d, "/r/Pokemon - Edicion Perla (EUR).nds", "APAS", False))

    def test_hack_uses_its_own_save_not_the_base_games(self):
        with tempfile.TemporaryDirectory() as d:
            open(os.path.join(d, "platinum.sav"), "wb").close()
            rom = "/r/Pokemon - Renegade Platinum (ESP).nds"
            self.assertFalse(library.ds_has_save(d, rom, "CPUE", True))
            open(os.path.join(d, "hack-pokemon-renegade-platinum-esp.sav"), "wb").close()
            self.assertTrue(library.ds_has_save(d, rom, "CPUE", True))

    def test_save_named_after_rom(self):
        with tempfile.TemporaryDirectory() as d:
            open(os.path.join(d, "Pokemon - Edicion Negra (EUR).sav"), "wb").close()
            self.assertTrue(library.ds_has_save(d, "/r/Pokemon - Edicion Negra (EUR).nds", "IRBS", False))


class GamelistTests(unittest.TestCase):
    XML = """<?xml version="1.0"?>
<gameList>
\t<game>
\t\t<path>./Pokemon - Unbound.gba</path>
\t\t<name>Pokemon Unbound</name>
\t\t<image>./images/Pokemon - Unbound-image.jpg</image>
\t</game>
\t<game>
\t\t<path>./Pokemon Pinball Rubi &amp; Zafiro.gba</path>
\t\t<name>Pokemon Pinball Rubi &amp; Zafiro</name>
\t</game>
</gameList>
"""

    def test_parses_names_and_images(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "gamelist.xml")
            with open(p, "w", encoding="utf-8") as f:
                f.write(self.XML)
            gl = library.parse_gamelist(p)
            self.assertEqual(gl["Pokemon - Unbound.gba"]["name"], "Pokemon Unbound")
            self.assertEqual(gl["Pokemon - Unbound.gba"]["image"],
                             os.path.join(d, "images", "Pokemon - Unbound-image.jpg"))
            self.assertEqual(gl["Pokemon Pinball Rubi & Zafiro.gba"]["name"], "Pokemon Pinball Rubi & Zafiro")
            self.assertIsNone(gl["Pokemon Pinball Rubi & Zafiro.gba"]["image"])

    def test_missing_gamelist_is_empty(self):
        self.assertEqual(library.parse_gamelist("/nonexistent/gamelist.xml"), {})


class PrettyNameTests(unittest.TestCase):
    def test_accents_and_dash(self):
        self.assertEqual(library.pretty_name("Pokemon Edicion Rubi"), "Pokémon Edición Rubí")
        self.assertEqual(library.pretty_name("Pokemon - Radical Red 4.1"), "Pokémon Radical Red 4.1")
        self.assertEqual(library.pretty_name("Pokemon Brillo Purpura"), "Pokémon Brillo Púrpura")

    def test_leaves_other_words(self):
        self.assertEqual(library.pretty_name("Pokemon Rubies Unbound"), "Pokémon Rubies Unbound")


class GbaScanTests(unittest.TestCase):
    def test_scan_uses_gamelist_image_fallback_and_saves(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "images"))
            for n in ("Pokemon Rubi.gba", "Pokemon - Unbound.gba", "notes.txt"):
                open(os.path.join(d, n), "wb").close()
            open(os.path.join(d, "images", "Pokemon Rubi.png"), "wb").close()
            open(os.path.join(d, "Pokemon Rubi.srm"), "wb").close()
            with open(os.path.join(d, "gamelist.xml"), "w", encoding="utf-8") as f:
                f.write(GamelistTests.XML)
            games = library.scan_gba(d)
            names = [g.name for g in games]
            self.assertEqual(sorted(names), ["Pokémon Rubí", "Pokémon Unbound"])
            rubi = next(g for g in games if g.name == "Pokémon Rubí")
            self.assertTrue(rubi.has_save)
            self.assertTrue(rubi.image.endswith("images/Pokemon Rubi.png"))
            unb = next(g for g in games if g.name == "Pokémon Unbound")
            self.assertFalse(unb.has_save)
            self.assertEqual(unb.system, "gba")


class DsScanTests(unittest.TestCase):
    def test_scan_ds_uses_banner_title(self):
        with tempfile.TemporaryDirectory() as d:
            make_nds(os.path.join(d, "Pokemon - Edicion Platino (EUR).nds"))
            games = library.scan_ds(d)
            self.assertEqual(len(games), 1)
            self.assertEqual(games[0].name, "Pokémon Platino")
            self.assertEqual(games[0].system, "ds")
            self.assertEqual(games[0].code, "CPUS")
            self.assertFalse(games[0].has_save)

    def test_scan_ds_reads_fulldex_saves(self):
        with tempfile.TemporaryDirectory() as d:
            roms, saves = os.path.join(d, "roms"), os.path.join(d, "saves")
            os.makedirs(roms); os.makedirs(saves)
            make_nds(os.path.join(roms, "Pokemon - Edicion Platino (EUR).nds"))
            open(os.path.join(saves, "platinum-es.sav"), "wb").close()
            self.assertTrue(library.scan_ds(roms, saves)[0].has_save)

    def test_scan_ds_marks_hacks_by_filename(self):
        with tempfile.TemporaryDirectory() as d:
            make_nds(os.path.join(d, "Pokemon - Renegade Platinum (ESP).nds"), code=b"CPUE",
                     title_es="Pokémon Platino\nNintendo")
            g = library.scan_ds(d)[0]
            # banner keeps the base game's title: the file name tells the hack apart
            self.assertEqual(g.name, "Pokémon Renegade Platinum")


class SettingsCfgTests(unittest.TestCase):
    def test_update_keeps_other_keys_and_order(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "settings.cfg")
            with open(p, "w") as f:
                f.write("folders_layout=tidy\nwide_gpu=0\nseen_version=1.9.3\n")
            library.update_kv_cfg(p, {"wide_gpu": "0", "wide_lines": "480"})
            with open(p) as f:
                self.assertEqual(f.read(), "folders_layout=tidy\nwide_gpu=0\nseen_version=1.9.3\nwide_lines=480\n")
            self.assertEqual(library.read_kv_cfg(p)["wide_lines"], "480")

    def test_update_creates_file(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "settings.cfg")
            library.update_kv_cfg(p, {"aspect": "4:3"})
            self.assertEqual(library.read_kv_cfg(p), {"aspect": "4:3"})


class CommandTests(unittest.TestCase):
    def test_ds_command_is_exactly_rom_mode(self):
        cmd = library.ds_command("/storage/roms/ports/fulldex", "/r/a b.nds")
        self.assertEqual(cmd["argv"], ["./pokemon-ds-wide", "--rom", "/r/a b.nds"])
        self.assertEqual(cmd["cwd"], "/storage/roms/ports/fulldex")
        self.assertEqual(cmd["env"]["SDL_RENDER_DRIVER"], "opengles2")
        self.assertEqual(cmd["kill"], "pokemon-ds-wide")
        self.assertNotIn("SSR_TEST_ARGS", cmd["env"])

    def test_ds_command_measures_when_flag_file_exists(self):
        with tempfile.TemporaryDirectory() as d:
            open(os.path.join(d, "pokehub-medir"), "w").close()
            cmd = library.ds_command(d, "/r/Pokemon - Sacred Gold (ESP).nds", now=datetime.datetime(2026, 12, 26, 15, 4, 5))
            self.assertEqual(cmd["argv"], ["./pokemon-ds-wide", "--rom", "/r/Pokemon - Sacred Gold (ESP).nds"])
            csv = os.path.join(d, "medidas", "pokemon-sacred-gold-esp-20261226-150405.csv")
            self.assertEqual(cmd["env"]["SSR_TEST_ARGS"], "--timing %s --log-sections" % csv)
            self.assertEqual(cmd["env"]["SSR_SAMPLE"], csv[:-len(".csv")] + ".muestras")
            self.assertEqual(cmd["env"]["SSR_EMU_PROF"], "1")
            self.assertTrue(os.path.isdir(os.path.join(d, "medidas")))

    def test_gba_command_matches_emulationstation(self):
        cmd = library.gba_command("/storage/roms/gba/Pokemon Rubi.gba", "retroarch", "mgba",
                                  "19003982010000008811000088010000")
        self.assertEqual(cmd["argv"], ["/usr/bin/runemu.sh", "/storage/roms/gba/Pokemon Rubi.gba", "-Pgba",
                                       "--core=mgba", "--emulator=retroarch", "--controllers=",
                                       "-p1index", "0", "-p1guid", "19003982010000008811000088010000"])
        self.assertNotIn("kill", cmd)  # runemu.sh sets its own


class StateTests(unittest.TestCase):
    def test_recent_sort(self):
        games = [library.Game("ds", "/a.nds", "B juego"), library.Game("ds", "/b.nds", "A juego")]
        state = {"last_played": {"/a.nds": 100}}
        self.assertEqual([g.name for g in library.sort_games(games, state, "recent")], ["B juego", "A juego"])
        self.assertEqual([g.name for g in library.sort_games(games, state, "az")], ["A juego", "B juego"])

    def test_state_roundtrip_and_corrupt_file(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "state.json")
            library.save_state(p, {"tab": "gba"})
            self.assertEqual(library.load_state(p)["tab"], "gba")
            with open(p, "w") as f:
                f.write("{broken")
            self.assertEqual(library.load_state(p), {})


if __name__ == "__main__":
    unittest.main()
