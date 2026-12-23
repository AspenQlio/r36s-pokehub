"""Faster start: the DS ROM cache, the icon decoder, one folder listing for GBA, fit() and the start-time line."""
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
sys.path.insert(0, os.path.dirname(__file__))
import library  # noqa: E402
from test_library import make_nds  # noqa: E402


def old_icon(banner):
    """The icon decoder PokéHub had before, to check the fast one gives the same bytes."""
    import struct
    pal = [library._bgr555_to_rgb(struct.unpack_from("<H", banner, 0x220 + 2 * i)[0]) for i in range(16)]
    icon = bytearray(32 * 32 * 4)
    bitmap = banner[0x20:0x220]
    for tile in range(16):
        tx, ty = (tile % 4) * 8, (tile // 4) * 8
        for i in range(32):
            byte = bitmap[tile * 32 + i]
            for half in range(2):
                idx = (byte >> (4 * half)) & 0xF
                p = i * 2 + half
                x, y = tx + p % 8, ty + p // 8
                o = (y * 32 + x) * 4
                r, g, b = pal[idx]
                icon[o:o + 4] = bytes((r, g, b, 0 if idx == 0 else 255))
    return bytes(icon)


class IconTests(unittest.TestCase):
    def test_fast_decoder_matches_old_one_on_random_banners(self):
        import random
        rnd = random.Random(7)
        with tempfile.TemporaryDirectory() as d:
            for n in range(5):
                p = os.path.join(d, "g%d.nds" % n)
                make_nds(p)
                with open(p, "r+b") as f:          # random pixels and palette in the banner
                    f.seek(0x68)
                    off = int.from_bytes(f.read(4), "little")
                    f.seek(off + 0x20)
                    f.write(bytes(rnd.randrange(256) for _ in range(0x220)))
                with open(p, "rb") as f:
                    f.seek(off)
                    banner = f.read(0x840)
                self.assertEqual(library.parse_nds(p)["icon"], old_icon(banner))


class CacheTests(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.rom = os.path.join(self.d.name, "Pokemon - Edicion Platino (EUR).nds")
        make_nds(self.rom)
        self.cache_file = os.path.join(self.d.name, "cache.json")

    def tearDown(self):
        self.d.cleanup()

    def test_second_scan_does_not_open_the_rom(self):
        cache = library.load_cache(self.cache_file)
        first = library.scan_ds(self.d.name, cache=cache)
        library.save_cache(self.cache_file, cache, {self.rom})
        cache = library.load_cache(self.cache_file)
        with mock.patch.object(library, "parse_nds", side_effect=AssertionError("read the ROM")):
            second = library.scan_ds(self.d.name, cache=cache)
        self.assertEqual([(g.name, g.code, g.icon) for g in first], [(g.name, g.code, g.icon) for g in second])
        self.assertFalse(cache.get("_changed"))

    def test_changed_rom_is_read_again(self):
        cache = {}
        library.scan_ds(self.d.name, cache=cache)
        st = os.stat(self.rom)
        os.utime(self.rom, ns=(st.st_atime_ns, st.st_mtime_ns + 10 ** 9))
        cache.pop("_changed", None)
        with mock.patch.object(library, "parse_nds", wraps=library.parse_nds) as p:
            library.scan_ds(self.d.name, cache=cache)
        self.assertEqual(p.call_count, 1)
        self.assertTrue(cache.get("_changed"))

    def test_unreadable_rom_is_cached_as_none(self):
        bad = os.path.join(self.d.name, "roto.nds")
        with open(bad, "wb") as f:
            f.write(b"x" * 10)
        cache = {}
        self.assertIsNone(library.parse_nds_cached(bad, cache))
        with mock.patch.object(library, "parse_nds", side_effect=AssertionError):
            self.assertIsNone(library.parse_nds_cached(bad, cache))

    def test_save_drops_removed_roms_and_bad_files_are_ignored(self):
        cache = {}
        library.scan_ds(self.d.name, cache=cache)
        cache["/gone.nds"] = {"key": [1, 2], "info": None}
        library.save_cache(self.cache_file, cache, {self.rom})
        self.assertEqual(set(library.load_cache(self.cache_file)), {self.rom})
        with open(self.cache_file, "w") as f:
            f.write("{roto")
        self.assertEqual(library.load_cache(self.cache_file), {})
        with open(self.cache_file, "w") as f:
            f.write('{"version": 999, "roms": {"a": 1}}')
        self.assertEqual(library.load_cache(self.cache_file), {})

    def test_broken_entry_falls_back_to_reading(self):
        cache = {}
        library.parse_nds_cached(self.rom, cache)
        cache[self.rom]["info"]["icon"] = 123
        self.assertEqual(library.parse_nds_cached(self.rom, cache)["code"], "CPUS")


class GbaSaveTests(unittest.TestCase):
    def test_with_and_without_listing(self):
        with tempfile.TemporaryDirectory() as d:
            rom = os.path.join(d, "Unbound.gba")
            for n in ("Unbound.gba", "Unbound.srm", "Unbound.mednafen.abc.sav", "Otro.sav"):
                open(os.path.join(d, n), "w").close()
            want = [os.path.join(d, "Unbound.srm"), os.path.join(d, "Unbound.mednafen.abc.sav")]
            self.assertEqual(library.gba_save_paths(rom), want)
            self.assertEqual(library.gba_save_paths(rom, os.listdir(d)), want)
            os.mkdir(os.path.join(d, "Unbound.sav"))        # a folder is not a save
            self.assertEqual(library.gba_save_paths(rom), want)


class FitTests(unittest.TestCase):
    def setUp(self):
        os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
        import pokehub
        self.pokehub = pokehub

    def make(self):
        g = self.pokehub.Gfx.__new__(self.pokehub.Gfx)
        g.fit_cache = {}
        g.calls = 0

        def text_w(s, size, bold=False):
            g.calls += 1
            return sum(9 if c.isupper() else 6 for c in s) + (2 if bold else 0)
        g.text_w = text_w
        return g

    def old_fit(self, g, s, size, maxw, bold=False):
        if g.text_w(s, size, bold) <= maxw:
            return s
        while s and g.text_w(s + "…", size, bold) > maxw:
            s = s[:-1]
        return s.rstrip() + "…"

    def test_same_result_as_letter_by_letter(self):
        g = self.make()
        for s in ("Pokémon Renegade Platinum", "Pokémon Edición Blanca 2", "Ab", "", "MMMMMMMMMMMM  x", "a b c d e f"):
            for maxw in (0, 5, 20, 60, 120, 400):
                g.fit_cache.clear()
                self.assertEqual(self.pokehub.Gfx.fit(g, s, 16, maxw), self.old_fit(g, s, 16, maxw), (s, maxw))

    def test_cached(self):
        g = self.make()
        self.pokehub.Gfx.fit(g, "Pokémon Sacred Gold Edición Española", 16, 100)
        n = g.calls
        self.pokehub.Gfx.fit(g, "Pokémon Sacred Gold Edición Española", 16, 100)
        self.assertEqual(g.calls, n)


class PhaseTextTests(unittest.TestCase):
    def test_line(self):
        os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
        import pokehub
        t0 = pokehub.T0
        line = pokehub.phase_text(t0 - 0.5, [("imports", t0 + 0.2), ("SDL", t0 + 0.3)], -0.01)
        self.assertEqual(line, "arranque (ms): python 500, imports 200, SDL 100; total 800 "
                               "(los juegos estaban listos antes)")
        self.assertIn("tardaron 250 más", pokehub.phase_text(None, [("x", t0 + 1)], 0.25))
        os.environ["POKEHUB_T_SH"] = "1,5"
        self.assertIsNone(pokehub.start_times())
        os.environ["POKEHUB_T_SH"] = "12.5"
        self.assertEqual(pokehub.start_times(), 12.5)
        del os.environ["POKEHUB_T_SH"]


if __name__ == "__main__":
    unittest.main()
