# Instructions for agents (and humans) working on this repository

This file tells you how to rebuild, verify and change the Tomba! Practice patch without breaking the game. Read
[`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) and [`docs/MEMORY_MAP.md`](docs/MEMORY_MAP.md) before changing code.

## 0. Ground rules

- Target: *Tomba!* USA, **SCUS-94236**, single-track BIN, SHA-1 `c259ec7ff6ef4163913991f4e4db2eff71702818`.
  Every address in this repository is a USA RAM address.
- **Never commit game data** (disc images, extracted files, VRAM dumps, screenshots with game graphics, emulator
  states). `.gitignore` already excludes `out/`, `third_party/` and `*.state`. Game graphics needed by the patch are
  extracted from the user's disc at build time (`build.py: extract_icons`).
- The CPU is an R3000A (MIPS-I). No branch-likely, no traps, honour the load-delay slot.

## 1. Rebuild and verify (do this first)

```sh
# tools: python3, clang, ld.lld, llvm-objcopy, llvm-nm (LLVM >= 17 with the MIPS target)
python3 build.py --clean "Tomba! (USA).bin" --mode reference   # must report matches_v038: true
python3 build.py --clean "Tomba! (USA).bin"                    # v0.38.15-dev
python3 build.py --clean "Tomba! (USA).bin" --variant qsfix    # v0.38.14-qsfix
sha1sum out/*/*.bin
```

Expected SHA-1s: v0.38.15-dev `e9b52afda220d2e3f7c3cb3c2ca99701f54e0234`, v0.38.14-qsfix
`71004a8039c9e71698a1664b93fa96c01892ec37`, reference `c73f55497b6335dfce3629c80a119eecd4b4dd43`.
If they differ with an unmodified tree, compare `out/<name>/build_report.json` (per-section sizes, symbols) and the
compiler version first: a different clang can produce different code. The patches in `patches/` are the reference.

## 2. Test

```sh
git clone https://github.com/afsenovilla/Tombi-Decomp third_party/Tombi-Decomp   # or export TOMBI_DECOMP_TOOLS=.../tools
cd tests
python3 mkboot.py ../out/Tomba_Practice_v0.38.15-dev/Tomba_Practice_v0.38.15-dev.bin /tmp/boot.state
python3 regress.py ../out/Tomba_Practice_v0.38.15-dev/Tomba_Practice_v0.38.15-dev.bin --state /tmp/boot.state \
        --report ../out/Tomba_Practice_v0.38.15-dev/build_report.json
```

See [`tests/README.md`](tests/README.md) for every script and its expected result. Long tests (`state_test.py`,
`pig_test.py`, `boss_test.py`) take minutes: run them in the background and redirect the output to a file.
A boot state is only valid for the image it was made from. The interpreter is not hardware: ask the user to test on
DuckStation or a console before calling a change done, and say clearly what was only checked in the interpreter.

## 3. How to make a change

1. Decide where the code runs:
   - input / state logic → `practiceExtensionEntry` path (`src/practice_ui.c`, `src/practice_controls.c`);
   - anything that draws → only from `practiceHudDrawWrapper` (called inside `drawGameplayScene`);
   - something needed when a section is (re)built → `practiceAfterSectionCamera` (`.exe6`).
2. Look up game symbols in Tombi-Decomp `config/scus94236/symbol_addrs_scus94236.txt`. The decompilation's C comments
   often show **PAL** addresses: translate them through the USA symbol file.
3. Add new game addresses/structures to `src/practice_min.h` (with offset asserts) instead of magic numbers.
4. Build. The build fails on: wrong base image, EXE bytes changed outside declared regions, overlapping sections,
   illegal R3000A instructions, load-delay hazards, module past `0x8009AFA8`, any `.exeN` section over its size assert,
   bad EDC/ECC, lost ISO files, or an xdelta that does not round-trip. Fix the cause; never disable a check.
5. Add or extend a test in `tests/` that fails before your change and passes after it.
6. Bump the build id/version in `build.py` (`VARIANTS`) and add a `CHANGELOG.md` entry.

## 4. Invariants that caused real crashes (do not break them)

- **Never draw from the dispatcher path.** During area transitions the dispatcher still runs while the loading screen
  owns the draw list; drawing there hung real hardware (fixed in v0.38.14).
- **Never touch `GAME` or the GPU while an area transition is running** (task `state2 == 7`). Restoring `GAME` before or
  during a cross-area load crashed (`break` at `0x800108B0`). Restore on arrival (`slotArrival`).
- **Never keep persistent data in thread stacks.** The CD loader thread 2 is created on every load with its stack top at
  `0x801FF400` and wrote over the old Quick Save copy (fixed in v0.38.15). Long-lived data goes in VRAM slots or in the
  reserve areas MEMORY_MAP.md marks as safe.
- **State that must survive LDSYS reloads lives in the RAM reserve, never in `static` variables** of the module: the
  module is re-read from disc with every list-file load.
- The menu opens only when task `state0 == 1 && state2 == 1`.
- Quick Load's restore only runs in the frame of the button press (one-shot token): a death or restart must never jump
  to the checkpoint.

## 5. Finding more space

The module has 352 bytes left (v0.38.15). To get more:

1. Pick a function from "verified dead but not used yet" in MEMORY_MAP.md, or find new candidates with
   `tools/research/dead_code_scan.py CLEAN.bin symbol_addrs_scus94236.txt`.
2. Confirm at runtime with `tools/research/dead_code_runtime.py IMG BOOT.state AREAS ADDR:SIZE` (no references in RAM
   with overlays loaded, never executed) across as many areas as possible, including AREA14 boss rooms.
3. Check the bounds (`jr ra` + delay slot right before the start and at the end) and that no EXE patch overlaps.
4. Add a section `.exeN` in `ld/module.ld` with the exact address and a size `ASSERT`, teach `build.py` to copy it
   (follow `.exe6`/`.exe7`), and move whole functions there with `__attribute__((noinline, section(".exeN")))`.
5. Document the new region in MEMORY_MAP.md (address, original function, size, use, free bytes, evidence).

For new RAM or VRAM storage, run `vram_survey.py`, `high_ram_survey.py` and `reserve_writers.py` first, over every area
you can reach, and document the result.

## 6. Commits

Small commits, English messages, one feature or fix per commit, with the version in the subject when it changes the
build (e.g. `... (v0.38.16-dev)`). Do not commit `out/`, `third_party/`, states or game data.
