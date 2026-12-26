# r36s-pokehub

Launcher para la R36S con ArchR que junta en una sola pantalla los juegos de
Pokémon de GBA y DS. Está hecho para 640×480 y para el mando de la consola. Se
abre desde **Ports** o directamente al encender.

![PokéHub en la R36S](app/assets/pokehub-preview.png)

- **DS**: abre FullDex directamente en el juego elegido. Muestra el título en
  español y el ícono que trae la ROM.
- **GBA**: abre cada juego con RetroArch + mGBA, que incluye el reloj que piden
  hacks como Unbound.
- Los hacks van en la lista de su consola, con la etiqueta "Hack".

> **Aviso:** no incluye juegos, BIOS ni FullDex. PokéHub solo lista y abre lo
> que ya tengas en la tarjeta. Es un proyecto personal sin relación con
> Nintendo, Game Freak ni The Pokémon Company.

## Requisitos

- R36S (RK3326) con [ArchR](https://github.com/archr-linux/Arch-R).
- FullDex en `roms/ports/fulldex/`, con sus ROMs en `roms/ports/fulldex/roms/`.
- ROMs de GBA en `roms/gba/`. Las portadas se toman del `gamelist.xml` de
  EmulationStation o de `roms/gba/images/`.

Python 3 y SDL2 (ttf, image y mixer) ya vienen en ArchR. PokéHub usa
`app/sdlmin.py`, que carga solo las funciones de SDL que necesita. Si falla, usa
PySDL2, que va incluido en `app/vendor/`.

## Instalación

Con la partición `STORAGE` de la tarjeta montada:

```sh
tools/install_into.sh /ruta/a/STORAGE
```

El script copia `PokeHub.sh` y la carpeta `pokehub/` en `roms/ports/` y agrega
una entrada en la lista de Ports. No modifica ROMs, partidas, FullDex ni la
configuración de EmulationStation.

| Script | Uso |
| --- | --- |
| `tools/install_into.sh STORAGE` | Instala o actualiza. Conserva `state.json` y `cache.json` |
| `tools/uninstall_from.sh STORAGE` | Desinstala. Las copias de partidas en `pokehub/backups/` se quedan |
| `tools/boot.sh STORAGE on\|off` | Enciende la consola en PokéHub (usa `global.bootgame.*` de `system.cfg`) |
| `tools/es_mgba.sh STORAGE` | Deja mGBA como emulador de GBA también en EmulationStation |

`boot.sh` y `es_mgba.sh` guardan una copia de `system.cfg` antes de cambiarlo
(`system.cfg.pre-boot` / `system.cfg.pre-mgba`).

### `tools/deploy.sh`

Instala desde WSL sin sacar nada a mano: Windows lee la partición, WSL instala
en esa copia y la revisa con `e2fsck`, y Windows escribe de vuelta solo los
bloques de 4 MB que cambiaron. Pide un solo permiso de administrador.

> **Aviso:** está atado a un equipo concreto. El disco, el lector, el tamaño
> de la tarjeta y el offset de la partición van fijos al inicio de
> `tools/deploy.ps1`. Si no coinciden, el script se detiene sin escribir. Para
> usarlo en otro equipo hay que ajustar esos valores.

Acepta `--boot`, `--no-boot`, `--es-mgba` y `--uninstall`. Con
`DEPLOY_DRY=1` hace todo excepto escribir en la tarjeta.

## Controles

| Botón | Acción |
| --- | --- |
| ↑ ↓ | Elegir juego (mantener para avanzar rápido) |
| A | Jugar |
| Start | Continuar el último juego |
| L / R | Cambiar entre DS y GBA |
| L2 / R2 | Letra anterior / siguiente |
| X | Opciones del juego: favorito, copias de la partida, ocultar |
| Select | Marcar o quitar favorito |
| Y | Ajustes |
| B | Salir a EmulationStation o apagar la consola |

## Qué hace además

- **Copias de la partida**: antes de abrir un juego guarda una copia de la
  partida si cambió, y mantiene las 5 últimas. Se restauran desde Opciones.
- **Continuar o menú del juego**: si el emulador tiene un auto-save del juego,
  pregunta si seguir donde quedaste o abrir en el menú del propio juego
  (Continuar / Nueva partida). Con "Menú del juego" el auto-save se aparta a
  `pokehub-aparte/` dentro de la carpeta de estados; la partida guardada no se toca.
- **Emulador de DS por juego** (X → Emulador): FullDex o DraStic. FullDex no
  trae datos para HeartGold/SoulSilver y sus hacks (Sacred Gold) van lentos;
  DraStic los mueve a velocidad completa. Cada emulador guarda su propia
  partida (DraStic en `roms/nds/<juego>.dsv`).
- **Tiempo jugado y última partida** en la lista y en la tarjeta del juego.
- **Batería baja** (15 % o menos sin cargador): pide confirmación antes de
  abrir un juego.
- **Sonido**: sonidos de menú y música de fondo, generados con
  `tools/make_sounds.py`. Respeta el volumen de la consola (`audio.volume`).
- **Ajustes de FullDex**: resolución 3D, FPS, escenario ensanchado y avance
  rápido. La primera vez lo deja en 480p y 4:3.
- **Probar botones**: muestra qué detecta PokéHub de cada botón. Se sale con
  Select + Start.

Al abrir un juego, PokéHub se cierra para dejarle toda la memoria al emulador, y
vuelve a abrirse al salir del juego. Si falla al abrir, reintenta dibujando sin
GPU. Si vuelve a fallar, regresa a EmulationStation.

## Registro

`roms/ports/pokehub/pokehub.log` guarda la versión de SDL, el renderer, los
mandos, los botones pulsados, el volumen, los errores y una línea
`arranque (ms)` con el tiempo de cada fase del inicio.

## Variables

Sirven para probar en otro equipo. En la consola no hace falta definir
ninguna.

| Variable | Uso | Valor por defecto |
| --- | --- | --- |
| `POKEHUB_ROMS` | Carpeta de ROMs | `/storage/roms` |
| `POKEHUB_FULLDEX` | Carpeta de FullDex | `$POKEHUB_ROMS/ports/fulldex` |
| `POKEHUB_GBA_DIR` | ROMs de GBA | `$POKEHUB_ROMS/gba` |
| `POKEHUB_SYSTEM_CFG` | `system.cfg` de ArchR | `/storage/.config/system/configs/system.cfg` |
| `POKEHUB_STATE` | Estado de PokéHub (orden, favoritos, tiempos) | `pokehub/state.json` |
| `POKEHUB_BACKUPS` | Copias de partidas | `pokehub/backups` |
| `POKEHUB_DS_STATES` | Auto-saves de FullDex | `$POKEHUB_FULLDEX/states` |
| `POKEHUB_GBA_STATES` | Auto-saves de RetroArch | `$POKEHUB_ROMS/savestates/gba` |
| `POKEHUB_RENDER` | `software` para dibujar sin GPU | GPU |
| `POKEHUB_MUTE` | Sin sonido | Sin valor |
| `POKEHUB_SDL` | `pysdl2` para usar PySDL2 en vez de `sdlmin` | `sdlmin` |
| `POKEHUB_PYFLAGS` | Opciones de python en `PokeHub.sh` | `-S` |
| `POKEHUB_BATTERY` | Simula el porcentaje de batería | Lee `/sys/class/power_supply` |

## Probar en el PC

```sh
python3 -m venv .venv && .venv/bin/pip install pysdl2 pysdl2-dll
tools/preview.sh            # ventana al doble de tamaño; tools/preview.sh 1 = tamaño real
tools/shots.sh "r,down,y"   # capturas en shots/
```

Los dos usan los juegos de `devdata/roms/`, que no está en el repositorio.
Teclado: flechas, Enter/Z = A, X/Esc = B, A = X, Y/S = Y, C = Start,
V = Select, Q/E = L/R, 1/3 = L2/R2. Al elegir un juego no se abre nada: la
terminal muestra el comando que se ejecutaría en la consola.

## Pruebas

```sh
.venv/bin/python -m unittest tests.test_library tests.test_features tests.test_hub tests.test_extras tests.test_speed
tools/e2e.sh            # PokeHub.sh + PokéHub + un FullDex falso, ida y vuelta
tools/e2e_fallback.sh   # reintento sin GPU, vuelta a EmulationStation y apagado
```

## Licencia

MIT. Consulta `LICENSE`. PySDL2 (`app/vendor/sdl2`) es de dominio público o
zlib; ver `app/vendor/sdl2/COPYING-PySDL2.txt`. Las fuentes DejaVu tienen su
propia licencia en `app/assets/fonts/`.
