# Tests

All tests run a built image in `psxemu`, the R3000A interpreter with HLE BIOS/libraries from
[Tombi-Decomp](https://github.com/afsenovilla/Tombi-Decomp) (`tools/psxemu`, tested with Tombi-Decomp 0.5.7).

Setup (one of the two):

```sh
git clone https://github.com/afsenovilla/Tombi-Decomp third_party/Tombi-Decomp     # from the repo root
export TOMBI_DECOMP_TOOLS=/path/to/Tombi-Decomp/tools
```

Limitations: the interpreter does not emulate the R3000A load-delay slot (the build's `r3000_lint.py` checks that
statically), real CD timing, the GPU (drawing is instantaneous) or audio. A PASS here does **not** replace testing in
DuckStation or on a console.

## Typical run

```sh
IMG=out/Tomba_Practice_v0.38.15-dev/Tomba_Practice_v0.38.15-dev.bin
REP=out/Tomba_Practice_v0.38.15-dev/build_report.json
cd tests
python3 mkboot.py ../$IMG /tmp/boot.state                     # boot to gameplay once (~2 min)
python3 regress.py ../$IMG --state /tmp/boot.state --report ../$REP
python3 state_test.py ../$IMG /tmp/boot.state                 # >10 min: run it in the background
python3 qs_roundtrip_test.py ../$IMG /tmp/boot.state
python3 boss_test.py ../$IMG /tmp/boot.state 0
python3 pig_test.py ../$IMG /tmp/boot.state 3
python3 load_menu_test.py ../$IMG /tmp/boot.state 1 0,30,52,84,98,140,158
```

A boot state belongs to the image it was made from: make a new one after every build.

## Scripts

| Script | What it checks | Expected (v0.38.15-dev / qsfix) |
|---|---|---|
| `h.py` | Harness: loads `psxemu`, pad constants, `frames()`, `to_gameplay()` | – |
| `mkboot.py IMAGE BOOT.state` | Boots the image to gameplay and saves the state | – |
| `regress.py IMAGE [--state S] [--save-boot S] [--report build_report.json]` | Advances the AREA00 intro dialogue and checks menu, speedometer, Quick Save/Load (position, facing, camera, stillness, landed flag, R2 after load), Restart, notices, `NOT AVAILABLE HERE`, contiguous sections, BOSS/INPUT/R2 SAVE/PIG options, input-viewer icons and palettes | 66/66 / 66/66 |
| `state_test.py IMAGE BOOT.state` | Save-state slots: empty slot, SAVE/LOAD in the same section, LOAD from another area (section, position, HP and `GAME` flags), Quick Load after leaving and coming back (copy not corrupted), LOAD in an Evil Pig room (intro comes back with the saved HP) | 15/15 / n/a |
| `qs_roundtrip_test.py IMAGE BOOT.state` | Quick Save → other area → back → Quick Load restores `GAME` byte for byte (fails on v0.38.14: loader-thread stack corruption) | 2/2 / 2/2 |
| `boss_test.py IMAGE BOOT.state [ROOM]` | Warps to an Evil Pig room (AREA14, rooms 0–7) through the game's own `areaTransitionHandler` and checks restart with BOSS off/on | 7/7 |
| `pig_test.py IMAGE BOOT.state [ROOM] [PNG_PREFIX]` | PIG option during two teleports: `+` on visible targets, `[ ]` on the predicted one with countdown, red `[+]` while teleporting, pig reappears on the marked spot | 12/12 (room 3) |
| `load_menu_test.py IMAGE BOOT.state AREA OFFSETS [HOLD]` | L1+L2+R1 at several moments of an area change: the menu never opens during the transition and the area finishes loading with Tomba controllable | 3/3 |

Each script prints one `PASS`/`FAIL` line per check and a final summary.
