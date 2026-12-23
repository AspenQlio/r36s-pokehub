"""Turns into the game PokéHub chose (os.execvpe): no Python stays in memory while it runs.

PokeHub.sh saves ArchR's quit-hotkey target before this and puts it back after the game ends.
"""
import json
import os
import sys

KILL_FILE = os.environ.get("POKEHUB_KILL_FILE", "/tmp/.process-kill-data")


def main(path):
    with open(path, encoding="utf-8") as f:
        cmd = json.load(f)
    os.remove(path)
    env = dict(os.environ)
    env.update(cmd.get("env", {}))
    if cmd.get("kill"):
        try:
            with open(KILL_FILE, "w") as f:   # Select+Start (ArchR's hotkey) closes this game
                f.write(cmd["kill"] + "\n")
        except OSError:
            pass
    if cmd.get("cwd"):
        os.chdir(cmd["cwd"])
    sys.stdout.flush()
    os.execvpe(cmd["argv"][0], cmd["argv"], env)


if __name__ == "__main__":
    main(sys.argv[1])
