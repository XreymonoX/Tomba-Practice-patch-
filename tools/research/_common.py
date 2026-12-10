"""Shared helpers for the research scripts (they drive the Tombi-Decomp psxemu interpreter through tests/h.py).

Set TOMBI_DECOMP_TOOLS to the tools/ folder of a Tombi-Decomp checkout (or clone it into third_party/Tombi-Decomp).
Every script starts from a BOOT.state made with tests/mkboot.py for the same image.
"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'tests'))
sys.path.insert(0, os.path.join(HERE, '..'))
from h import *  # noqa: F401,F403  (H, button constants)

GAME, PLAYER, TASK0 = 0x8009BCC8, 0x800A5398, 0x801FD800
LOADED_AREA, LOADED_SECTION, LOAD_COMPLETE = 0x8009C610, 0x8009C612, 0x1F8001CE


def take_control(h):
    """Skips the opening AREA00 dialogue until the pad moves Tomba."""
    c = h.c
    px = lambda: c.r32(PLAYER + 0x10)
    for k in range(12):
        for i in range(4):
            h.frames(3, X); h.frames(12, 0)
        x0 = px(); h.frames(20, RIGHT)
        if px() != x0:
            return True
    return False


def warp(h, area, section=0, spawn=0, limit=900):
    """Area transition through the game's own areaTransitionHandler (task 0, state2 = 7, step 0).
    Returns True once the target section is loaded and in an area mode."""
    c = h.c
    c.w16(GAME + 0x434, area); c.w16(GAME + 0x436, section); c.w16(GAME + 0x440, spawn)
    c.w16(TASK0 + 0x4C, 7); c.w16(TASK0 + 0x4E, 0)
    for i in range(limit // 10):
        h.frames(10, X if i % 3 == 0 else 0)
        if (c.r16(TASK0 + 0x48) == 1 and c.r16(LOADED_AREA) == area and c.r16(LOADED_SECTION) == section
                and c.r8(LOAD_COMPLETE)):
            return True
    return False


def wander(h, frames=120):
    """Some movement, jumps and attacks so that area code paths run."""
    seq = [RIGHT, RIGHT | X, LEFT, SQU, DOWN, 0]
    for i in range(frames // 10):
        h.frames(10, seq[i % len(seq)])
