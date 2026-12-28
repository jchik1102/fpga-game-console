"""Opens the console window for a person and logs what happens."""
import argparse
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from console import protocol as p
from console.__main__ import KEYS, App

QUARTUS = r"C:\intelFPGA_lite\24.1std\quartus\bin64"
STATES = {None: "connecting", p.STATE_MENU: "menu", p.STATE_LOADING: "loading", p.STATE_GAME: "game"}
lines = []


def say(text):
    lines.append(f"{datetime.now():%H:%M:%S.%f}"[:-3] + f" {text}")
    print(lines[-1], flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--image", default="console_gpu_s1")
    image = parser.parse_args().image
    sof = ROOT / f"build/{image}/output_files/{image}.sof"
    app = App()
    say(f"hands_on_test, {datetime.now():%Y-%m-%d}, image {sof.name}")
    session = hello = state = None
    presses, held, lost_at, tried = dict.fromkeys(KEYS.values(), 0), 0, None, 0.0
    app.draw()
    while app.running:
        app.step()
        now = time.perf_counter()
        for bit in presses:
            presses[bit] += bool(app.held & ~held & bit)
        held = app.held
        if app.session is not session:
            session = app.session
            if session is None:
                lost_at = now
                say(f"link lost ({app.message})")
        if session and session.hello is not hello:
            if session.hello is not None:
                say("the board said HELLO" + (f", {now - lost_at:.1f} s after the link was lost" if lost_at else ""))
                lost_at = None
            hello = session.hello
        if session and session.state != state:
            state = session.state
            say(f"state: {STATES[state]}" + (f", {session.loads[-1][0]}" if state == p.STATE_GAME and session.loads else ""))
        if session is None and lost_at and now - lost_at > 4 and now - tried > 8:
            tried = now
            app.message = "looking for the board"
            app.draw()
            found = subprocess.run([QUARTUS + r"\jtagconfig.exe"], capture_output=True, text=True).stdout
            if "USB-Blaster" in found and "10M50DA" in found and app.exchange() and app.session is None:
                done = subprocess.run([QUARTUS + r"\quartus_pgm.exe", "-c", "USB-Blaster [USB-0]", "-m", "JTAG", "-o", f"p;{sof}"], capture_output=True)
                say("board is back without its image: loaded again" if done.returncode == 0 else "loading the image failed")
    names = {p.KEY_UP: "up", p.KEY_DOWN: "down", p.KEY_LEFT: "left", p.KEY_RIGHT: "right", p.KEY_ENTER: "enter", p.KEY_SPACE: "space", p.KEY_ESC: "esc"}
    say("window closed; key presses: " + ", ".join(f"{names[bit]} {count}" for bit, count in presses.items()))
    app.close()
    (ROOT / "results/board/hands_on.log").write_text("\n".join(lines) + "\n", newline="\n")


if __name__ == "__main__":
    main()
