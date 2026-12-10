# Changelog

All addresses are USA (SCUS-94236). "Interpreter" means the Tombi-Decomp `psxemu` HLE interpreter used by `tests/`.

## v0.38.15-dev

- **Save states in the Practice menu:** `SAVE 1`, `SAVE 2`, `LOAD 1`, `LOAD 2` (no button combo). Each slot stores area
  and section, position, facing, camera, the whole `GAME` block (HP, items, flags, AP, time…) and the `Rand` seed.
  - Loading in the same section works like Quick Load (no CD access).
  - Loading from another section or area does a normal transition (loading screen) and leaves Tomba standing still at
    the saved spot. `GAME` is restored **on arrival** (in `practiceAfterSectionCamera` → `slotArrival`), never before or
    during the transition (both crashed: `break` at `0x800108B0`).
  - In an Evil Pig room (AREA14, rooms 0–7) the fight starts again from its intro, with the saved HP.
  - Notices: `STATE n: SAVED`, `STATE n: LOADED`, `STATE n: EMPTY`.
  - Slots live in VRAM: they are lost when the console is turned off or reset.
- **Quick Save fix:** its `GAME` copy was inside the stack of the CD loader thread (thread 2, `0x801FEC00..0x801FF400`),
  which overwrote `GAME`+0x208..0x290 of the copy on every area load. A Quick Load after leaving the section and coming
  back restored those corrupted bytes. Quick Save is now checkpoint slot 0 in VRAM; using it does not change.
- Nine-option menu, drawn from a table (less code).
- Code: two more dead EXE functions (`probeSlopeFloorAt`, `pushObjectOutOfObjectBoxD`), verified statically, in RAM and
  at runtime. Extension: 4232 bytes (352 free).
- Tests: new `state_test.py` (15/15) and `qs_roundtrip_test.py` (2/2); `regress.py` adapted (66/66).

## v0.38.14-qsfix

v0.38.14-dev plus the Quick Save fix of v0.38.15 (Quick Save copy in VRAM slot 0), without the save-state slots
(5-option menu). Built from the same sources with `build.py --variant qsfix` (`-DPRACTICE_NO_SLOTS=1`, build id
`0x00380E01`). Extension: 4184 bytes. Tests: `regress.py` 66/66, `qs_roundtrip_test.py` 2/2 (v0.38.14-dev: 1/2).

## v0.38.14-dev

- **Fixed a possible hang when opening the Practice menu on the loading screen** (the dancing pigs), seen on a console.
  - Likely cause: the menu was drawn from the dispatcher, which keeps running during area transition frames (task
    `state2 = 7`) while the loading screen draws on its own. `drawDebugText` links its primitives into the draw list at
    `0x1F8001E0`, which the GPU may be reading at that moment. The interpreter cannot reproduce it (instant GPU, no CD
    pauses), so the fix is based on analysis.
  - The menu only opens in normal gameplay (`state0 = 1` and `state2 = 1`).
  - The menu is drawn from the HUD hook (inside `drawGameplayScene`), like all other text; the dispatcher only reads
    buttons. Nothing is drawn from the dispatcher path any more.
- Tests: new `load_menu_test.py`; `regress.py` 65/65; `boss_test.py` 7/7; `pig_test.py` 12/12 (room 3).
  Extension: 4488 bytes (96 free).

## v0.38.13-dev

- **Fixed PIG in the Fire Pig fight (room 3, Lava Caves):** only `[ ]` appeared, no `+`. That room has two other type-62
  objects besides the pig, without a target table, and the marker took the first one. The pig is now the object of the
  room's type that has a target table (+0x94 ≠ 0). The subtype (+3) cannot be used: in room 4 the pig has +3 = 1.
  Found by the user on real hardware.
- Tests: `pig_test.py` 12/12 in all eight rooms (0–7); `regress.py` 65/65; `boss_test.py` 7/7.

## v0.38.12-dev

- **PIG now predicts the Evil Pig's next teleport**, not only marks it once it has started:
  - white `+` on every possible target: the points of the pig's table that are inside the camera, which are the ones it
    picks from;
  - blue `[ ]` around the `+` of the predicted target, with the wait countdown next to it (frames until the teleport);
  - red `[+]` once the teleport has started and the target is final.
  - How: the pig picks with `Rand()&15` (library LCG, seed at `0x1F800200`) among the visible targets; the extension
    repeats the same computation every frame with the current seed and camera. During the wait nothing else calls
    `Rand` (except in room 7 if Tomba gets close), so the prediction usually locks at the start of the wait; moving
    changes the visible targets and can change it.
  - If the pig appears far from Tomba it teleports again right away (game behaviour); the red mark follows every jump.
- **More EXE space:** `SetDrawEnv` (`0x8005FAB8`, 536 B) has no references (the game uses `SetDrawEnv2`): checked in the
  EXE, in every disc file, in RAM with overlays loaded and at runtime. New sections `.exe5` (there) and `.exe3` (end of
  the `displayDebugScreen` body, `0x8001AF30..0x8001AFE4`). `build.py` aborts if an `.exe*` section overlaps an EXE patch.
