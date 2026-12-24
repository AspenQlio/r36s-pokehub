"""The part of SDL2, SDL2_image, SDL2_ttf and SDL2_mixer that PokéHub uses, bound with ctypes.

PySDL2 (app/vendor) binds more than a thousand functions at import, and on the R36S that alone took about two
seconds of every start. This module binds only what PokéHub calls. The names, types and values are PySDL2's, so
pokehub.py works the same with either; tests/test_sdlmin.py checks them against PySDL2. If this module cannot load,
pokehub.py falls back to PySDL2.
"""
import ctypes
import os
from ctypes import POINTER, Structure, Union, c_char_p, c_float, c_int, c_ubyte, c_uint, c_ushort, c_void_p

Uint8, Uint16, Uint32, Sint16, Sint32 = ctypes.c_uint8, ctypes.c_uint16, ctypes.c_uint32, ctypes.c_int16, ctypes.c_int32


def _load(stem):
    """Opens lib<stem>: first in PYSDL2_DLL_PATH (ArchR keeps them in /usr/lib), then where the system looks."""
    names = ["lib%s-2.0.so.0" % stem, "lib%s-2.0.so" % stem, "lib%s.so" % stem]
    folder = os.environ.get("PYSDL2_DLL_PATH")
    tries = ([os.path.join(folder, n) for n in names] if folder else []) + names
    errors = []
    for path in tries:
        try:
            return ctypes.CDLL(path)
        except OSError as e:
            errors.append(str(e))
    raise OSError("no se encontró lib%s: %s" % (stem, "; ".join(errors[-2:])))


def _bind(lib, name, args, ret):
    f = getattr(lib, name)
    f.argtypes = args
    f.restype = ret
    globals()[name] = f
    return f


# ---- structures (the same layout as SDL's headers and PySDL2) ----

class SDL_version(Structure):
    _fields_ = [("major", Uint8), ("minor", Uint8), ("patch", Uint8)]


class SDL_Rect(Structure):
    _fields_ = [("x", c_int), ("y", c_int), ("w", c_int), ("h", c_int)]


class SDL_FPoint(Structure):
    _fields_ = [("x", c_float), ("y", c_float)]


class SDL_Color(Structure):
    _fields_ = [("r", Uint8), ("g", Uint8), ("b", Uint8), ("a", Uint8)]

    def __init__(self, r=255, g=255, b=255, a=255):
        super().__init__(r, g, b, a)


class SDL_Vertex(Structure):
    _fields_ = [("position", SDL_FPoint), ("color", SDL_Color), ("tex_coord", SDL_FPoint)]


class SDL_Surface(Structure):
    _fields_ = [("flags", Uint32), ("format", c_void_p), ("w", c_int), ("h", c_int), ("pitch", c_int),
                ("pixels", c_void_p), ("userdata", c_void_p), ("locked", c_int), ("list_blitmap", c_void_p),
                ("clip_rect", SDL_Rect), ("map", c_void_p), ("refcount", c_int)]


class SDL_RendererInfo(Structure):
    _fields_ = [("name", c_char_p), ("flags", Uint32), ("num_texture_formats", Uint32),
                ("texture_formats", Uint32 * 16), ("max_texture_width", c_int), ("max_texture_height", c_int)]


class SDL_JoystickGUID(Structure):
    _fields_ = [("data", Uint8 * 16)]


class SDL_Keysym(Structure):
    _fields_ = [("scancode", c_int), ("sym", Sint32), ("mod", Uint16), ("unused", Uint32)]


class SDL_KeyboardEvent(Structure):
    _fields_ = [("type", Uint32), ("timestamp", Uint32), ("windowID", Uint32), ("state", Uint8), ("repeat", Uint8),
                ("padding2", Uint8), ("padding3", Uint8), ("keysym", SDL_Keysym)]


class SDL_JoyHatEvent(Structure):
    _fields_ = [("type", Uint32), ("timestamp", Uint32), ("which", Sint32), ("hat", Uint8), ("value", Uint8),
                ("padding1", Uint8), ("padding2", Uint8)]


class SDL_JoyButtonEvent(Structure):
    _fields_ = [("type", Uint32), ("timestamp", Uint32), ("which", Sint32), ("button", Uint8), ("state", Uint8),
                ("padding1", Uint8), ("padding2", Uint8)]


