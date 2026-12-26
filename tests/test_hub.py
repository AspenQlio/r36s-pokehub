"""Hub behaviour without a window: buttons in, state and files out."""
import importlib
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(HERE, "..", "app"))
sys.path.insert(0, HERE)

from test_library import make_nds  # noqa: E402


class HubBase(unittest.TestCase):
    """A small library in a temp folder: two DS games, two GBA games."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = self.tmp.name
        self.fd = os.path.join(d, "ports", "fulldex")
        os.makedirs(os.path.join(self.fd, "roms"))
        os.makedirs(os.path.join(self.fd, "saves"))
        os.makedirs(os.path.join(d, "gba"))
        open(os.path.join(self.fd, "pokemon-ds-wide"), "wb").close()
        with open(os.path.join(self.fd, "settings.cfg"), "w") as f:
            f.write("wide_lines=1080\nview=merged\n")
        make_nds(os.path.join(self.fd, "roms", "Pokemon - Edicion Platino (EUR).nds"))
        make_nds(os.path.join(self.fd, "roms", "Pokemon - Edicion Perla (EUR).nds"), code=b"APAS",
                 title_es="Pokémon Perla\nNintendo")
        for n in ("Pokemon Rubi.gba", "Pokemon Zafiro.gba"):
            open(os.path.join(d, "gba", n), "wb").close()
        self.syscfg = os.path.join(d, "system.cfg")
        with open(self.syscfg, "w") as f:
            f.write('gba.emulator=mednafen\ngba.core=gba\ngba["Pokemon Zafiro.gba"].emulator=retroarch\n'
                    'gba["Pokemon Zafiro.gba"].core=mgba\n')
        os.environ.update({
            "POKEHUB_ROMS": d, "POKEHUB_SYSTEM_CFG": self.syscfg,
            "POKEHUB_STATE": os.path.join(d, "state.json"), "POKEHUB_LAUNCH": os.path.join(d, "launch.json"),
            "POKEHUB_ENDED": os.path.join(d, "ended"), "POKEHUB_BACKUPS": os.path.join(d, "backups"),
        })
        for k in ("POKEHUB_FULLDEX", "POKEHUB_DS_DIR", "POKEHUB_DS_SAVES", "POKEHUB_GBA_DIR", "POKEHUB_FULLDEX_CFG",
                  "POKEHUB_DS_STATES", "POKEHUB_GBA_STATES"):
            os.environ.pop(k, None)
        import pokehub
        self.ph = importlib.reload(pokehub)
        self.ph.battery = lambda: (80, False)

    def tearDown(self):
        self.tmp.cleanup()

    def cfg(self):
        import library
        return library.read_kv_cfg(os.path.join(self.fd, "settings.cfg"))

class HubTests(HubBase):
    def test_preset_applied_once_and_keeps_other_keys(self):
        self.ph.Hub()
        c = self.cfg()
        self.assertEqual(c["wide_lines"], "480")
        self.assertEqual(c["aspect"], "4:3")
        self.assertEqual(c["wide"], "0")
        self.assertEqual(c["view"], "merged")
        # the player changes it in FullDex; a second start must not put the preset back
        import library
        library.update_kv_cfg(os.path.join(self.fd, "settings.cfg"), {"wide_lines": "720"})
        self.ph.Hub()
        self.assertEqual(self.cfg()["wide_lines"], "720")

    def test_navigation_wraps_and_tabs_switch(self):
        hub = self.ph.Hub()
        self.assertEqual(hub.tab, "ds")
        self.assertEqual([g.name for g in hub.games["ds"]], ["Pokémon Perla", "Pokémon Platino"])
        hub.action("up")
        self.assertEqual(hub.current().name, "Pokémon Platino")
        hub.action("down")
        self.assertEqual(hub.current().name, "Pokémon Perla")
        hub.action("r")
        self.assertEqual(hub.tab, "gba")
        self.assertEqual(hub.current().name, "Pokémon Rubí")

    def test_choosing_a_ds_game_writes_fulldex_direct_mode(self):
        hub = self.ph.Hub()
        hub.action("down")
        code = hub.action("a")
        self.assertEqual(code, self.ph.EXIT_LAUNCH)
        with open(os.environ["POKEHUB_LAUNCH"]) as f:
            cmd = json.load(f)
        self.assertEqual(cmd["argv"][0:2], ["./pokemon-ds-wide", "--rom"])
        self.assertTrue(cmd["argv"][2].endswith("Pokemon - Edicion Platino (EUR).nds"))
        self.assertEqual(len(cmd["argv"]), 3)
        self.assertEqual(cmd["cwd"], self.fd)
        # next start: the same game is selected and listed first (recent order)
        hub2 = self.ph.Hub()
        self.assertEqual(hub2.current().name, "Pokémon Platino")
        self.assertEqual(hub2.games["ds"][0].name, "Pokémon Platino")

    def test_choosing_a_gba_game_uses_its_emulator(self):
        hub = self.ph.Hub()
        hub.action("r")
        hub.action("down")
        hub.action("a")
        with open(os.environ["POKEHUB_LAUNCH"]) as f:
            cmd = json.load(f)
        self.assertEqual(cmd["argv"][0], "/usr/bin/runemu.sh")
        self.assertIn("--core=mgba", cmd["argv"])
        self.assertIn("--emulator=retroarch", cmd["argv"])

    def test_settings_change_fulldex_and_order(self):
        hub = self.ph.Hub()
        hub.action("y")
        self.assertEqual(hub.screen, "settings")
        hub.action("right")                          # 3D resolution 480 -> 720
        self.assertEqual(self.cfg()["wide_lines"], "720")
        hub.action("left")
        hub.action("left")                           # -> 360
        self.assertEqual(self.cfg()["wide_lines"], "360")
        for _ in range(4):
            hub.action("down")
        hub.action("right")                          # order -> A-Z
        self.assertEqual(hub.state["order"], "az")
        hub.action("b")
        self.assertEqual(hub.screen, "list")

    def test_exit_needs_confirmation(self):
        hub = self.ph.Hub()
        self.assertIsNone(hub.action("b"))
        self.assertEqual(hub.screen, "confirm")
        self.assertIsNone(hub.action("b"))
        self.assertEqual(hub.screen, "list")
        hub.action("b")
        self.assertEqual(hub.action("a"), 0)

    def test_missing_fulldex_does_not_launch(self):
        os.remove(os.path.join(self.fd, "pokemon-ds-wide"))
        hub = self.ph.Hub()
        self.assertIsNone(hub.action("a"))
        self.assertFalse(os.path.exists(os.environ["POKEHUB_LAUNCH"]))

    def test_empty_library(self):
        for n in os.listdir(os.path.join(self.tmp.name, "gba")):
            os.remove(os.path.join(self.tmp.name, "gba", n))
        hub = self.ph.Hub()
        hub.action("r")
        self.assertIsNone(hub.current())
        self.assertIsNone(hub.action("a"))
        self.assertIsNone(hub.action("down"))


class HubFeatureTests(HubBase):
    """Tabs, favourites, hiding, options menu, backups, continue, battery and play time."""

    def setUp(self):
        super().setUp()
        d = self.tmp.name
        open(os.path.join(d, "gba", "Pokemon - Unbound.gba"), "wb").close()
        make_nds(os.path.join(self.fd, "roms", "Pokemon - Renegade Platinum (ESP).nds"), code=b"CPUE")
        self.plat_save = os.path.join(self.fd, "saves", "platinum-es.sav")
        with open(self.plat_save, "wb") as f:
            f.write(b"v1")

    def names(self, hub, tab=None):
        return [g.name for g in hub.games[tab or hub.tab]]

    def read_launch(self):
        with open(os.environ["POKEHUB_LAUNCH"]) as f:
            return json.load(f)

    def test_hacks_stay_with_their_console(self):
        hub = self.ph.Hub()
        self.assertEqual(self.names(hub, "ds"), ["Pokémon Perla", "Pokémon Platino", "Pokémon Renegade Platinum"])
        self.assertEqual(self.names(hub, "gba"), ["Pokémon Rubí", "Pokémon Unbound", "Pokémon Zafiro"])
        self.assertEqual(set(hub.games), {"ds", "gba"})
        unbound = hub.games["gba"][1]
        self.assertEqual(unbound.subtitle, "Hack")
        hub.action("r")
        self.assertEqual(hub.tab, "gba")
        hub.action("r")
        self.assertEqual(hub.tab, "ds")
        hub.action("l")
        self.assertEqual(hub.tab, "gba")

    def test_old_hacks_tab_in_state_falls_back(self):
        import library
        library.save_state(os.environ["POKEHUB_STATE"], {"tab": "hacks", "preset_applied": 1})
        self.assertEqual(self.ph.Hub().tab, "ds")

    def test_favourite_with_select_goes_first_and_stays(self):
        hub = self.ph.Hub()
        hub.action("down")                       # Platino
        hub.action("select")
        self.assertEqual(self.names(hub)[0], "Pokémon Platino")
        self.assertEqual(hub.current().name, "Pokémon Platino")
        self.assertEqual(self.names(self.ph.Hub(), "ds")[0], "Pokémon Platino")
        hub.action("select")
        self.assertEqual(self.names(hub)[0], "Pokémon Perla")

    def open_menu_item(self, hub, kind):
        hub.action("x")
        self.assertEqual(hub.screen, "menu")
        kinds = [k for k, _, _ in hub.menu_items(hub.menu_game)]
        for _ in range(kinds.index(kind)):
            hub.action("down")

    def test_hide_and_show_again(self):
        hub = self.ph.Hub()
        self.open_menu_item(hub, "hide")
        hub.action("a")
        self.assertEqual(hub.screen, "list")
        self.assertEqual(self.names(hub), ["Pokémon Platino", "Pokémon Renegade Platinum"])
        hub.action("y")
        for _ in range(5):
            hub.action("down")
        hub.action("right")                      # show hidden games
        hub.action("b")
        self.assertEqual(self.names(hub), ["Pokémon Perla", "Pokémon Platino", "Pokémon Renegade Platinum"])

    def test_every_gba_game_runs_in_mgba(self):
        """One GBA emulator: whatever ArchR's system.cfg says, PokéHub opens mGBA, and offers no other."""
        hub = self.ph.Hub()
        hub.action("r")
        for g in hub.games["gba"]:
            argv = hub.launch_command(g)["argv"]
            self.assertIn("--core=mgba", argv)
            self.assertIn("--emulator=retroarch", argv)
            self.assertEqual(hub.emu_label(g), "mGBA")
        hub.action("x")
        self.assertNotIn("emu", [k for k, _, _ in hub.menu_items(hub.menu_game)])

    def test_launch_backs_up_the_save_and_restore_brings_it_back(self):
        hub = self.ph.Hub()
        hub.action("down")                       # Platino, which has a save
        self.assertEqual(hub.action("a"), self.ph.EXIT_LAUNCH)
        with open(self.plat_save, "wb") as f:     # the game wrote something bad
            f.write(b"broken")
        hub = self.ph.Hub()
        self.assertEqual(hub.current().name, "Pokémon Platino")
        self.open_menu_item(hub, "backups")
        hub.action("a")
        self.assertEqual(hub.screen, "backups")
        self.assertEqual(len(hub.backups), 1)
        hub.action("a")
        self.assertEqual(hub.screen, "restore")
        hub.action("a")
        self.assertEqual(hub.screen, "menu")
        with open(self.plat_save, "rb") as f:
            self.assertEqual(f.read(), b"v1")
        self.assertEqual(len(hub.backup_list(hub.menu_game)), 2)   # "broken" was kept too

    def test_backup_now(self):
        hub = self.ph.Hub()
        hub.action("down")
        self.open_menu_item(hub, "backup_now")
        hub.action("a")
        self.assertIn("Copia guardada", hub.toast)
        hub.action("a")
        self.assertIn("ya es igual", hub.toast)

    def test_start_continues_the_last_game_from_any_tab(self):
        hub = self.ph.Hub()
        hub.action("down")
        hub.action("a")                          # Platino
        hub = self.ph.Hub()
        hub.action("r")                          # now on GBA
        self.assertEqual(hub.action("start"), self.ph.EXIT_LAUNCH)
        self.assertTrue(self.read_launch()["argv"][2].endswith("Platino (EUR).nds"))

    def test_start_without_history_plays_the_selected(self):
        hub = self.ph.Hub()
        self.assertEqual(hub.action("start"), self.ph.EXIT_LAUNCH)
        self.assertTrue(self.read_launch()["argv"][2].endswith("Perla (EUR).nds"))

    def test_low_battery_asks_first(self):
        self.ph.battery = lambda: (12, False)
        hub = self.ph.Hub()
        self.assertIsNone(hub.action("a"))
        self.assertEqual(hub.screen, "battery")
        self.assertFalse(os.path.exists(os.environ["POKEHUB_LAUNCH"]))
        hub.action("b")
        self.assertEqual(hub.screen, "list")
        hub.action("a")
        self.assertEqual(hub.action("a"), self.ph.EXIT_LAUNCH)

    def test_low_battery_but_charging_does_not_ask(self):
        self.ph.battery = lambda: (5, True)
        self.assertEqual(self.ph.Hub().action("a"), self.ph.EXIT_LAUNCH)

    def test_play_time_is_added_when_the_hub_comes_back(self):
        hub = self.ph.Hub()
        hub.action("down")
        hub.action("a")
        start = hub.state["running"]["start"]
        with open(os.environ["POKEHUB_ENDED"], "w") as f:
            f.write(str(start + 2 * 3600 + 600))
        hub = self.ph.Hub()
        g = hub.current()
        self.assertEqual(hub.state["play_time"][g.path], 2 * 3600 + 600)
        hub2 = self.ph.Hub()                       # counted once
        self.assertEqual(hub2.state["play_time"][g.path], 2 * 3600 + 600)

    def test_every_screen_draws(self):
        """Each screen's drawing code runs without errors (a recording stand-in for the renderer)."""
        class FakeGfx:
            def __getattr__(self, name):
                if name == "text_w":
                    return lambda s, *a, **k: 8 * len(s)
                if name in ("text", "hint"):
                    return lambda *a, **k: 40
                if name == "wrap":
                    return lambda s, *a, **k: [s]
                if name in ("icon", "picture", "accent"):
                    return lambda *a, **k: None
                return lambda *a, **k: None
        hub = self.ph.Hub()
        gx = FakeGfx()
        hub.action("down")
        hub.action("a")
        hub = self.ph.Hub()
        for steps in ([], ["y"], ["b"], ["b", "down", "a"], ["x"], ["x", "down", "a"], ["x", "down", "a", "a"],
                      ["y", "up", "a"]):
            h = self.ph.Hub()
            for s in steps:
                h.action(s)
            h.draw(gx)
        self.ph.battery = lambda: (10, False)
        h = self.ph.Hub()
        h.action("a")
        self.assertEqual(h.screen, "battery")
        h.draw(gx)
        self.ph.battery = lambda: (80, False)
        states = os.path.join(self.fd, "states")
        os.makedirs(states)
        open(os.path.join(states, "hack-pokemon-edicion-perla-eur.sav.state.auto-1-2"), "w").close()
        open(os.path.join(states, "pearl-es.sav.state.auto-1-2"), "w").close()
        open(os.path.join(states, "platinum-es.sav.state.auto-1-2"), "w").close()
        h = self.ph.Hub()
        h.action("a")
        self.assertEqual(h.screen, "resume")
        h.draw(gx)


