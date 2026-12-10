# Architecture of Tomba! Practice (SCUS-94236)

USA symbols: `Tombi-Decomp/config/scus94236/symbol_addrs_scus94236.txt` from
[afsenovilla/Tombi-Decomp](https://github.com/afsenovilla/Tombi-Decomp) (100 % matched decompilation). Every address in
this repository is a **USA (SCUS-94236) RAM address** unless stated otherwise. The decompilation's C sources often carry
**PAL** addresses in their comments and globals; always translate them through the symbol file before using them.

For the full list of RAM/VRAM/EXE/disc space used by the patch, see [MEMORY_MAP.md](MEMORY_MAP.md).

## Components

| Piece | Where it lives | Built from |
|---|---|---|
| EXE hooks | patched into `SCUS_942.36` at fixed addresses | `src/hooks.S` + `ld/hooks.ld` |
| Extension module | appended to `SYS/LDSYS.BIN` (file offset 0x1E18, RAM `0x80099DC0`) | `src/header.S`, `src/practice_controls.c`, `src/practice_ui.c`, `ld/module.ld` |
| Extension code placed in dead EXE functions | sections `.exe1`..`.exe7` of the module | same sources, `__attribute__((section(".exeN")))` |
| Input-viewer icons | extracted from the user's disc at build time, stored in dead EXE functions | `build.py` (`extract_icons`) |

`build.py` checks the clean image (SHA-1), compiles and links, lints the R3000A code, patches the EXE and LDSYS,
moves the `/SYSTEM` ISO directory out of LDSYS's way, rewrites the three LDSYS size fields, recomputes EDC/ECC and
writes `.bin`, `.cue`, `.xdelta` and `build_report.json`.

## Per-frame flow

```
gameplayStateDispatcher 0x8001AC00
  └─ j practice_entry_trampoline (cave 0x8001AD80) — saves s0–s7/gp/fp/ra
       └─ practiceBridge 0x8001AE00
            ├─ LOAD_COMPLETE (0x1F8001CE) == 0 → nothing
            ├─ wrong signature at 0x80099DC0 ("TPRC" + build id) → nothing
            └─ jal practiceExtensionEntry           (input and state only; never draws)
                 ├─ Practice menu (L1+L2+R1 opens it only with task state0 = 1 and state2 = 1)
                 └─ practiceTryControls (L2+START, L2+SELECT, L1+SELECT, menu SAVE/LOAD actions)
       (then the original dispatcher runs the current state handler in the same frame)

drawGameplayScene 0x80046264
  └─ 0x80046364: jal practiceHudGuard
       └─ practiceHudDrawWrapper: original drawHudIfShown(), then all Practice drawing:
          messages, menu, speedometer, input viewer, Evil Pig marker

updatePauseMenu 0x8001D6C0
  └─ 0x8001D860: j r2_menu_hook (in computeRotatedQuad 0x8004FD28, no references in USA)
       └─ R2 just pressed and the R2 SAVE option on → SfxPlay2(10,10) + openMenuScreen(4)

area handlers (modes 1,2,4,5,6), step 0
  └─ initPlayerAtSpawn → jal practiceSectionCameraHook (instead of initSectionCamera)
       ├─ original initSectionCamera() (camera from the spawn table)
       └─ practiceAfterSectionCamera:
            ├─ slot load arriving (GAME_PENDING) → restore GAME from VRAM (slotArrival)
            ├─ Quick Load / slot load (restorePending == 1) → saved axes, position and camera
            └─ normal entrance → remember the entrance health (BOSS restart)
  └─ initHudState, spawnSectionUnlayeredObjects... (already around the saved point)

queueSystemLoadList 0x800222B8
  └─ 0x800222D4: j practiceEnsureLdsys — forces the LDSYS load if the extension is missing
```

## Checkpoints and save states

Three checkpoints share one format: slot 0 = Quick Save, slots 1 and 2 = `SAVE 1/2` of the menu (variant `full`).
They live in VRAM (see MEMORY_MAP.md): `GAME` (0x988 bytes, the whole game-progress block: health, items, flags, AP,
time, `LOADED_*`) as a 122×10 rectangle and a 0x100-byte metadata record (`META`, staged in RAM at `0x801FF400`)
as a 128×1 rectangle.

`META` (u32 words): magic `TOLS`, x, y, z, rot, loaded area<<16|section, flags (facing, ground flag, axis flag),
`Rand` seed, spawn point + `GAME[4..5]`; then `CAMERA_SCROLL` (0x84), view camera (0x38) and camera copies (0x18).

Loading:

* **Same section** (Quick Load, or a slot saved in the loaded section): `StoreImage` VRAM → `GAME`, single-use token
  `QL_TOKEN`, `setAreaModeFromSection()`. The section restarts without CD access; `practiceAfterSectionCamera` places
  Tomba and the camera before the objects are created; the next safe frame cancels the entrance (`settlePlayer`)
  and restores the `Rand` seed.
* **Another section or area** (slots only): write `GAME.nextArea/nextSection/nextSpawnPoint`, set `GAME_PENDING` and
  `SL_TOKEN`, and start the normal area transition (task 0 `state2 = 7`, `step = 0`). Nothing else is touched during
  the transition. When the saved section has loaded, `practiceAfterSectionCamera` → `slotArrival` restores `GAME` from
  VRAM before the objects exist, then the same placement/settle path as Quick Load runs.
* **Evil Pig rooms** (AREA14 sections 0–7, slots only): `GAME` is restored, the introduction flag of that room
  (`0x8009C273 + section`) is cleared and Tomba enters through the spawn point, so the fight starts from the
  introduction with the saved health.

Two lessons that shaped this design (both found the hard way):

1. Restoring `GAME` **before** the transition makes the rest of that frame run the old area's code with the new area's
   data → crash (`break` at `0x800108B0` after jumping into a jump table).
2. Calling the GPU (`StoreImage` + `DrawSync`) **during** the transition, or restoring `GAME` mid-transition, let the
   player object run steps from the previous area's overlay while it was being replaced → crash. Restoring after the
   load, from the `initSectionCamera` hook, avoids both.

## Player object (TObj at `0x800A5398`)

| Offset | Field |
|---|---|
| +0x00 | `active`: 1 normal, 3 intangible (after entering a section) |
| +0x04 | `b04` mode: 0 init (`playerInitMode`), 1 normal, 2 hurt, 5 event/entrance, 6 forced |
| +0x05..07 | `step`, `state`, `substep` |
| +0x10/14/18 | x, y, z (16.16 fixed point; integer part in the high half) |
| +0x20 | `timer` (entrance duration) |
| +0x22 | intangibility countdown |
| +0x2E | `animFrame`: bit 0 = facing left |
| +0x40/44 | pointers to the horizontal / depth axis (x or z, depends on the spawn row) |
| +0x80/82 | `velH`, `velV` |
| +0x88 | rotation |

When a section restarts, `initObjectPools` sets `b04=0`; `playerInitMode` runs its step 0 the next frame, and the
frame after it reads the entrance table (area/section/spawn) and sets `b04=5` with the entrance command. Tomba starts
moving one frame later: that is the frame in which Quick Load cancels the entrance.

## Other game state used

| Address | Meaning |
|---|---|
| `0x8009BCC8` | `GAME` (0x988 bytes): +0 selected area, +2 selected section, +0x10 health, +0x11 max health, +0x434 next area, +0x436 next section, +0x440 next spawn point |
| `0x8009C610/12/14` | `LOADED_AREA`, `LOADED_SECTION`, `LOADED_SPAWN_POINT` (inside `GAME`) |
| `0x8009C273..7A` | AREA14: Evil Pig introduction already seen (2), one byte per room 0–7 (`GCD`+0x20B) |
| `0x8009BCA2` | `GVARS_PLAYER_LANDED` (1 = on the ground; the pause menu refuses to open while 0) |
| `0x800A38B8` | `CAMERA_SCROLL` (0x84 bytes) |
| `0x1F8000C0..0x1F8000F7` | view camera (matrix, rotation, 16.16 position at +0x2C; integer x at `0x1F8000EE`, y at `0x1F8000F2`) |
| `0x1F800174` | camera position copies (0x18 bytes) |
| `0x1F8001C8` | `AXIS_FLAG` (bit 0: the player's horizontal axis is z) |
| `0x1F8001CE` | `LOAD_COMPLETE` |
| `0x1F8001D4` | current task pointer (task 0 = gameplay = `0x801FD800`) |
| `0x1F8001DC` | pending CD request (-1 = none) |
| `0x1F8001FC` | `JOYPAD_STATE` (buttons the game sees this frame) |
| `0x1F800200` | `Rand` seed (`Rand` at `0x80022570`: LCG ×0x41C64E6D + 0x3039, returns `(s + (s<0 ? 0xFFFF : 0)) >> 16`) |
| `0x1F8003D2` | `LOADED_LIST_FILE` (0 = LDSYS is the loaded list file) |
| `0x8009EB58..5B` | raw libpad buffer (status, type, buttons; active low) |
| `0x8009C9D8` | buttons held (active high) |

Task struct (`0x801FD800 + 0x70·n`): +0x48 `state0`, +0x4A `state1`, +0x4C `state2` (area mode; 7 = area transition),
+0x4E `step`, +0x68 load-game flag.

Contiguous sections: in some places the game changes `GAME.selectedSection` without loading anything (AREA00:
`updateA00ScrollController`, sections 0–2 after the river). `LOADED_SECTION` is the section whose data is in RAM; the
patch uses it to validate checkpoints and to restart.

Safe moment for Quick Save/Load/Restart/slot actions (otherwise `NOT AVAILABLE HERE: <letter>`):
`T` task not in an area mode, `S` area step ≠ 1, `G` load-game flag, `L` CD load in progress, `M` movie playing,
`A` `GAME` area ≠ loaded area, `P` pending CD request.

## Disc

| LBA | Contents |
|---|---|
| 23 (+273) | `SCUS_942.36` |
| 96058 | `/SYS` directory (`LDSYS.BIN` record: size) |
| 96085..96090 | `LDSYS.BIN`: 4 original sectors (0x1E18 bytes) + extension, up to 6 sectors in total |
| 96089..96094 | **`/SYSTEM` ISO directory on the original disc.** v0.38 overwrote its first sector (the ISO listing lost 32 of 200 files). Source builds move it to 105480 |
| 105480 | `ZZZ/DUMMY.DAT` (zero padding). In source builds it starts at 105486 and is 6 sectors shorter |

The game does not use the ISO file system at run time: it loads through the `FILE_LINKS` table (`0x800791A0`, 1060
entries, BCD MSF + size). That is why **three** LDSYS sizes must be updated: `FILE_LINKS[0].size` (`0x800791A4`), the
argument of its LoadRecord (`0x80077FB4`) and the ISO record.

## Rules when writing code

- R3000A (MIPS-I): no `TEQ`/traps, no branch-likely. Compile with `-march=mips1 -mno-check-zero-division`.
  `tools/r3000_lint.py` checks every build (extension `.text` and every `.exeN` section).
- Load delay slot: the instruction after `lw/lh/lb/...` sees the **old** value of the register. clang respects it in C;
  hand-written assembly needs a `nop` (the lint catches it).
- The extension has no separate `.bss`: `ld/module.ld` folds it into `.data`.
- State that must survive LDSYS reloads (the module is reloaded with every list-file load) → the RAM reserve, never
  `static` variables. Never put persistent data in thread stacks (see MEMORY_MAP.md).
- Draw only from `practiceHudDrawWrapper` (inside `drawGameplayScene`). Never draw from the dispatcher path.
- Don't touch `GAME` or the GPU while an area transition is running.
- Space is tight: the module has a hard end at `0x8009AFA8`. Move whole functions to dead EXE functions with
  `__attribute__((noinline, section(".exeN")))` and add the section to `ld/module.ld` with a size `ASSERT`.

## On-screen text

`drawDebugText(x, y, c, str)` (`0x80023AA4`) draws 8×8 sprites from the debug-font sheet (VRAM 320,256, 4 bpp,
16×16 glyph cells indexed by the ASCII byte). `c` selects the CLUT row at (368, 496+c): 0 white, 1 blue,
2 red/orange, 3 green. There are no PlayStation symbols or arrows in it. It appends primitives to the ordering-table
entry pointed to by `0x1F8001E0` (primitive buffer `0x800A1FF8` + 0x780 × index at `0x1F8001F4`, write pointer at
`0x8009C8A8`) and stops when the buffer is full (~110 characters per frame in total).

## Input-viewer icons

- Source: the AREA00 dialogue font (`/AREA00/D003.GAM`, a WFM3 font after GAM-LZ decompression, `tools/gamlz.py`),
  glyphs 79 ↑, 77 ↓, 101 ←, 102 →, 92 △, 94 ○, 83 ×, 93 □ (12×16, 4 bpp). Pixel indices: 1-2 arrow, 6 body, 7 ×, 8 △,
  9 □, 10 ○, 11-13 borders, 14-15 box/background. The game paints them with the dialogue palette (VRAM 352,483).
- In the EXE: `ReadTMD` `0x800617F0` (icons 0-6) and `DumpDrawEnv` `0x8005E468` (icon 7 + 2 palettes).
- In VRAM: 16×16 cells at (320 + 4k, 304), k = 0..7 → `drawDebugText` characters 0x60+2k/0x61+2k (top) and
  0x70+2k/0x71+2k (bottom); palettes at (368, 505) and (368, 506) = colours 9 and 10. Uploaded only on frames where a
  d-pad/face button is held.

## Evil Pig (AREA14, rooms 0–7)

- The pig of room N is the object of type 59+N in `OBJECT_POOL` (`0x800A5970`, 200 objects of 0xD4 bytes) **that has a
  destination table at +0x94**: room 3 (Fire Pig) has two other type-62 objects without one.
- Step +5 == 0 = teleport. State 0 picks a visible destination from its table (+0x94, 16 entries of 8 bytes
  {x, y, wait, subtype}) and stores the index at +0xAE. States 1–4 ≈ 80 frames; at the end of state 4 it moves to the
  destination; state 5 ≈ 60 frames.
- Cycle: teleport (step 0) → attack (1, `Rand` decides whether to attack) → wait (2, timer +0x20 = wait time of the
  current destination) → teleport. In room 7 the wait calls `Rand` when Tomba gets close. If the pig lands far from
  Tomba it goes back to state 0 (another, invisible teleport).
- Choice: mask of visible destinations (`(x − camX + 0xA0) < 0x141` and `(y − camY + 0x6E) < 0xDD`); up to 16 times
  `k = Rand() & 15` until `k` is visible; otherwise the first visible one; with none visible, 0.
  The other `Rand` users in the fight are the teleport rings (24 calls each), the attack decision and some projectiles.
- Screen projection in this plane: (x − camX + 160, y − camY + 110), view camera at `0x1F8000EE` / `0x1F8000F2`.

## Leaf butterflies (research notes, not used by the patch)

- AREA01 (Dwarf Forest) sections 0–1: every dust puff raised by Tomba (`spawnGroundDebris` `0x800EA16C`, landing,
  wall bump, jump out of a bump, steep slope slide every 8 frames) has a 1/16 chance (`Rand()&15 == 0`) to release a
  butterfly; at most 25 − caught-in-AREA01 alive. In that spot nothing else calls `Rand` (only the dust itself: 2 calls
  per puff + ~9 from its particles).
- AREA10: timed spawner (`0x8012C520`): 240-frame start delay, then every 60/120/180/240 frames (table `0x8012E80C`) a
  1/4 chance; spawns at the camera centre; at most 5 − caught-in-AREA10 alive; only where camera x < 3211 and y ≥ −89.
- Counters: alive `0x8009BCC1`, caught in AREA01 `0x8009C272`, caught in AREA10 `0x8009C330`; spawning stops when
  `0x8009C217 + 0x8009C41C` reaches 30. Spawn function `0x80113CB8`.