class SDL_ControllerAxisEvent(Structure):
    _fields_ = [("type", Uint32), ("timestamp", Uint32), ("which", Sint32), ("axis", Uint8), ("padding1", Uint8),
                ("padding2", Uint8), ("padding3", Uint8), ("value", Sint16), ("padding4", Uint16)]


class SDL_ControllerButtonEvent(Structure):
    _fields_ = [("type", Uint32), ("timestamp", Uint32), ("which", Sint32), ("button", Uint8), ("state", Uint8),
                ("padding1", Uint8), ("padding2", Uint8)]


class SDL_Event(Union):
    # SDL's union is 56 bytes; only the members PokéHub reads are named.
    _fields_ = [("type", Uint32), ("key", SDL_KeyboardEvent), ("jhat", SDL_JoyHatEvent),
                ("jbutton", SDL_JoyButtonEvent), ("caxis", SDL_ControllerAxisEvent),
                ("cbutton", SDL_ControllerButtonEvent), ("padding", Uint8 * 56)]


# ---- constants ----

SDL_INIT_AUDIO = 0x10
SDL_INIT_VIDEO = 0x20
SDL_INIT_JOYSTICK = 0x200
SDL_INIT_GAMECONTROLLER = 0x2000
SDL_DISABLE = 0

SDL_QUIT = 0x100
SDL_WINDOWEVENT = 0x200
SDL_KEYDOWN = 0x300
SDL_KEYUP = 0x301
SDL_JOYHATMOTION = 0x602
SDL_JOYBUTTONDOWN = 0x603
SDL_JOYBUTTONUP = 0x604
SDL_JOYDEVICEADDED = 0x605
SDL_CONTROLLERAXISMOTION = 0x650
SDL_CONTROLLERBUTTONDOWN = 0x651
SDL_CONTROLLERBUTTONUP = 0x652
SDL_CONTROLLERDEVICEADDED = 0x653
SDL_RENDER_TARGETS_RESET = 0x2000
SDL_RENDER_DEVICE_RESET = 0x2001

SDL_HAT_UP, SDL_HAT_RIGHT, SDL_HAT_DOWN, SDL_HAT_LEFT = 1, 2, 4, 8

SDL_CONTROLLER_AXIS_LEFTY = 1
SDL_CONTROLLER_AXIS_TRIGGERLEFT = 4
SDL_CONTROLLER_AXIS_TRIGGERRIGHT = 5
SDL_CONTROLLER_BUTTON_A = 0
SDL_CONTROLLER_BUTTON_B = 1
SDL_CONTROLLER_BUTTON_X = 2
SDL_CONTROLLER_BUTTON_Y = 3
SDL_CONTROLLER_BUTTON_BACK = 4
SDL_CONTROLLER_BUTTON_START = 6
SDL_CONTROLLER_BUTTON_LEFTSHOULDER = 9
SDL_CONTROLLER_BUTTON_RIGHTSHOULDER = 10
SDL_CONTROLLER_BUTTON_DPAD_UP = 11
SDL_CONTROLLER_BUTTON_DPAD_DOWN = 12
SDL_CONTROLLER_BUTTON_DPAD_LEFT = 13
SDL_CONTROLLER_BUTTON_DPAD_RIGHT = 14

_SCANCODE_MASK = 1 << 30
SDLK_BACKSPACE, SDLK_TAB, SDLK_RETURN, SDLK_ESCAPE, SDLK_SPACE = 8, 9, 13, 27, 32
SDLK_1, SDLK_3 = ord("1"), ord("3")
SDLK_a, SDLK_c, SDLK_e, SDLK_q, SDLK_s = ord("a"), ord("c"), ord("e"), ord("q"), ord("s")
SDLK_v, SDLK_x, SDLK_y, SDLK_z = ord("v"), ord("x"), ord("y"), ord("z")
SDLK_PAGEUP = 75 | _SCANCODE_MASK
SDLK_PAGEDOWN = 78 | _SCANCODE_MASK
SDLK_RIGHT = 79 | _SCANCODE_MASK
SDLK_LEFT = 80 | _SCANCODE_MASK
SDLK_DOWN = 81 | _SCANCODE_MASK
SDLK_UP = 82 | _SCANCODE_MASK

