"""Menu sounds and background music with SDL_mixer. Any failure leaves PokéHub silent, never stopped."""
import os

SOUND_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "sounds")
CUES = ("move", "tab", "open", "back", "ok", "launch")
MUSIC_VOLUME = 44          # of 128: soft, under the menu sounds
SFX_VOLUME = 96
# Drivers that play through ArchR's sound server: the console's volume (pactl) already applies to them.
SERVER_DRIVERS = ("pulseaudio", "pipewire")


def volume_factor(system_volume, driver):
    """How much of PokéHub's own volume to use, given ArchR's volume (audio.volume, 0-100, or None) and the SDL audio
    driver. At 0 always silent; through the sound server the console's volume already applies, so full; on any
    other driver (ALSA straight to the chip) PokéHub follows the console's volume itself."""
    if system_volume is None:
        return 1.0
    v = max(0, min(100, system_volume))
    if v == 0:
        return 0.0
    if driver in SERVER_DRIVERS:
        return 1.0
    return v / 100.0


class Sound:
    def __init__(self, log=print, sdl=None):
        self.log = log
        self.sdl_min = sdl          # app/sdlmin when PokéHub runs on it; None: PySDL2
        self.ok = False
        self.chunks = {}
        self.music = None
        self.mix = None
        self.sfx_on = True
        self.music_on = True
        self.playing = False
        self.driver = ""
        self.factor = 1.0
        self.logged_volume = None

    def open(self):
        try:
            if self.sdl_min is not None:
                sdl2, sdlmixer = self.sdl_min, self.sdl_min.mixer()
            else:
                import sdl2
                from sdl2 import sdlmixer
        except Exception as e:                  # no SDL_mixer library: silent
            self.log("audio: sin SDL_mixer (%s)" % e)
            return False
        self.sdl, self.mix = sdl2, sdlmixer
        if sdl2.SDL_InitSubSystem(sdl2.SDL_INIT_AUDIO) != 0:
            self.log("audio: %s" % sdl2.SDL_GetError().decode(errors="replace"))
            return False
        if sdlmixer.Mix_OpenAudio(22050, sdl2.AUDIO_S16SYS, 2, 1024) != 0:
            self.log("audio: %s" % sdlmixer.Mix_GetError().decode(errors="replace"))
            sdl2.SDL_QuitSubSystem(sdl2.SDL_INIT_AUDIO)
            return False
        sdlmixer.Mix_AllocateChannels(4)
        for name in CUES:
            c = sdlmixer.Mix_LoadWAV(os.path.join(SOUND_DIR, name + ".wav").encode())
            if c:
                sdlmixer.Mix_VolumeChunk(c, SFX_VOLUME)
                self.chunks[name] = c
        self.music = sdlmixer.Mix_LoadMUS(os.path.join(SOUND_DIR, "music.wav").encode()) or None
        sdlmixer.Mix_VolumeMusic(MUSIC_VOLUME)
        self.ok = True
        drv = sdl2.SDL_GetCurrentAudioDriver()
        self.driver = drv.decode(errors="replace") if drv else "?"
        self.log("audio: %s, %d sonidos, música %s" % (self.driver, len(self.chunks), "sí" if self.music else "no"))
        self._volumes()
        return True

    def set_system_volume(self, system_volume):
        """Follows the console's volume (see volume_factor)."""
        self.factor = volume_factor(system_volume, self.driver)
        if self.logged_volume != (system_volume, self.factor):
            self.logged_volume = (system_volume, self.factor)
            self.log("volumen de la consola: %s -> PokéHub al %d%%" % (
                "?" if system_volume is None else system_volume, round(self.factor * 100)))
        self._volumes()

    def _volumes(self):
        if not self.ok:
            return
        self.mix.Mix_VolumeMusic(int(MUSIC_VOLUME * self.factor))
        self.mix.Mix_Volume(-1, int(128 * self.factor))

    def apply(self, sfx_on, music_on):
        self.sfx_on, self.music_on = sfx_on, music_on
        if not self.ok or not self.music:
            return
        if music_on and not self.playing:
            self.mix.Mix_FadeInMusic(self.music, -1, 1200)
            self.playing = True
        elif not music_on and self.playing:
            self.mix.Mix_FadeOutMusic(300)
            self.playing = False

    def play(self, name):
        if self.ok and self.sfx_on and self.factor > 0 and name in self.chunks:
            self.mix.Mix_PlayChannel(-1, self.chunks[name], 0)

    def busy(self):
        return bool(self.ok and self.mix.Mix_Playing(-1))

    def close(self, fade_ms=0):
        """Frees the audio device before a game starts."""
        if not self.ok:
            return
        self.ok = False
        m = self.mix
        if fade_ms and self.playing:
            m.Mix_FadeOutMusic(fade_ms)
            self.sdl.SDL_Delay(fade_ms)
        m.Mix_HaltMusic()
        m.Mix_HaltChannel(-1)
        if self.music:
            m.Mix_FreeMusic(self.music)
        for c in self.chunks.values():
            m.Mix_FreeChunk(c)
        self.chunks, self.music = {}, None
        m.Mix_CloseAudio()
        m.Mix_Quit()
        self.sdl.SDL_QuitSubSystem(self.sdl.SDL_INIT_AUDIO)