class ResumeTests(HubBase):
    """With an auto-save state the hub asks: continue from it, or open at the game's own menu."""

    def setUp(self):
        super().setUp()
        self.states = os.path.join(self.fd, "states")
        os.makedirs(self.states)
        # Perla (APAS, not a hack) is first in the DS list; FullDex names its state after the save
        self.files = ["pearl-es.sav.state.auto-0a1b2c3d-67108864", "pearl-es.sav.state.auto-0a1b2c3d-67108864.save"]
        for n in self.files + ["platinum-es.sav.state.auto-ffff-1"]:
            with open(os.path.join(self.states, n), "w") as f:
                f.write(n)

    def launch_argv(self):
        with open(os.environ["POKEHUB_LAUNCH"]) as f:
            return json.load(f)["argv"]

    def test_asks_and_continue_keeps_the_state(self):
        hub = self.ph.Hub()
        self.assertEqual(hub.current().name, "Pokémon Perla")
        self.assertIsNone(hub.action("a"))
        self.assertEqual(hub.screen, "resume")
        self.assertEqual(hub.action("a"), self.ph.EXIT_LAUNCH)
        self.assertTrue(self.launch_argv()[2].endswith("Perla (EUR).nds"))
        self.assertEqual(sorted(os.listdir(self.states)), sorted(self.files + ["platinum-es.sav.state.auto-ffff-1"]))

    def test_game_menu_sets_the_state_aside(self):
        hub = self.ph.Hub()
        hub.action("a")
        hub.action("down")
        self.assertEqual(hub.action("a"), self.ph.EXIT_LAUNCH)
        self.assertEqual(os.listdir(self.states).count("platinum-es.sav.state.auto-ffff-1"), 1)
        self.assertFalse(any(n.startswith("pearl-es") for n in os.listdir(self.states)))
        aside = os.path.join(self.states, self.ph.ASIDE_DIR, "pokemon-edicion-perla-eur")
        self.assertEqual(sorted(os.listdir(aside)), sorted(self.files))
        # a second time there is nothing to ask: it opens straight away
        hub = self.ph.Hub()
        self.assertEqual(hub.current().name, "Pokémon Perla")
        self.assertEqual(hub.action("a"), self.ph.EXIT_LAUNCH)

    def test_b_cancels(self):
        hub = self.ph.Hub()
        hub.action("a")
        self.assertIsNone(hub.action("b"))
        self.assertEqual(hub.screen, "list")
        self.assertFalse(os.path.exists(os.environ["POKEHUB_LAUNCH"]))

    def test_options_and_cancel_item(self):
        hub = self.ph.Hub()
        self.assertEqual([l for _, l in hub.resume_items()], ["Continuar", "Menú del juego", "Cancelar"])
        hub.action("a")
        hub.action("up")                       # wraps to "Cancelar"
        self.assertIsNone(hub.action("a"))
        self.assertEqual(hub.screen, "list")
        self.assertFalse(os.path.exists(os.environ["POKEHUB_LAUNCH"]))
        self.assertEqual(len(os.listdir(self.states)), 3)

    def test_gba_uses_retroarch_states(self):
        gstates = os.path.join(self.tmp.name, "savestates", "gba")
        os.makedirs(gstates)
        for n in ("Pokemon Rubi.state.auto", "Pokemon Rubi.state.auto.png", "Pokemon Rubi 2.state.auto"):
            open(os.path.join(gstates, n), "w").close()
        hub = self.ph.Hub()
        hub.action("r")
        self.assertEqual(hub.current().name, "Pokémon Rubí")
        hub.action("a")
        self.assertEqual(hub.screen, "resume")
        hub.action("down")                     # "Menú del juego"
        self.assertEqual(hub.action("a"), self.ph.EXIT_LAUNCH)
        self.assertEqual(os.listdir(gstates).count("Pokemon Rubi 2.state.auto"), 1)
        self.assertFalse(os.path.exists(os.path.join(gstates, "Pokemon Rubi.state.auto")))
        self.assertEqual(self.launch_argv()[0], "/usr/bin/runemu.sh")