SDL_WINDOWPOS_CENTERED = 0x2FFF0000
SDL_WINDOW_SHOWN = 0x4
SDL_WINDOW_RESIZABLE = 0x20
SDL_WINDOW_FULLSCREEN_DESKTOP = 0x1001
SDL_RENDERER_SOFTWARE = 1
SDL_RENDERER_ACCELERATED = 2
SDL_RENDERER_PRESENTVSYNC = 4
SDL_BLENDMODE_BLEND = 1
SDL_ScaleModeNearest = 0
SDL_PIXELFORMAT_ARGB8888 = 372645892
SDL_PIXELFORMAT_RGBA32 = 376840196      # ABGR8888 on little-endian, like the R36S and the laptop

AUDIO_S16SYS = 0x8010                   # AUDIO_S16LSB on little-endian
IMG_INIT_JPG = 1
IMG_INIT_PNG = 2

# ---- functions ----
# Window, renderer, texture, font, chunk, music, controller and joystick are opaque handles: c_void_p.

_P = c_void_p
_SURF = POINTER(SDL_Surface)
_RECT = POINTER(SDL_Rect)

_sdl = _load("SDL2")
for _name, _args, _ret in [
    ("SDL_Init", [Uint32], c_int),
    ("SDL_InitSubSystem", [Uint32], c_int),
    ("SDL_QuitSubSystem", [Uint32], None),
    ("SDL_Quit", [], None),
    ("SDL_GetError", [], c_char_p),
    ("SDL_SetHint", [c_char_p, c_char_p], c_int),
    ("SDL_GetVersion", [POINTER(SDL_version)], None),
    ("SDL_Delay", [Uint32], None),
    ("SDL_ShowCursor", [c_int], c_int),
    ("SDL_GetCurrentVideoDriver", [], c_char_p),
    ("SDL_GetCurrentAudioDriver", [], c_char_p),
    ("SDL_CreateWindow", [c_char_p, c_int, c_int, c_int, c_int, Uint32], _P),
    ("SDL_DestroyWindow", [_P], None),
    ("SDL_CreateRenderer", [_P, c_int, Uint32], _P),
    ("SDL_DestroyRenderer", [_P], None),
    ("SDL_GetRendererInfo", [_P, POINTER(SDL_RendererInfo)], c_int),
    ("SDL_RenderSetLogicalSize", [_P, c_int, c_int], c_int),
    ("SDL_SetRenderDrawBlendMode", [_P, c_int], c_int),
    ("SDL_SetRenderDrawColor", [_P, c_ubyte, c_ubyte, c_ubyte, c_ubyte], c_int),
    ("SDL_RenderFillRect", [_P, _RECT], c_int),
    ("SDL_RenderCopy", [_P, _P, _RECT, _RECT], c_int),
    ("SDL_RenderGeometry", [_P, _P, POINTER(SDL_Vertex), c_int, POINTER(c_int), c_int], c_int),
    ("SDL_RenderSetClipRect", [_P, _RECT], c_int),
    ("SDL_RenderPresent", [_P], None),
    ("SDL_RenderReadPixels", [_P, _RECT, Uint32, c_void_p, c_int], c_int),
    ("SDL_CreateTextureFromSurface", [_P, _SURF], _P),
    ("SDL_DestroyTexture", [_P], None),
    ("SDL_SetTextureScaleMode", [_P, c_int], c_int),
    ("SDL_CreateRGBSurfaceWithFormat", [Uint32, c_int, c_int, c_int, Uint32], _SURF),
    ("SDL_CreateRGBSurfaceWithFormatFrom", [c_void_p, c_int, c_int, c_int, c_int, Uint32], _SURF),
    ("SDL_ConvertSurfaceFormat", [_SURF, Uint32, Uint32], _SURF),
    ("SDL_SoftStretchLinear", [_SURF, _RECT, _SURF, _RECT], c_int),
    ("SDL_FreeSurface", [_SURF], None),
    ("SDL_PollEvent", [POINTER(SDL_Event)], c_int),
    ("SDL_WaitEventTimeout", [POINTER(SDL_Event), c_int], c_int),
    ("SDL_GetKeyName", [Sint32], c_char_p),
    ("SDL_NumJoysticks", [], c_int),
    ("SDL_IsGameController", [c_int], c_int),
    ("SDL_GameControllerOpen", [c_int], _P),
    ("SDL_GameControllerClose", [_P], None),
    ("SDL_JoystickOpen", [c_int], _P),
    ("SDL_JoystickClose", [_P], None),
    ("SDL_JoystickNameForIndex", [c_int], c_char_p),
    ("SDL_JoystickGetDeviceGUID", [c_int], SDL_JoystickGUID),
    ("SDL_JoystickGetGUIDString", [SDL_JoystickGUID, c_char_p, c_int], None),
]:
    _bind(_sdl, _name, _args, _ret)

