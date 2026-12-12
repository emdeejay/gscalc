"""Boot the calculator disk, open the NDA from the Apple menu."""
import os
import time
from pathlib import Path

from .emu import Emu

ROOT = Path(__file__).resolve().parent.parent
DISK = ROOT / "build" / "calc.po"
DISK320 = ROOT / "build" / "calc320.po"            # Host320 as System/Start
DISK320_NOFM = ROOT / "build" / "calc320nofm.po"   # ...without the Font Manager
SHOTS = ROOT / "build" / "shots"

# Where the Apple menu and its Calculator item are: in the Finder (640
# mode), and in Host320 (320 mode, About Host320 and a divider first).
# "host640" is Host320 after its Switch Mode.
APPLE_MENU = {640: ((20, 5), (50, 53)), 320: ((8, 5), (30, 40)),
              "host640": ((22, 5), (60, 40))}
# Host320's File > Switch Mode, in the mode it is leaving.
SWITCH_MENU = {320: ((45, 5), (60, 18)), 640: ((52, 5), (70, 18))}


def open_calculator(disk=DISK, settle=20, mode=640) -> Emu:
    emu = Emu(str(disk))
    emu.wait_desktop(settle=settle)
    reopen(emu, mode)
    return emu


def reopen(emu, mode=640):
    """Choose Calculator from the Apple menu."""
    emu.drag_menu(*APPLE_MENU[mode], settle=2.0)


def switch_mode(emu, now):
    """Host320: restart the tools in the other screen mode."""
    emu.drag_menu(*SWITCH_MENU[now], settle=8.0)
    emu._fit = None         # (a new screen: fit the pointer to it again)


def shot(emu, name):
    SHOTS.mkdir(parents=True, exist_ok=True)
    return emu.screenshot(str(SHOTS / f"{name}.png"))


def type_text(emu, text, settle=0.6):
    emu.type(text)
    time.sleep(settle)