- Tests: `pig_test.py` rewritten (prediction, visible `+`, countdown, re-teleport): 12/12 in rooms 0, 2, 4 and 7.

## v0.38.11-dev

- **New `PIG` option** (off by default). In Evil Pig fights (AREA14, rooms 0–7), while the pig teleports, a `[+]` mark
  shows where it will reappear, from the moment it picks the target until it appears (~80 frames).
  - The pig of room N is the object of type 59+N. In the teleport step (+5 == 0) it picks at random, in state 1, one of
    the targets in its table (+0x94, entries {x, y, wait, subtype}) and stores the index at +0xAE; at the end of state 4
    it appears there. The mark is drawn at target − view camera + (160,110), clamped to the screen edge.
- Five-option menu: `SPEED`, `BOSS`, `INPUT`, `R2 SAVE`, `PIG` (byte at `0x801FECEF`).
- **Code in the EXE:** the extension link has two new sections that `build.py` copies over unused library functions of
  the EXE: `.exe1` (`0x8005E508`, after the icons, 396 B: the marker) and `.exe2` (`0x8005DE90`, `DumpTPage`+`DumpClut`,
  272 B: `uploadIcons`, rewritten as one loop). Both pass the R3000A lint. Extension: 4552 bytes (32 free).
- Tests: `regress.py` 65/65; `boss_test.py` 7/7; new `pig_test.py` 7/7.

## v0.38.10-dev

- **New `R2 SAVE` option** (off by default). R2 only opens the native save menu when it is on; otherwise R2 does
  nothing. The `updatePauseMenu` hook (placed in the dead `computeRotatedQuad`) checks that Practice is initialised
  (`SPD1` at `0x801FFB00`) and the option byte (`0x801FECEE`).
- Four-option menu: `SPEED`, `BOSS`, `INPUT`, `R2 SAVE`.
- The extension (4584 bytes) now fills the LDSYS gap exactly (0 free): more features need dead EXE code.
- Tests: `regress.py` 63/63; `boss_test.py` 7/7.

## v0.38.9-dev

- **Input viewer with the game's icons.** D-pad and △ ○ × □ use the icons of the dialogue font (the AREA00 tutorial
  ones, 12×16): buttons with the game's beige body and the symbol in its pad colour; arrows in black on their box.
  L1 L2 R1 R2 SE ST stay as text (the game has no icons for them).
  - `build.py` extracts them from the user's disc (`/AREA00/D003.GAM`, new GAM decompressor `tools/gamlz.py`, a port of
    `lzDecompress`) and stores them in `ReadTMD` and `DumpDrawEnv`, Sony library functions with no references in the
    EXE or the overlays. The repository contains no game data.
  - With INPUT on and a d-pad/face button held, they are composed in a buffer in the reserve (`0x801FED00`, 1 KB) and
    uploaded with `LoadImage` over the lowercase rows of the debug font (VRAM 320,304), plus two palettes (rows 505 /
    506). Drawn with `drawDebugText` (2×2 characters per icon). VRAM area and palette rows verified identical/free in
    AREA00, 01, 03, 06, 10 and 14.
- `practice_controls.c` accesses its state, the player and `GAME` through register bases: −464 bytes, same logic.
- Tests: `regress.py` 61/61; `boss_test.py` 7/7.

## v0.38.8-dev

- **New INPUT option (input viewer).** Bottom left, right of the lives icon, only the buttons being held are shown.
  Reads the raw pad, so it also shows the Practice combos.
- Three-option menu: `SPEED`, `BOSS`, `INPUT`.
- Menu state accessed through a register base and `-fomit-frame-pointer`: ~250 bytes smaller.
- Tests: `regress.py` 60/60. The height check after Quick Load uses the stable height: the game's idle animation lowers
  Tomba by 8 units for one frame from time to time (also without Quick Load). `boss_test.py` 7/7.

## v0.38.7-dev

- **On-screen notices in English:** `QS: SAVED`, `QL: LOADED`, `QL: NO SAVE`, `QL: SAVE IS FROM ANOTHER SECTION`,
  `SECTION RESTART`, `BOSS RESTART`, `NOT AVAILABLE HERE: x`.
- **Removed the R1+SELECT alias** for restart: only L1+SELECT. R1+SELECT behaves as in the original game again.
- Tests: `regress.py` 57/57; `boss_test.py` 7/7.

## v0.38.6-dev

- **New BOSS option.** The menu now has two options with a cursor (`SPEED`, `BOSS`; Up/Down, × toggles, ○ closes).
  With BOSS on, a section restart in an Evil Pig room (AREA14, sections 0–7) restarts it **as the first time**: the boss
  intro plays again and Tomba has the HP he entered the room with.
  - The intro depends on one byte per room (`GCD`+0x20B = `0x8009C273`+section): 2 = already introduced;
    `evilPigBossIntroTalk` skips it. With BOSS on, the restart sets it to 0.
  - The entry HP is captured on every normal section entry (transition, death), not on Quick Load or Practice restarts.
