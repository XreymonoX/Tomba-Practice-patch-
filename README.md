# TOMBA! Practice patch (NTSC-U, SCUS-94236)

A speedrun practice ROM for *Tomba!* (USA, PlayStation). It adds a Practice menu, quick save / quick load,
section restart, two save-state slots, a speedometer, an input viewer and an Evil Pig teleport predictor.

This repository contains **everything needed to rebuild the patch from scratch**: the C/assembly sources, the linker
scripts, the build pipeline (disc image, ISO9660, EDC/ECC, xdelta), the test suite and the research scripts used to
prove every byte of memory the patch takes is free. It contains **no game data**: the few game graphics the patch uses
(input-viewer icons) are extracted at build time from your own disc image.

Two builds are published:

| Build | What it is |
|---|---|
| **v0.38.15-dev** (`--variant full`, default) | Latest: everything below, including `SAVE 1/2` and `LOAD 1/2` in the Practice menu. |
| **v0.38.14-qsfix** (`--variant qsfix`) | v0.38.14 (no save-state slots, 5-option menu) plus the Quick Save corruption fix from v0.38.15. |

Ready-made patches are in [`patches/`](patches/).

## Controls

| Combo | Action |
|---|---|
| L1 + L2 + R1 | Open / close the Practice menu (normal gameplay only, not during loading screens) |
| L1 + SELECT | Restart the current section from its entrance (with BOSS on, in an Evil Pig fight: restart the fight from its intro) |
| L2 + START | Quick save (position, camera, HP and game state; only loads in the same section where it was taken) |
| L2 + SELECT | Quick load |
| R2 | Open the game's save menu (only with R2 SAVE on) |

If Quick save, Quick load or Restart can't be used somewhere, the game shows `NOT AVAILABLE HERE: x`, where the letter
gives the reason: `S` task step is not the gameplay loop, `G` a saved game is loading, `L` CD load in progress, `M` movie,
`A` area differs from the loaded one, `P` pending mode change.

### Practice menu

| Option | Description |
|---|---|
| SPEED | Show Tomba's speed |
| BOSS | L1 + SELECT in an Evil Pig fight (AREA14) restarts it as if entering for the first time, with the intro text and the HP you had when entering |
| INPUT | Show the buttons being pressed, bottom left next to the lives icon (game icons for the d-pad and face buttons) |
| R2 SAVE | R2 opens the game's save menu (off: R2 does nothing) |
| PIG | Evil Pig fights: `+` marks every spot where the pig can reappear, `[ ]` marks the predicted spot with the frames left until the teleport, and a red `[+]` marks the final spot once the teleport starts |
| SAVE 1 / SAVE 2 | Save state to slot 1 / 2 (area/section, position, camera, HP, items, flags and RNG) — *v0.38.15 only* |
| LOAD 1 / LOAD 2 | Load state from slot 1 / 2. From another section or area it goes through a normal loading screen. In an Evil Pig room the fight restarts from its intro with the saved HP — *v0.38.15 only* |

Menu controls: Up / Down move the cursor, × toggles the option (on SAVE / LOAD it runs the action and closes the menu),
○ closes the menu. All options are off by default.

The quick save and the save-state slots are kept in **video memory**: they are lost when the console is turned off or reset.

## Applying a ready-made patch

1. You need the original disc image `Tomba! (USA).bin` (single-track BIN/CUE, 280 193 760 bytes,
   SHA-1 `c259ec7ff6ef4163913991f4e4db2eff71702818`).
2. Apply the `.xdelta` from [`patches/`](patches/) with xdelta3 or any front-end (e.g. Delta Patcher, xdelta UI):
   ```sh
   xdelta3 -d -s "Tomba! (USA).bin" patches/Tomba_Practice_v0.38.15-dev.xdelta Tomba_Practice_v0.38.15-dev.bin
   ```
3. Put the matching `.cue` next to the output `.bin` and check the SHA-1 against [`patches/SHA1SUMS`](patches/SHA1SUMS).

## Building from scratch

### Requirements

- Python 3.10+ (no third-party packages needed for the build).
- LLVM with the MIPS target: `clang`, `ld.lld`, `llvm-objcopy`, `llvm-nm` (tested with LLVM 18;
  on Debian/Ubuntu: `apt install clang lld llvm`).
- The clean disc image above.

### Build

```sh
python3 build.py --clean "Tomba! (USA).bin"                     # v0.38.15-dev
python3 build.py --clean "Tomba! (USA).bin" --variant qsfix     # v0.38.14-qsfix
python3 build.py --clean "Tomba! (USA).bin" --mode reference    # pipeline self-test: rebuilds the original v0.38
```