class RobustnessTests(HubBase):
    """What the code review looked for: damaged files, full card, odd input."""

    def test_damaged_state_file(self):
        with open(os.environ["POKEHUB_STATE"], "w") as f:
            f.write('{"favorites": "oops", "last_played": [1, 2], "play_time": {"/x": "bad", "/y": 5}, '
                    '"running": 7, "tab": 3, "hidden": [null, "/z"]}')
        hub = self.ph.Hub()
        self.assertEqual(hub.tab, "ds")
        self.assertEqual(hub.state.get("play_time"), {"/y": 5})
        self.assertEqual(hub.state.get("hidden"), ["/z"])
        self.assertNotIn("running", hub.state)
        self.assertEqual(hub.action("a"), self.ph.EXIT_LAUNCH)

    def test_unreadable_state_file(self):
        with open(os.environ["POKEHUB_STATE"], "wb") as f:
            f.write(b"\0\0\0{")
        self.assertEqual(len(self.ph.Hub().games["ds"]), 2)

    def test_launch_file_cannot_be_written(self):
        os.environ["POKEHUB_LAUNCH"] = os.path.join(self.tmp.name, "no", "such", "dir", "launch.json")
        self.ph = importlib.reload(self.ph)
        self.ph.battery = lambda: (80, False)
        hub = self.ph.Hub()
        self.assertIsNone(hub.action("a"))
        self.assertIn("No se pudo abrir", hub.toast)
        self.assertNotIn("running", hub.state)

    def test_backup_failure_does_not_block_the_game(self):
        os.environ["POKEHUB_BACKUPS"] = "/proc/pokehub-cannot-write-here"
        self.ph = importlib.reload(self.ph)
        self.ph.battery = lambda: (80, False)
        with open(os.path.join(self.fd, "saves", "pearl-es.sav"), "wb") as f:
            f.write(b"x")
        self.assertEqual(self.ph.Hub().action("a"), self.ph.EXIT_LAUNCH)

    def test_letter_jump(self):
        for n in ("Pokemon Esmeralda.gba", "Pokemon AshGray.gba", "Pokemon Gaia.gba"):
            open(os.path.join(self.tmp.name, "gba", n), "wb").close()
        hub = self.ph.Hub()
        hub.action("r")
        hub.state["order"] = "az"
        hub.load_games()
        self.assertEqual([g.name for g in hub.games["gba"]],
                         ["Pokémon AshGray", "Pokémon Esmeralda", "Pokémon Gaia", "Pokémon Rubí", "Pokémon Zafiro"])
        hub.action("r2")
        self.assertEqual(hub.current().name, "Pokémon Esmeralda")
        self.assertEqual(hub.letter, "E")
        hub.action("r2")
        hub.action("r2")
        self.assertEqual(hub.current().name, "Pokémon Rubí")
        hub.action("l2")
        self.assertEqual(hub.current().name, "Pokémon Gaia")

    def test_most_played_order_setting(self):
        hub = self.ph.Hub()
        hub.action("y")
        for _ in range(4):
            hub.action("down")
        hub.action("right")
        hub.action("right")
        self.assertEqual(hub.state["order"], "time")

    def test_button_test_screen(self):
        hub = self.ph.Hub()
        hub.action("y")
        hub.action("up")                     # the last row, wrapping around
        self.assertEqual(self.ph.SETTINGS[hub.set_sel]["key"], "buttons")
        hub.action("a")
        self.assertEqual(hub.screen, "buttons")
        # B is under test here: it must not leave the screen
        self.assertTrue(hub.on_button("b", True, "joystick: botón 0"))
        self.assertTrue(hub.on_button("b", False, "joystick: botón 0"))
        self.assertEqual(hub.screen, "buttons")
        self.assertIn("b", hub.seen)
        self.assertTrue(hub.on_button(None, True, "joystick: botón 11"))
        self.assertIn("sin asignar", hub.last_raw)
        hub.on_button("select", True, "")
        self.assertEqual(hub.screen, "buttons")
        hub.on_button("start", True, "")
        self.assertEqual(hub.screen, "settings")
        self.assertFalse(hub.on_button("a", True, ""))     # outside the test, buttons go the usual way