- The extension now starts at LDSYS offset 0x1E18 (RAM `0x80099DC0`), right after the original LDSYS data, instead of
  0x2008: +496 bytes. Retail already filled that area with the tail of the 4th sector. Extension: 4216 bytes (368 free).
- The R3000A lint checks exactly the ELF `.text` section.
- Tests: `regress.py` 57/57; new `boss_test.py` 7/7 in rooms 0, 3 and 7.

## v0.38.5-dev

- **Fixed: Quick Save, Quick Load and Restart stopped working after the AREA00 river.** There, sections 0, 1 and 2 are
  contiguous and share their loaded data; `updateA00ScrollController` changes `GAME.selectedSection` from Tomba's
  position without loading anything, while `LOADED_SECTION` stays at 0. Practice required both to match and silently
  blocked everything. Now the safety check no longer compares sections; the checkpoint is tied to the loaded section
  and keeps the real subsection in `GAME`; restart goes back to the loaded section's entrance.
- **`NOT AVAILABLE HERE: x` notice** when a combo cannot run; the letter is the first failing condition (`S` task step,
  `G` saved game loading, `L` CD load, `M` movie, `A` area differs from the loaded one, `P` pending mode change).
- Tests: 55/55.

## v0.38.4-dev

- **Hardened section restart.** The Quick Load camera/position restore can only run in the same frame L2+SELECT was
  pressed (one-shot token `QTOK` at `0x801FECE0`, cleared at the start of every frame and when consumed). L1+SELECT also
  clears any pending load. A restart, death or any other section reset can no longer jump to the checkpoint. Reported
  in DuckStation after v0.38.3.
- Action notices (45 frames).
- Tests: 51/51.

## v0.38.3-dev

- **The camera appears directly at the saved spot after Quick Load.** The five calls to `initSectionCamera` (step 0 of
  the handlers of areas 1, 2, 4, 5, 6) go through `practiceSectionCameraHook`; during a Quick Load the extension restores
  the whole camera there (`CAMERA_SCROLL` 0x84 bytes, the scratchpad view camera and its copies) and the player **before
  the section's objects are created**.
- **Tomba returns to the exact spot even far from the spawn**: the game creates objects around the camera, so the section
  is now built around the saved point. Also restored: movement axes (`0x1F8001C8`, player h/d pointers),
  `selectedPlane` and the AREA00 plane.
- Notices when Quick Load cannot run (`… ANOTHER SECTION`, `NO SAVE`).
- Tests: 46/46.

## v0.38.2-dev

- **Fixed: Tomba walked on his own after Quick Load** (confirmed in DuckStation and on hardware).
  `setAreaModeFromSection` resets the section and `playerInitMode` schedules the spawn-table section entry (mode
  `b04=5`, ~19 frames walking). Quick Load now waits for that entry to be scheduled and cancels it before Tomba moves:
  he stays still, in normal mode, tangible, at the saved position and **facing the same way**.
- Quick Save also stores facing and `GVARS_PLAYER_LANDED` (`0x8009BCA2`); without that flag `updatePauseMenu` did not
  open R2 or the inventory after loading.
- The extension (2312 bytes) makes LDSYS 6 sectors (96085–96090), possible because `/SYSTEM` was moved off 96089.
- Tests: 37/37.

## v0.38.1-dev (build from source)

Same features and controls as v0.38. Internal changes:

- **Reproducible pipeline:** `build.py` compiles the extension and hooks from `src/`. In `reference` mode it rebuilds
  the exact v0.38 BIN (SHA-1 `c73f55497b6335dfce3629c80a119eecd4b4dd43`).
- **No TEQ from the compiler** (`-mno-check-zero-division`); the v0.38 post-link patch is no longer needed.
- **Fixed a load-delay hazard in `practiceBridge`** (`0x8001AE10`): v0.38 checked `LOAD_COMPLETE` with the previous value
  of `$t1`; in DuckStation/hardware the "do nothing during CD loads" guard was random.
- **Fixed: the ISO `/SYSTEM` directory was overwritten.** LDSYS's 5th sector (LBA 96089) was the first sector of
  `/SYSTEM`; the directory moves to the start of `DUMMY.DAT`. The ISO has all 1085 files again.
- **Guard in the HUD hook:** `drawGameplayScene` only calls the wrapper when the extension is in RAM.
- **Explicit `TPRC` + version header** at `0x80099FB0` instead of using the first two compiled instructions as signature.
- Gaps between functions filled with zeros (lld inserted a trap opcode that MIPS-I does not have).

## Known limitations

- Quick Load only works in the section where the Quick Save was taken; use the save-state slots (v0.38.15) to return to
  another section or area.
- The speedometer only measures `velH`; the `(|v|*15)>>6` scale is not a physical unit.