Each build writes `out/<name>/` with the `.bin`, `.cue`, `.xdelta` (against the clean image), `build/` (ELF, map,
objects) and `build_report.json` (hashes, symbols, touched sectors, R3000A lint result).

Expected results (the build is deterministic):

| Command | Output SHA-1 of the `.bin` |
|---|---|
| default (`full`) | `e9b52afda220d2e3f7c3cb3c2ca99701f54e0234` |
| `--variant qsfix` | `71004a8039c9e71698a1664b93fa96c01892ec37` |
| `--mode reference` | `c73f55497b6335dfce3629c80a119eecd4b4dd43` (`matches_v038: true` in the report) |

`build.py` refuses to continue if the base image is not the expected one, if any EXE byte changes outside the declared
patch regions, if a code section overlaps an EXE patch, if the code contains an instruction the R3000A does not have or
uses a register inside a load-delay slot, if the extension does not fit before the BSS, if a sector's EDC/ECC is wrong,
if the ISO loses a file, or if the xdelta does not rebuild the exact BIN.

## Tests

The tests run the patched image in `psxemu`, the R3000A interpreter with HLE BIOS/libraries from
[Tombi-Decomp](https://github.com/afsenovilla/Tombi-Decomp) (`tools/psxemu`). Put a copy of that repository at
`third_party/Tombi-Decomp` or point `TOMBI_DECOMP_TOOLS` at its `tools/` directory. See [`tests/README.md`](tests/README.md).

A PASS in the interpreter does **not** replace testing in DuckStation or on a console: it does not emulate the
load-delay slot, real CD timing, the GPU or audio.

## How it works

- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md): components, per-frame flow, checkpoint and save-state design, game
  structures and addresses used, coding rules, and the lessons from the crashes found along the way.
- [`docs/MEMORY_MAP.md`](docs/MEMORY_MAP.md): **every free region the patch uses** (LDSYS, disc sectors, dead EXE
  functions, RAM reserve, VRAM), how each was proven free, how much is left, regions that look free but are not, and
  more dead functions verified for future use.
- [`AGENTS.md`](AGENTS.md): step-by-step instructions for people or AI agents changing the patch.
- [`CHANGELOG.md`](CHANGELOG.md): what changed in every version and why.

## Repository layout

| Path | Contents |
|---|---|
| `build.py` | The whole pipeline: compile → link → LDSYS → EXE → ISO/sectors → BIN/CUE → xdelta → report |
| `src/practice_controls.c` | Quick save / quick load / section restart / save-state slots (`practiceTryControls`, checkpoint code) |
| `src/practice_ui.c` | Practice menu, notices, speedometer, input viewer, PIG marker (`practiceExtensionEntry`, `practiceHudDrawWrapper`) |
| `src/header.S` | `TPRC` signature + build id checked by the EXE trampolines |
| `src/hooks.S` | Every EXE patch (dispatcher, bridge, R2 hook, LDSYS reload, HUD hook, section camera hook, heap size) |
| `src/practice_min.h` | Game structures and addresses, with offset asserts |
| `ld/module.ld`, `ld/hooks.ld` | Absolute-address linking with size asserts for every region |
| `reference/` | The extension bytes of the original v0.38 release (author's own code, for `--mode reference` only) |
| `tools/` | `cdsector.py` (EDC/ECC), `psxdisc.py` (ISO9660), `vcdiff.py` (xdelta encoder/decoder), `gamlz.py` (GAM decompressor), `r3000_lint.py`, `dis.sh` |
| `tools/research/` | Scripts that prove the free regions (dead-code scan, runtime coverage, VRAM/RAM surveys, reserve writers) |
| `tests/` | Harness over `psxemu` and the test batteries |
| `patches/` | Released xdelta patches, cue sheets and SHA-1 sums |

## Credits

- Patch: XreymonoX, with Claude (Anthropic).
- [Tombi-Decomp](https://github.com/afsenovilla/Tombi-Decomp) by afsenovilla and contributors: symbol names, game
  structures and the `psxemu` interpreter used for testing.
- [psx_tomba](https://github.com/hansbonini/psx_tomba) by Hans Bonini: decompilation of *Tomba!* NTSC-U (SCUS-94236),
  a reference for the game's code and addresses.

*Tomba!* is a trademark of its owners. This project is not affiliated with them and distributes no game data.

## License

MIT, see [`LICENSE`](LICENSE).
