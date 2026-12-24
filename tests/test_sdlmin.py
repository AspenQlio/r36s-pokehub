"""app/sdlmin.py must match PySDL2 (app/vendor) for every name PokéHub uses: values, struct layouts, C signatures."""
import ctypes
import os
import re
import sys
import unittest

HERE = os.path.dirname(__file__)
APP = os.path.join(HERE, "..", "app")
sys.path.insert(0, APP)
sys.path.insert(0, os.path.join(APP, "vendor"))

try:
    import sdlmin
    import sdl2
    from sdl2 import sdlimage, sdlmixer, sdlttf
    HAVE_SDL = True
except Exception:          # no SDL libraries on this machine
    HAVE_SDL = False


def used_names():
    """Every sdl2./sdlimage./sdlttf./sdlmixer. name in PokéHub's code, plus the Mix_* calls sound.py makes."""
    names = set()
    for f in ("pokehub.py", "sound.py"):
        src = open(os.path.join(APP, f), encoding="utf-8").read()
        names |= set(re.findall(r"\b(?:sdl2|sdlimage|sdlttf|sdlmixer)\.((?:SDL|SDLK|IMG|TTF|Mix|AUDIO)_?\w+)", src))
        names |= set(re.findall(r"\b(?:self\.sdl|self\.mix|m)\.((?:SDL|Mix)_\w+)", src))
    return names


def opaque(t):
    """A pointer to a struct PokéHub never looks into (sdlmin does not define it) counts as c_void_p."""
    return t is ctypes.c_void_p or (t is not None and t.__name__.startswith("LP_") and
                                    not hasattr(sdlmin, t._type_.__name__))


def same_type(a, b):
    if a is b:
        return True
    if opaque(a) and opaque(b):
        return True
    if a is None or b is None:
        return False
    if a.__name__.startswith("LP_") and b.__name__.startswith("LP_"):
        return same_type(a._type_, b._type_)
    if issubclass(a, (ctypes.Structure, ctypes.Union)) and issubclass(b, (ctypes.Structure, ctypes.Union)):
        return a.__name__ == b.__name__ and ctypes.sizeof(a) == ctypes.sizeof(b)
    return ctypes.sizeof(a) == ctypes.sizeof(b) and a._type_ == b._type_


@unittest.skipUnless(HAVE_SDL, "no SDL libraries")
class SdlMinTests(unittest.TestCase):

    def pysdl(self, name):
        for m in (sdl2, sdlimage, sdlttf, sdlmixer):
            if hasattr(m, name):
                o = getattr(m, name)
                under = getattr(m, "_ctypes", {}).get(name) if hasattr(getattr(m, "_ctypes", None), "get") else None
                return under if under is not None else o
        raise AssertionError("PySDL2 has no %s" % name)

    def mine(self, name):
        if name.startswith("Mix_"):
            return getattr(sdlmin.mixer(), name)
        return getattr(sdlmin, name)

    def test_every_name_is_there_and_matches(self):
        names = used_names()
        self.assertGreater(len(names), 100)
        for n in sorted(names):
            with self.subTest(name=n):
                ref, got = self.pysdl(n), self.mine(n)
                if isinstance(ref, int):
                    self.assertEqual(got, ref)
                elif isinstance(ref, type):
                    self.assertEqual(ctypes.sizeof(got), ctypes.sizeof(ref))
                elif hasattr(ref, "argtypes") and hasattr(got, "argtypes"):
                    ra, ga = ref.argtypes or [], got.argtypes or []
                    self.assertEqual(len(ga), len(ra))
                    for i, (x, y) in enumerate(zip(ra, ga)):
                        self.assertTrue(same_type(x, y), "argumento %d: %s / %s" % (i, x, y))
                    self.assertTrue(same_type(ref.restype, got.restype), "%s / %s" % (ref.restype, got.restype))
                else:
                    self.assertTrue(callable(got))

    def test_struct_fields_sit_where_pysdl2_puts_them(self):
        def check(mine, ref, path):
            self.assertEqual(ctypes.sizeof(mine), ctypes.sizeof(ref), path)
            ref_fields = {f[0]: f[1] for f in ref._fields_}
            for f in mine._fields_:
                name, t = f[0], f[1]
                if name.startswith("padding") or name == "unused":
                    continue
                self.assertIn(name, ref_fields, path)
                self.assertEqual(getattr(mine, name).offset, getattr(ref, name).offset, path + "." + name)
                if isinstance(t, type) and issubclass(t, (ctypes.Structure, ctypes.Union)):
                    check(t, ref_fields[name], path + "." + name)

        for n in ("SDL_Event", "SDL_Surface", "SDL_RendererInfo", "SDL_Vertex", "SDL_Rect", "SDL_Color",
                  "SDL_FPoint", "SDL_version", "SDL_JoystickGUID"):
            with self.subTest(struct=n):
                check(getattr(sdlmin, n), getattr(sdl2, n), n)

    def test_event_round_trip(self):
        e = sdlmin.SDL_Event()
        e.type = sdlmin.SDL_CONTROLLERAXISMOTION
        e.caxis.axis = 5
        e.caxis.value = -30000
        ref = sdl2.SDL_Event.from_buffer_copy(bytes(e))
        self.assertEqual((ref.type, ref.caxis.axis, ref.caxis.value), (sdl2.SDL_CONTROLLERAXISMOTION, 5, -30000))

    def test_color_defaults_and_surface_access(self):
        self.assertEqual(tuple(sdlmin.SDL_Color(1, 2, 3)._fields_[i][0] for i in range(4)), ("r", "g", "b", "a"))
        self.assertEqual(sdlmin.SDL_Color(1, 2, 3).a, 255)
        s = sdlmin.SDL_CreateRGBSurfaceWithFormat(0, 7, 5, 32, sdlmin.SDL_PIXELFORMAT_RGBA32)
        self.assertTrue(s)
        self.assertEqual((s.contents.w, s.contents.h, s.contents.pitch), (7, 5, 28))
        sdlmin.SDL_FreeSurface(s)


if __name__ == "__main__":
    unittest.main()