class ReadButtonsTests(unittest.TestCase):
    """How raw SDL events become buttons (the R36S may report its d-pad as buttons or as a hat)."""

    def setUp(self):
        import pokehub
        self.ph = pokehub
        self.sdl2 = pokehub.sdl2

    def ev(self, kind, **fields):
        e = self.sdl2.SDL_Event()
        e.type = kind
        for path, v in fields.items():
            obj = e
            parts = path.split("_")
            for p in parts[:-1]:
                obj = getattr(obj, p)
            setattr(obj, parts[-1], v)
        return e

    def test_hat(self):
        s = {}
        up = self.ev(self.sdl2.SDL_JOYHATMOTION, jhat_which=99, jhat_hat=0, jhat_value=self.sdl2.SDL_HAT_UP)
        self.assertEqual([(n, d) for n, d, _ in self.ph.read_buttons(up, s)], [("up", True)])
        mid = self.ev(self.sdl2.SDL_JOYHATMOTION, jhat_which=99, jhat_hat=0, jhat_value=0)
        self.assertEqual([(n, d) for n, d, _ in self.ph.read_buttons(mid, s)], [("up", False)])

    def test_trigger_axis(self):
        s = {}
        a = self.sdl2.SDL_CONTROLLER_AXIS_TRIGGERRIGHT
        press = self.ev(self.sdl2.SDL_CONTROLLERAXISMOTION, caxis_axis=a, caxis_value=32000)
        self.assertEqual([(n, d) for n, d, _ in self.ph.read_buttons(press, s)], [("r2", True)])
        half = self.ev(self.sdl2.SDL_CONTROLLERAXISMOTION, caxis_axis=a, caxis_value=15000)
        self.assertEqual(self.ph.read_buttons(half, s), [])        # in the dead zone: no change
        rel = self.ev(self.sdl2.SDL_CONTROLLERAXISMOTION, caxis_axis=a, caxis_value=0)
        self.assertEqual([(n, d) for n, d, _ in self.ph.read_buttons(rel, s)], [("r2", False)])

    def test_stick_up_then_down(self):
        s = {}
        a = self.sdl2.SDL_CONTROLLER_AXIS_LEFTY
        self.ph.read_buttons(self.ev(self.sdl2.SDL_CONTROLLERAXISMOTION, caxis_axis=a, caxis_value=-30000), s)
        out = self.ph.read_buttons(self.ev(self.sdl2.SDL_CONTROLLERAXISMOTION, caxis_axis=a, caxis_value=30000), s)
        self.assertEqual([(n, d) for n, d, _ in out], [("up", False), ("down", True)])

    def test_raw_joystick_button(self):
        e = self.ev(self.sdl2.SDL_JOYBUTTONDOWN, jbutton_which=99, jbutton_button=6)
        self.assertEqual([(n, d) for n, d, _ in self.ph.read_buttons(e, {})], [("l2", True)])


