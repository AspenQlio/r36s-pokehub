"""Start in PokéHub, "saved ... ago", DS cover styles, menu sounds."""
import os
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
import library  # noqa: E402

PORT = "/storage/roms/ports/PokeHub.sh"


class BootTests(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.cfg = os.path.join(self.d.name, "system.cfg")
        for p in (self.cfg, self.cfg + ".backup"):
            with open(p, "w") as f:
                f.write("# ArchR\ngba.core=mgba\nsystem.language=es_ES\n")

    def tearDown(self):
        self.d.cleanup()

    def read(self, p):
        with open(p) as f:
            return f.read()

    def test_on_writes_both_files_and_keeps_other_lines(self):
        self.assertFalse(library.boot_enabled(self.cfg, PORT))
        library.set_boot(self.cfg, PORT, True)
        self.assertTrue(library.boot_enabled(self.cfg, PORT))
        for p in (self.cfg, self.cfg + ".backup"):
            kv = library.read_kv_cfg(p)
            self.assertEqual(kv["global.bootgame.path"], PORT)
            # straight to the port script: runemu.sh took 1-2 s of every start (see PokeHub.sh --boot)
            self.assertEqual(kv["global.bootgame.cmd"], "/usr/bin/bash /storage/roms/ports/PokeHub.sh --boot")
            self.assertIn("# ArchR\ngba.core=mgba\nsystem.language=es_ES\n", self.read(p))

    def test_off_removes_the_keys(self):
        library.set_boot(self.cfg, PORT, True)
        library.set_boot(self.cfg, PORT, False)
        self.assertFalse(library.boot_enabled(self.cfg, PORT))
        for p in (self.cfg, self.cfg + ".backup"):
            self.assertNotIn("bootgame", self.read(p))

    def test_off_leaves_another_startup_game_alone(self):
        library.update_kv_cfg(self.cfg, {"global.bootgame.path": "/storage/roms/gba/x.gba",
                                         "global.bootgame.cmd": "runemu x"})
        library.set_boot(self.cfg, PORT, False)
        self.assertEqual(library.read_kv_cfg(self.cfg)["global.bootgame.path"], "/storage/roms/gba/x.gba")

    def test_missing_cfg_raises_and_creates_nothing(self):
        missing = os.path.join(self.d.name, "nope", "system.cfg")
        with self.assertRaises(OSError):
            library.set_boot(missing, PORT, True)
        self.assertFalse(library.boot_enabled(missing, PORT))

    def test_without_backup_file_only_the_cfg_changes(self):
        os.remove(self.cfg + ".backup")
        library.set_boot(self.cfg, PORT, True)
        self.assertFalse(os.path.exists(self.cfg + ".backup"))


class SavedTextTests(unittest.TestCase):
    def setUp(self):
        self.now = time.mktime((2026, 12, 22, 18, 30, 0, 0, 0, -1))

    def at(self, *ymdhm):
        y, mo, d, h, mi = ymdhm
        return time.mktime((y, mo, d, h, mi, 0, 0, 0, -1))

    def test_texts(self):
        self.assertIsNone(library.saved_text(None, self.now))
        self.assertEqual(library.saved_text(self.at(2026, 12, 22, 9, 5), self.now), "Guardada hoy, 09:05")
        self.assertEqual(library.saved_text(self.at(2026, 12, 21, 23, 50), self.now), "Guardada ayer, 23:50")
        self.assertEqual(library.saved_text(self.at(2026, 12, 19, 12, 0), self.now), "Guardada hace 3 días")
        self.assertEqual(library.saved_text(self.at(2026, 11, 2, 12, 0), self.now), "Guardada el 02/11/2026")

    def test_clock_behind_the_file(self):
        """The R36S clock can lag after a battery swap: a save "in the future" is just "guardada"."""
        self.assertEqual(library.saved_text(self.now + 3 * 86400, self.now), "Partida guardada")

    def test_last_saved_is_the_newest_file(self):
        with tempfile.TemporaryDirectory() as d:
            a, b = os.path.join(d, "a.sav"), os.path.join(d, "b.srm")
            for p, t in ((a, 1000), (b, 5000)):
                open(p, "w").close()
                os.utime(p, (t, t))
            self.assertEqual(library.last_saved([a, b, os.path.join(d, "gone.sav")]), 5000)
            self.assertIsNone(library.last_saved([]))

    def test_scans_fill_saved_at(self):
        with tempfile.TemporaryDirectory() as d:
            rom = os.path.join(d, "Pokemon Rojo Fuego.gba")
            open(rom, "w").close()
            self.assertIsNone(library.scan_gba(d)[0].saved_at)
            open(os.path.join(d, "Pokemon Rojo Fuego.srm"), "w").close()
            os.utime(os.path.join(d, "Pokemon Rojo Fuego.srm"), (7777, 7777))
            self.assertEqual(library.scan_gba(d)[0].saved_at, 7777)


class CoverTests(unittest.TestCase):
    def test_title_and_known_colours(self):
        c = library.ds_cover("Pokémon Edición Blanca 2")
        self.assertEqual(c["title"], "Blanca 2")
        self.assertTrue(c["light"])
        n = library.ds_cover("Pokémon Edición Negra")
        self.assertEqual(n["title"], "Negra")
        self.assertFalse(n["light"])
        self.assertNotEqual(c["top"], n["top"])
        self.assertEqual(library.ds_cover("Pokémon Edición Oro HeartGold")["title"], "Oro HeartGold")
        self.assertEqual(library.ds_cover("Pokémon Renegade Platinum")["title"], "Renegade Platinum")

    def test_each_official_ds_game_has_its_own_colour(self):
        names = ["Platino", "Blanca", "Blanca 2", "Diamante", "Negra", "Negra 2", "Perla", "Oro HeartGold",
                 "Plata SoulSilver", "Renegade Platinum", "Sacred Gold"]
        tops = [library.ds_cover("Pokémon Edición " + n)["top"] for n in names]
        self.assertTrue(all(tops))
        self.assertEqual(len(set(tops)), len(names))

    def test_unknown_game_uses_the_fallback(self):
        c = library.ds_cover("Pokémon Mundo Misterioso", fallback=(10, 120, 60))
        self.assertEqual(c["title"], "Mundo Misterioso")
        self.assertEqual(c["top"], (10, 120, 60))
        self.assertIsNone(library.ds_cover("Pokémon Algo")["top"])


class SoundFileTests(unittest.TestCase):
    """The sounds are made by tools/make_sounds.py and ship in the repo."""
    DIR = os.path.join(os.path.dirname(__file__), "..", "app", "assets", "sounds")

    def test_every_cue_has_a_small_mono_wav(self):
        import wave
        for name in ("move", "tab", "open", "back", "launch", "ok", "music"):
            p = os.path.join(self.DIR, name + ".wav")
            with wave.open(p) as w:
                self.assertEqual(w.getnchannels(), 1)
                self.assertEqual(w.getsampwidth(), 2)
                self.assertEqual(w.getframerate(), 22050)
                secs = w.getnframes() / 22050
            self.assertLess(secs, 40 if name == "music" else 1.0, name)
        self.assertLess(os.path.getsize(os.path.join(self.DIR, "music.wav")), 2_000_000)


sys.path.insert(0, os.path.dirname(__file__))
from test_hub import HubBase  # noqa: E402


class HubExtrasTests(HubBase):
    def go_to(self, hub, key):
        hub.action("y")
        while self.ph.SETTINGS[hub.set_sel]["key"] != key:
            hub.action("down")

    def test_boot_setting_writes_archr_cfg(self):
        hub = self.ph.Hub()
        self.go_to(hub, "boot")
        self.assertEqual(hub.setting_value(self.ph.SETTINGS[hub.set_sel]), "0")
        hub.action("right")
        port = os.path.join(self.tmp.name, "ports", "PokeHub.sh")
        self.assertTrue(library.boot_enabled(self.syscfg, port))
        self.assertIn("PokéHub", hub.toast)
        self.assertEqual(library.read_kv_cfg(self.syscfg)["gba.core"], "gba")    # the rest stays
        hub.action("right")
        self.assertFalse(library.boot_enabled(self.syscfg, port))

    def test_boot_setting_without_archr_cfg(self):
        os.remove(self.syscfg)
        hub = self.ph.Hub()
        self.go_to(hub, "boot")
        hub.action("right")
        self.assertEqual(hub.toast, "No encontré la configuración de ArchR")
        self.assertFalse(os.path.exists(self.syscfg))

    def test_sound_settings(self):
        hub = self.ph.Hub()
        self.assertEqual(hub.sound_settings(), (True, True))
        self.go_to(hub, "music")
        hub.action("right")
        self.assertEqual(hub.sound_settings(), (True, False))
        self.go_to_list = hub.action("b")
        self.go_to(hub, "sfx")
        hub.action("right")
        self.assertEqual(hub.sound_settings(), (False, False))
        self.assertEqual(self.ph.Hub().sound_settings(), (False, False))     # kept in state.json

    def test_settings_scroll_keeps_the_row_on_screen(self):
        hub = self.ph.Hub()
        hub.action("y")
        for _ in range(len(self.ph.SETTINGS) - 1):
            hub.action("down")
            self.assertTrue(hub.set_top <= hub.set_sel < hub.set_top + self.ph.SET_ROWS)
        self.assertGreater(hub.set_top, 0)
        hub.action("down")                       # wraps to the first row
        self.assertEqual((hub.set_sel, hub.set_top), (0, 0))

    def test_cues(self):
        hub = self.ph.Hub()
        hub.action("down")
        self.assertEqual(hub.cue, "move")
        hub.action("r")
        self.assertEqual(hub.cue, "tab")
        hub.action("y")
        self.assertEqual(hub.cue, "open")
        hub.action("b")
        self.assertEqual(hub.cue, "back")
        hub.action("x")
        self.assertEqual(hub.cue, "open")
        hub.action("b")
        hub.action("select")
        self.assertEqual(hub.cue, "ok")
        hub.action("l")
        hub.action("a")
        self.assertEqual(hub.cue, "launch")

    def test_card_shows_when_it_was_saved(self):
        save = os.path.join(self.tmp.name, "gba", "Pokemon Rubi.srm")
        open(save, "w").close()
        hub = self.ph.Hub()
        g = next(g for g in hub.all_games if g.path.endswith("Pokemon Rubi.gba"))
        self.assertTrue(g.has_save)
        self.assertTrue(library.saved_text(g.saved_at).startswith("Guardada hoy"))


class PowerOffTests(HubBase):
    def test_exit_menu_options(self):
        hub = self.ph.Hub()
        hub.action("b")
        self.assertEqual(hub.screen, "confirm")
        self.assertEqual([k for k, _ in hub.exit_items()], ["es", "off", "cancel"])
        self.assertEqual(hub.exit_sel, 0)
        hub.action("down")
        hub.action("down")
        self.assertIsNone(hub.action("a"))                # Cancelar
        self.assertEqual(hub.screen, "list")

    def test_power_off_asks_once_more(self):
        hub = self.ph.Hub()
        hub.action("b")
        hub.action("down")
        self.assertIsNone(hub.action("a"))
        self.assertEqual(hub.screen, "poweroff")
        self.assertIsNone(hub.action("b"))                # changed my mind
        self.assertEqual(hub.screen, "confirm")
        hub.action("a")
        self.assertEqual(hub.action("a"), self.ph.EXIT_POWEROFF)
        self.assertEqual(hub.cue, "back")

    def test_menu_opens_on_emulationstation_each_time(self):
        hub = self.ph.Hub()
        hub.action("b")
        hub.action("down")
        hub.action("b")
        hub.action("b")
        self.assertEqual(hub.exit_sel, 0)


class SoundTests(unittest.TestCase):
    def test_silent_sound_object_is_safe(self):
        import sound
        s = sound.Sound(log=lambda m: None)
        s.apply(True, True)
        s.play("move")
        self.assertFalse(s.busy())
        s.close(fade_ms=100)


class VolumeTests(unittest.TestCase):
    def test_factor(self):
        import sound
        f = sound.volume_factor
        self.assertEqual(f(0, "pulseaudio"), 0.0)
        self.assertEqual(f(0, "alsa"), 0.0)
        self.assertEqual(f(60, "pulseaudio"), 1.0)
        self.assertEqual(f(60, "pipewire"), 1.0)
        self.assertEqual(f(60, "alsa"), 0.6)
        self.assertEqual(f(150, "alsa"), 1.0)
        self.assertEqual(f(-5, "alsa"), 0.0)
        self.assertEqual(f(None, "alsa"), 1.0)

    def test_silent_object_takes_volume_and_mutes_cues(self):
        import sound
        logs = []
        s = sound.Sound(log=logs.append)
        s.set_system_volume(0)
        self.assertEqual(s.factor, 0.0)
        s.play("move")
        self.assertIn("volumen de la consola: 0 -> PokéHub al 0%", logs)
        s.set_system_volume(0)
        self.assertEqual(len([m for m in logs if m.startswith("volumen")]), 1)

    def test_system_volume_reads_archr_setting(self):
        os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
        import pokehub
        with tempfile.TemporaryDirectory() as d:
            cfg = os.path.join(d, "system.cfg")
            old = pokehub.SYSTEM_CFG
            pokehub.SYSTEM_CFG = cfg
            try:
                self.assertIsNone(pokehub.system_volume())
                self.assertIsNone(pokehub.cfg_stamp())
                with open(cfg, "w") as f:
                    f.write("audio.device=headphone\naudio.volume=35\n")
                self.assertEqual(pokehub.system_volume(), 35)
                self.assertIsNotNone(pokehub.cfg_stamp())
                with open(cfg, "w") as f:
                    f.write("audio.volume=abc\n")
                self.assertIsNone(pokehub.system_volume())
            finally:
                pokehub.SYSTEM_CFG = old


if __name__ == "__main__":
    unittest.main()


class BootScriptTests(unittest.TestCase):
    """PokeHub.sh --boot: what EmulationStation runs at start, without runemu.sh."""

    def run_sh(self, *args):
        import subprocess
        import tempfile
        d = tempfile.mkdtemp()
        self.addCleanup(__import__("shutil").rmtree, d, True)
        root = os.path.join(os.path.dirname(__file__), "..")
        ports = os.path.join(d, "ports")
        os.makedirs(os.path.join(ports, "pokehub"))
        with open(os.path.join(root, "PokeHub.sh")) as f, open(os.path.join(ports, "PokeHub.sh"), "w") as g:
            g.write(f.read())
        stub = os.path.join(d, "fakepython")
        with open(stub, "w") as f:      # records what the hub would have seen, then "leaves to EmulationStation"
            f.write('#!/bin/bash\necho "profile=${FROM_PROFILE:-no} kill=$(cat %s 2>/dev/null || echo none)" '
                    '>> %s\nexit 0\n' % (os.path.join(d, "kill"), os.path.join(d, "seen")))
        os.chmod(stub, 0o755)
        with open(os.path.join(d, "profile"), "w") as f:
            f.write("export FROM_PROFILE=yes\n")
        with open(os.path.join(d, "kill"), "w") as f:
            f.write("retroarch\n")
        env = dict(os.environ, POKEHUB_PYTHON=stub, POKEHUB_PROFILE=os.path.join(d, "profile"),
                   POKEHUB_KILL_FILE=os.path.join(d, "kill"), POKEHUB_LAUNCH=os.path.join(d, "launch.json"),
                   POKEHUB_ENDED=os.path.join(d, "ended"))
        env.pop("FROM_PROFILE", None)
        r = subprocess.run(["/bin/bash", os.path.join(ports, "PokeHub.sh")] + list(args), env=env, timeout=30)
        read = lambda n: open(os.path.join(d, n)).read() if os.path.exists(os.path.join(d, n)) else None  # noqa
        return r.returncode, read("seen"), read("kill"), read(os.path.join("ports", "pokehub", "pokehub.log"))

    def test_boot_loads_the_profile_and_handles_the_close_shortcut_like_runemu(self):
        rc, seen, kill, log = self.run_sh("--boot")
        self.assertEqual(rc, 0)
        self.assertEqual(seen, "profile=yes kill=none\n")   # no close-shortcut target while PokéHub is open
        self.assertEqual(kill, "emulationstation\n")       # and EmulationStation's once it closes
        self.assertIn("encendido directo", log)

    def test_without_boot_nothing_changes(self):
        rc, seen, kill, log = self.run_sh()
        self.assertEqual(seen, "profile=no kill=retroarch\n")
        self.assertEqual(kill, "retroarch\n")
        self.assertNotIn("encendido directo", log)