_img = _load("SDL2_image")
_bind(_img, "IMG_Init", [c_int], c_int)
_bind(_img, "IMG_Quit", [], None)
_bind(_img, "IMG_Load", [c_char_p], _SURF)
_bind(_img, "IMG_SavePNG", [_SURF, c_char_p], c_int)

_ttf = _load("SDL2_ttf")
_bind(_ttf, "TTF_Init", [], c_int)
_bind(_ttf, "TTF_Quit", [], None)
_bind(_ttf, "TTF_OpenFont", [c_char_p, c_int], _P)
_bind(_ttf, "TTF_CloseFont", [_P], None)
_bind(_ttf, "TTF_SizeUTF8", [_P, c_char_p, POINTER(c_int), POINTER(c_int)], c_int)
_bind(_ttf, "TTF_RenderUTF8_Blended", [_P, c_char_p, SDL_Color], _SURF)
TTF_GetError = SDL_GetError             # noqa: F821 -- bound above; SDL_ttf's error is SDL's error

del _name, _args, _ret


class _Mixer:
    """SDL2_mixer, opened when the sound starts (after the first screen), not at import."""

    def __init__(self):
        lib = _load("SDL2_mixer")
        b = lambda name, args, ret: setattr(self, name, _bind(lib, name, args, ret))  # noqa: E731
        b("Mix_OpenAudio", [c_int, c_ushort, c_int, c_int], c_int)
        b("Mix_CloseAudio", [], None)
        b("Mix_Quit", [], None)
        b("Mix_AllocateChannels", [c_int], c_int)
        b("Mix_LoadMUS", [c_char_p], _P)
        b("Mix_FreeMusic", [_P], None)
        b("Mix_FreeChunk", [_P], None)
        b("Mix_Volume", [c_int, c_int], c_int)
        b("Mix_VolumeChunk", [_P, c_int], c_int)
        b("Mix_VolumeMusic", [c_int], c_int)
        b("Mix_FadeInMusic", [_P, c_int, c_int], c_int)
        b("Mix_FadeOutMusic", [c_int], c_int)
        b("Mix_HaltMusic", [], c_int)
        b("Mix_HaltChannel", [c_int], c_int)
        b("Mix_Playing", [c_int], c_int)
        self.Mix_GetError = SDL_GetError    # noqa: F821
        # Mix_LoadWAV and Mix_PlayChannel are real functions since SDL_mixer 2.6 (ArchR has 2.8); before, macros.
        if hasattr(lib, "Mix_LoadWAV"):
            b("Mix_LoadWAV", [c_char_p], _P)
        else:
            rw = _bind(_sdl, "SDL_RWFromFile", [c_char_p, c_char_p], c_void_p)
            load_rw = _bind(lib, "Mix_LoadWAV_RW", [c_void_p, c_int], _P)
            self.Mix_LoadWAV = lambda path: load_rw(rw(path, b"rb"), 1)
        if hasattr(lib, "Mix_PlayChannel"):
            b("Mix_PlayChannel", [c_int, _P, c_int], c_int)
        else:
            timed = _bind(lib, "Mix_PlayChannelTimed", [c_int, _P, c_int, c_int], c_int)
            self.Mix_PlayChannel = lambda ch, chunk, loops: timed(ch, chunk, loops, -1)


_mixer = None


def mixer():
    """The SDL2_mixer functions (Mix_*), loaded on first use."""
    global _mixer
    if _mixer is None:
        _mixer = _Mixer()
    return _mixer