if __name__ == "__main__":
    unittest.main()


class DsEmulatorTests(HubBase):
    """X menu → Emulador switches a DS game between FullDex and DraStic (ArchR's runemu.sh)."""

    def open_emu_item(self, hub):
        hub.action("x")
        kinds = [k for k, _, _ in hub.menu_items(hub.menu_game)]
        hub.menu_sel = kinds.index("emu")

    def test_switch_to_drastic_and_back(self):
        hub = self.ph.Hub()
        g = hub.current()
        self.open_emu_item(hub)
        hub.action("a")
        self.assertEqual(hub.emu_label(g), "DraStic")
        hub.action("b")
        self.assertEqual(hub.action("a"), self.ph.EXIT_LAUNCH)
        with open(os.environ["POKEHUB_LAUNCH"]) as f:
            argv = json.load(f)["argv"]
        self.assertEqual(argv[:2], ["/usr/bin/runemu.sh", g.path])
        self.assertIn("-Pnds", argv)
        self.assertIn("--emulator=drastic", argv)
        # remembered across starts; switching back removes the entry
        hub = self.ph.Hub()
        hub.select_path(g.path)
        self.assertEqual(hub.emu_label(hub.current()), "DraStic")
        self.open_emu_item(hub)
        hub.action("a")
        self.assertEqual(hub.emu_label(hub.current()), "FullDex")
        self.assertEqual(hub.state.get("ds_emulator"), {})

    def test_gba_has_no_emulator_item(self):
        hub = self.ph.Hub()
        hub.action("r")
        hub.action("x")
        self.assertNotIn("emu", [k for k, _, _ in hub.menu_items(hub.menu_game)])

    def test_drastic_save_is_backed_up(self):
        hub = self.ph.Hub()
        g = hub.current()
        hub.state["ds_emulator"] = {g.path: "drastic"}
        nds = os.path.join(self.tmp.name, "nds")
        os.makedirs(nds)
        dsv = os.path.join(nds, os.path.splitext(os.path.basename(g.path))[0] + ".dsv")
        with open(dsv, "wb") as f:
            f.write(b"save")
        self.assertEqual(hub.save_paths(g), [dsv])
        hub.choose(g)
        self.assertEqual(len(hub.backup_list(g)), 1)

    def test_bad_values_in_state_are_dropped(self):
        st = self.ph.sane_state({"ds_emulator": {"/a.nds": "drastic", "/b.nds": "x", 3: "drastic"}})
        self.assertEqual(st["ds_emulator"], {"/a.nds": "drastic"})
