"""Save backups, play time, hacks, per-game emulator, favourites and colours (library, no SDL)."""
import json
import os
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))

import library  # noqa: E402


def write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)


def text_of(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def read(path):
    with open(path, "rb") as f:
        return f.read()


class HackTests(unittest.TestCase):
    def test_official_games(self):
        for n in ("Pokémon Rubí", "Pokémon Edición Esmeralda", "Pokémon Edición Rojo Fuego",
                  "Pokémon Pinball Rubí & Zafiro", "Pokémon Mundo misterioso Equipo de rescate rojo",
                  "Pokemon Zafiro", "Pokémon Edición Verde Hoja"):
            self.assertFalse(library.gba_is_hack(n), n)

    def test_hacks(self):
        for n in ("Pokémon Unbound", "Pokémon Radical Red 4.1", "Pokémon Rubí Omega", "Pokémon Liquid Crystal",
                  "Pokémon Espada y Escudo", "Pokémon Ligth Platinum"):
            self.assertTrue(library.gba_is_hack(n), n)

    def test_scan_marks_hacks(self):
        with tempfile.TemporaryDirectory() as d:
            for n in ("Pokemon Rubi.gba", "Pokemon - Unbound.gba"):
                write(os.path.join(d, n), b"")
            games = {g.name: g for g in library.scan_gba(d)}
            self.assertFalse(games["Pokémon Rubí"].hack)
            self.assertTrue(games["Pokémon Unbound"].hack)
            self.assertEqual(games["Pokémon Unbound"].subtitle, "Hack")


class SavePathTests(unittest.TestCase):
    def test_gba(self):
        with tempfile.TemporaryDirectory() as d:
            rom = os.path.join(d, "Pokemon Rubi.gba")
            write(rom, b"")
            self.assertEqual(library.gba_save_paths(rom), [])
            write(os.path.join(d, "Pokemon Rubi.srm"), b"s")
            write(os.path.join(d, "Pokemon Rubi.mednafen.abc123.sav"), b"m")
            write(os.path.join(d, "Pokemon Rubi Omega.srm"), b"x")
            self.assertEqual([os.path.basename(p) for p in library.gba_save_paths(rom)],
                             ["Pokemon Rubi.srm", "Pokemon Rubi.mednafen.abc123.sav"])

    def test_ds(self):
        with tempfile.TemporaryDirectory() as d:
            write(os.path.join(d, "platinum-es.sav"), b"p")
            rom = "/x/Pokemon - Edicion Platino (EUR).nds"
            self.assertEqual([os.path.basename(p) for p in library.ds_save_paths(d, rom, "CPUS", False)],
                             ["platinum-es.sav"])
            # a hack with Platinum's code has its own save, not Platinum's
            self.assertEqual(library.ds_save_paths(d, "/x/Renegade.nds", "CPUE", True), [])


class BackupTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = self.tmp.name
        self.save = os.path.join(self.d, "saves", "platinum-es.sav")
        self.root = os.path.join(self.d, "backups")
        write(self.save, b"v1")

    def tearDown(self):
        self.tmp.cleanup()

    def test_backup_copies_and_skips_unchanged(self):
        t = time.mktime((2026, 12, 22, 10, 0, 0, 0, 0, -1))
        b1 = library.backup_saves([self.save], self.root, "platino", now=t)
        self.assertTrue(b1)
        self.assertIsNone(library.backup_saves([self.save], self.root, "platino", now=t + 60))
        write(self.save, b"v2")
        b2 = library.backup_saves([self.save], self.root, "platino", now=t + 120)
        lst = library.list_backups(self.root, "platino")
        self.assertEqual([p for p, _ in lst], [b2, b1])
        self.assertEqual(lst[0][1], t + 120)

    def test_keeps_newest_five(self):
        t = time.mktime((2026, 12, 22, 10, 0, 0, 0, 0, -1))
        for i in range(8):
            write(self.save, b"v%d" % i)
            library.backup_saves([self.save], self.root, "platino", now=t + i)
        lst = library.list_backups(self.root, "platino")
        self.assertEqual(len(lst), 5)
        newest = lst[0][0]
        stored = [n for n in os.listdir(newest) if n != "manifest.json"][0]
        self.assertEqual(read(os.path.join(newest, stored)), b"v7")

    def test_same_second_does_not_overwrite(self):
        t = time.mktime((2026, 12, 22, 10, 0, 0, 0, 0, -1))
        library.backup_saves([self.save], self.root, "platino", now=t)
        write(self.save, b"v2")
        library.backup_saves([self.save], self.root, "platino", now=t)
        self.assertEqual(len(library.list_backups(self.root, "platino")), 2)

    def test_nothing_to_back_up(self):
        self.assertIsNone(library.backup_saves([], self.root, "platino"))
        self.assertIsNone(library.backup_saves([os.path.join(self.d, "nope.sav")], self.root, "platino"))

    def test_restore_puts_it_back_and_keeps_the_current_one(self):
        t = time.mktime((2026, 12, 22, 10, 0, 0, 0, 0, -1))
        old = library.backup_saves([self.save], self.root, "platino", now=t)
        write(self.save, b"broken")
        library.restore_backup(old, self.root, "platino", [self.save])
        self.assertEqual(read(self.save), b"v1")
        lst = library.list_backups(self.root, "platino")
        self.assertEqual(len(lst), 2)
        newest = lst[0][0]
        stored = [n for n in os.listdir(newest) if n != "manifest.json"][0]
        self.assertEqual(read(os.path.join(newest, stored)), b"broken")

    def test_restore_when_the_save_was_deleted(self):
        old = library.backup_saves([self.save], self.root, "platino")
        os.remove(self.save)
        library.restore_backup(old, self.root, "platino", [])
        self.assertEqual(read(self.save), b"v1")

    def test_restore_survives_its_own_folder_being_pruned(self):
        t = time.mktime((2026, 12, 22, 10, 0, 0, 0, 0, -1))
        first = None
        for i in range(5):
            write(self.save, b"v%d" % i)
            b = library.backup_saves([self.save], self.root, "platino", now=t + i)
            first = first or b
        write(self.save, b"current")
        library.restore_backup(first, self.root, "platino", [self.save])   # the oldest goes when "current" is kept
        self.assertEqual(read(self.save), b"v0")

    def test_failed_copy_leaves_nothing_half_done(self):
        other = os.path.join(self.d, "saves", "unreadable.sav")
        write(other, b"x")
        os.chmod(other, 0)
        try:
            if os.access(other, os.R_OK):
                self.skipTest("running as root: permissions are not enforced")
            with self.assertRaises(OSError):
                library.backup_saves([self.save, other], self.root, "platino")
            self.assertEqual(library.list_backups(self.root, "platino"), [])
            self.assertEqual(os.listdir(os.path.join(self.root, "platino")), [])
        finally:
            os.chmod(other, 0o644)

    def test_game_key(self):
        self.assertEqual(library.game_key("/r/Pokemon - Edicion Platino (EUR).nds"), "pokemon-edicion-platino-eur")


class PlayTimeTests(unittest.TestCase):
    def test_session_counted(self):
        with tempfile.TemporaryDirectory() as d:
            ended = os.path.join(d, "ended")
            with open(ended, "w") as f:
                f.write("5000\n")
            state = {"running": {"path": "/g", "start": 1400}, "play_time": {"/g": 100}}
            self.assertEqual(library.finish_session(state, ended), 3600)
            self.assertEqual(state["play_time"]["/g"], 3700)
            self.assertNotIn("running", state)
            self.assertFalse(os.path.exists(ended))

    def test_no_end_time_not_counted(self):
        state = {"running": {"path": "/g", "start": 1400}}
        self.assertEqual(library.finish_session(state, "/nonexistent/ended"), 0)
        self.assertEqual(state.get("play_time", {}), {})
        self.assertNotIn("running", state)

    def test_absurd_sessions_not_counted(self):
        with tempfile.TemporaryDirectory() as d:
            ended = os.path.join(d, "ended")
            for end in (1000, 1400 + 13 * 3600):           # before the start (clock change), or too long
                with open(ended, "w") as f:
                    f.write(str(end))
                state = {"running": {"path": "/g", "start": 1400}}
                self.assertEqual(library.finish_session(state, ended), 0)

    def test_text(self):
        self.assertEqual(library.duration_text(30), "menos de 1 min")
        self.assertEqual(library.duration_text(45 * 60), "45 min")
        self.assertEqual(library.duration_text(3 * 3600), "3 h")
        self.assertEqual(library.duration_text(14 * 3600 + 5 * 60 + 9), "14 h 5 min")


class FavouriteOrderTests(unittest.TestCase):
    def test_favourites_first(self):
        games = [library.Game("gba", "/%s" % n, n) for n in ("A", "B", "C")]
        state = {"favorites": ["/C"], "last_played": {"/B": 10}}
        self.assertEqual([g.name for g in library.sort_games(games, state, "recent")], ["C", "B", "A"])
        self.assertEqual([g.name for g in library.sort_games(games, state, "az")], ["C", "A", "B"])


class SortNameTests(unittest.TestCase):
    def test_leading_words_ignored(self):
        self.assertEqual(library.sort_name("Pokémon Edición Esmeralda"), "esmeralda")
        self.assertEqual(library.sort_name("Pokémon Unbound"), "unbound")
        self.assertEqual(library.sort_name("Pokémon"), "pokémon")
        self.assertEqual(library.sort_name("Mundo Pokémon"), "mundo pokémon")

    def test_az_order(self):
        games = [library.Game("gba", "/%d" % i, n) for i, n in enumerate(
            ["Pokémon Zafiro", "Pokémon Edición Esmeralda", "Pokémon AshGray", "Pokémon Rubí"])]
        self.assertEqual([g.name for g in library.sort_games(games, {}, "az")],
                         ["Pokémon AshGray", "Pokémon Edición Esmeralda", "Pokémon Rubí", "Pokémon Zafiro"])

    def test_most_played_order(self):
        games = [library.Game("gba", "/%s" % n, n) for n in ("A", "B", "C")]
        state = {"play_time": {"/B": 50, "/C": 900}, "last_played": {"/A": 99}}
        self.assertEqual([g.name for g in library.sort_games(games, state, "time")], ["C", "B", "A"])


class LetterJumpTests(unittest.TestCase):
    def setUp(self):
        names = ["Pokémon AshGray", "Pokémon Brillo", "Pokémon Classic", "Pokémon Clover", "Pokémon Edición Esmeralda",
                 "Pokémon Espada", "Pokémon Gaia", "Pokémon Ícaro"]
        self.games = [library.Game("gba", "/%d" % i, n) for i, n in enumerate(names)]

    def test_next_letter(self):
        self.assertEqual(library.letter_jump(self.games, 0, 1), 1)
        self.assertEqual(library.letter_jump(self.games, 2, 1), 4)
        self.assertEqual(library.letter_jump(self.games, 4, 1), 6)
        self.assertEqual(library.letter_jump(self.games, 7, 1), 7)

    def test_previous_letter(self):
        self.assertEqual(library.letter_jump(self.games, 5, -1), 4)   # start of E first
        self.assertEqual(library.letter_jump(self.games, 4, -1), 2)   # then the C block
        self.assertEqual(library.letter_jump(self.games, 0, -1), 0)

    def test_accented_initial(self):
        self.assertEqual(library.initial("Pokémon Ícaro"), "I")
        self.assertEqual(library.initial("Pokémon 151"), "#")

    def test_empty(self):
        self.assertEqual(library.letter_jump([], 3, 1), 0)


class AccentTests(unittest.TestCase):
    def img(self, pixels, w):
        return bytes(b for p in pixels for b in p), w, len(pixels) // w, w * 4

    def test_main_colour(self):
        red, grey, blue = (220, 30, 30, 255), (128, 128, 128, 255), (30, 30, 220, 255)
        data, w, h, pitch = self.img([red] * 60 + [blue] * 20 + [grey] * 20, 10)
        c = library.accent_color(data, w, h, pitch)
        self.assertGreater(c[0], 180)
        self.assertLess(c[2], 60)

    def test_grey_or_transparent_has_none(self):
        data, w, h, pitch = self.img([(128, 128, 128, 255)] * 50 + [(255, 0, 0, 0)] * 50, 10)
        self.assertIsNone(library.accent_color(data, w, h, pitch))


class KvRemoveTests(unittest.TestCase):
    def test_none_removes(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "c.cfg")
            with open(p, "w") as f:
                f.write("a=1\nb=2\nc=3\n")
            library.update_kv_cfg(p, {"b": None, "z": None, "c": "4"})
            self.assertEqual(text_of(p), "a=1\nc=4\n")


if __name__ == "__main__":
    unittest.main()
