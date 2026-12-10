# Memory map: every free space used by the patch

This document lists **all** the space the patch takes from the game (RAM, VRAM, executable, disc), how each region was
proven free, how much is left, and the regions that look free but are **not**. Addresses are USA (SCUS-94236).
The scripts in `tools/research/` reproduce every measurement (see the end of this file).

> "Measured" below means measured in the Tombi-Decomp `psxemu` HLE interpreter. Real hardware has been used by the
> author for v0.38.13 and earlier features; the VRAM save-state region and the two newest dead functions are verified
> in the interpreter and statically, not yet on every area on hardware.

## 1. Extension module in LDSYS (RAM `0x80099DC0..0x8009AFA8`)

| Item | Value |
|---|---|
| File | `SYS/LDSYS.BIN`, loaded at `0x80097FA8` (list file 0) |
| Original size | 0x1E18 bytes (4 sectors) |
| Module start | file offset 0x1E18 = RAM `0x80099DC0` (right after the original data; retail already padded this area) |
| Hard end | `0x8009AFA8`: 6 sectors from `0x80097FA8`; the EXE BSS starts at `0x8009AFB0` |
| Capacity | 4584 bytes |
| Used (v0.38.15-dev / qsfix) | 4232 / 4184 bytes (352 / 400 free) |
| Why it is safe | LDAR list files (one per area) load to the same base but are ≤ 2 sectors (end ≤ `0x80098FA8`); the module survives them. LDSYS is reloaded when needed (`queueSystemLoadList`), and `practiceEnsureLdsys` forces that load if the module signature is missing. |

The module starts with the signature `"TPRC"` + build id; every EXE hook checks it before calling into the module.

## 2. Disc

| Region | Use |
|---|---|
| LBA 96085.. (LDSYS) | grown from 4 to up to 6 sectors |
| LBA 96089..96094 | originally the `/SYSTEM` ISO directory; moved to **LBA 105480**, the first 6 sectors of `ZZZ/DUMMY.DAT` (all zero; `DUMMY.DAT` now starts at 105486 and is 6 sectors shorter). `build.py` asserts that no `FILE_LINKS` entry points into those sectors and that they are empty. |
| `FILE_LINKS[0].size` `0x800791A4`, LoadRecord argument `0x80077FB4`, ISO record | the three LDSYS sizes, all rewritten |

## 3. Dead code in the executable (`SCUS_942.36`)

All of these are functions with **no callers**: no `jal`/`j`, no 32-bit pointer and no `lui`/`addiu` pair to them in the
EXE nor in any file of the disc; no callers in any version of the decompilation; for the newer ones also no references
in RAM with the overlays of 10 areas loaded and never executed in those areas. Bounds were checked (`jr ra` + delay
slot right before the start and at the end).

| Region | Size | Original function | Used for | Free |
|---|---|---|---|---|
| `0x8001AD60..0x8001AD7F` | 32 B | `displayDebugScreen` prologue | stub: prologue + jump to its epilogue (`.h_debugstub`) | – |
| `0x8001AD80..0x8001AF30` | 432 B | `displayDebugScreen` body (debug menu, unreachable in retail) | trampoline, `practiceBridge`, `practiceEnsureLdsys`, `practiceHudGuard`, `practiceSectionCameraHook` (`.h_cave`) | 0 |
| `0x8001AF30..0x8001AFE4` | 180 B | rest of the `displayDebugScreen` body | `.exe3`: `pigPredict` + marker strings (174 B) | 6 B |
| `0x8004FD28..0x8004FE24` | 252 B | `computeRotatedQuad` (no references in USA) | R2 hook (`.h_r2`, 104 B) | **148 B** at `0x8004FD90` |
| `0x800448D4..0x80044B0C` | 568 B | `probeSlopeFloorAt` | `.exe6`: `practiceAfterSectionCamera` (520 B) | 48 B |
| `0x8005606C..0x80056284` | 536 B | `pushObjectOutOfObjectBoxD` | `.exe7`: `ckTransfer`, `slotArrival` (416 B) | 120 B |
| `0x8005DE90..0x8005DFA0` | 272 B | Psy-Q `DumpTPage` + `DumpClut` | `.exe2`: `uploadIcons` (272 B) | 0 |
| `0x8005E468..0x8005E508` | 160 B | Psy-Q `DumpDrawEnv` (start) | icon 7 + 2 icon palettes (data) | – |
| `0x8005E508..0x8005E694` | 396 B | rest of `DumpDrawEnv` + `DumpDispEnv` | `.exe1`: `pigMark`, `pigVisible` (388 B) | 8 B |
| `0x8005FAB8..0x8005FCD0` | 536 B | Psy-Q `SetDrawEnv` (the game uses `SetDrawEnv2`) | `.exe5`: `pigMarker`, `pigCountdown` (520 B) | 16 B |
| `0x800617F0..0x80061A9C` | 684 B | Psy-Q `ReadTMD` | icons 0–6 (data, 672 B) | 12 B |
| `0x8006B5E0..0x8006B5EF` | 16 B | startup code (`start`) | heap-size patch (4 instructions, same length) | – |

Other EXE patch sites (replaced instructions, no space taken): `0x8001AC00` (dispatcher), `0x8001B340`, `0x8001B7F4`,
`0x8001C170`, `0x8001C4A0`, `0x8001C7C8` (`jal initSectionCamera` in the area handlers), `0x8001D860` (pause menu
branch), `0x800222D4` (`queueSystemLoadList`), `0x80046364` (`jal drawHudIfShown`).

**Verified dead but not used yet** (same checks): `probeFloorSegmentBelow` `0x80045570` (528 B), `scriptLoadHeader`
`0x8003BF58` (460 B), `func_80026228` (456 B), `func_80025E74` (424 B), `probeSlopeAngleAt` `0x80045174` (412 B).
Smaller: `GetODE` `0x8005F900` (48 B).

**Do not use** (they look dead but are not, or cannot be tested): `LoadTPage` and the `Pad*` functions (have callers);
`DrawOTagEnv`, `SetGraphReverse`, `SetGraphQueue`, `SetGraphDebug`, `DrawSyncCallback` (intercepted by the interpreter's
HLE, so they cannot be verified there).

How to add a new region: run `dead_code_scan.py`, check the decompilation for callers, run `dead_code_runtime.py` over
many areas, check the bounds, then add `.exeN ADDR : { *(.exeN*) }` (in address order) plus a size `ASSERT` to
`ld/module.ld`. `build.py` copies every `.exe*` section into the EXE, lints it as R3000A code and refuses overlaps with
the hook patches.

## 4. RAM

### 4.1 What is at the top of RAM (fixed addresses used by the game)

| Range | Owner |
|---|---|
| `0x800A3348..~0x801FD2FF` | game load buffers (`LOAD_BUFFER` onwards). Measured: data reaches `0x801FD2FB` in every area visited |
| `0x801FD300..0x801FD800` | **apparently free (~1.25 KB)**, not used by the patch |
| `0x801FD800..0x801FD94F` | task/thread table: 3 entries of 0x70 bytes (stack top at +8, gp at +0x10) |
| `..0x801FE400` | task 0 stack (the game), grows down; measured down to ~`0x801FE120` |
| `0x801FE400..0x801FEC00` | thread 1 stack: boot logos / intro only |
| `0x801FEC00..0x801FF400` | **thread 2 stack: the CD loader, created on every area load.** Measured down to `0x801FF378`. Never store persistent data here |
| `0x801FFC00..0x801FFFF8` | main stack (1 KB declared); measured never below `0x801FFF70` |

The game never calls `malloc`: the libc heap (`InitHeap(LOAD_BUFFER, …)`) is unused, and the 4 KB "heap reduction" at
`0x8006B5E0` only guarantees that any future heap use stays below `0x801FEBF8`. The thread stacks are fixed addresses
(`initTasks`), not heap allocations.

### 4.2 The Practice reserve (`0x801FEBF8..0x801FFBF8`)

| Address | Use | Lifetime |
|---|---|---|
| `0x801FECD8` | `SL_TOKEN` (`LTOK`): slot load in progress | until the saved section loads |
| `0x801FECDC` | menu action: 1 SAVE 1, 2 SAVE 2, 3 LOAD 1, 4 LOAD 2 | one frame |
| `0x801FECDD` | slot + 1 whose `GAME` is restored on arrival (`GAME_PENDING`) | until the saved section loads |
| `0x801FECE0` | `QL_TOKEN` (`QTOK`) | one frame |
| `0x801FECE4` | message argument (blocking letter / slot digit) | message |
| `0x801FECE5..E7` | BOSS option, menu cursor, INPUT option | persistent |
| `0x801FECE8..ED` | section entrance: loaded area/section, health, max health | persistent |
| `0x801FECEE` | R2 SAVE option (read by the EXE R2 hook) | persistent |
| `0x801FECEF` | PIG option | persistent |
| `0x801FECF0` | `RS_TOKEN` (`RTOK`): Practice restart | one frame |
| `0x801FED00..0x801FF0FF` | input-viewer icon buffer (32 words × 16 rows) | inside one frame (overlaps the bottom of the thread-2 stack range, never at the same time) |
| `0x801FF400..0x801FF4F7` | `META`: checkpoint metadata being saved/loaded | from a load request until the player settles |
| `0x801FF4F8..0x801FFAF7` | **free (1536 B)**; was the end of the old Quick Save copy | – |
| `0x801FFAF8..0x801FFAFF` | controls state: `PRC1`, `chordArmed`, `restorePending`, `settleFrames`, message id | persistent |
| `0x801FFB00..0x801FFB07` | menu state: `SPD1`, `UI_OPEN`, `UI_SPEED_ON`, `UI_LATCH`, message timer | persistent |
| `0x801FFB08..0x801FFBF7` | free | – |

`0x801FEBF8..0x801FECD7` and `0x801FF100..0x801FF3FF` are free of patch data on purpose (thread 2 stack top region and
old checkpoint area). Before v0.38.15 the Quick Save copy lived at `0x801FF150..0x801FFAF7` and the thread-2 stack
overwrote `GAME`+0x208..0x290 of it on every area load (`tests/qs_roundtrip_test.py` shows the corruption on v0.38.14).

## 5. VRAM

| Region | Use |
|---|---|
| x 896..1023, y 480..490 | checkpoint slot 0 (Quick Save) |
| x 768..895, y 480..490 | slot 1 |
| x 640..767, y 480..490 | slot 2 (variant `full` only uses slots 1–2 from the menu) |
| (per slot) y 480..489, 122 px wide | `GAME` (0x988 bytes = 1220 halfwords) |
| (per slot) y 490, 128 px wide | `META` (0x100 bytes) |
| x 320..351, y 304..319 | input-viewer icons, in the lowercase rows of the debug font page (re-uploaded when needed) |
| x 368..383, y 505..506 | input-viewer palettes (CLUT rows 9 and 10 of `drawDebugText`) |

Evidence for the save-state region: the game uses 512×240 double buffering (y 0..479), so y ≥ 480 is never a
framebuffer; with every zero 16×16 block filled with a pattern, areas 1–6, 8–10, 13 and 14 (each entered, walked and
with the pause menu opened) never wrote to x ≥ 384, y ≥ 480. Areas 7, 11, 12 and 15–21 could not be measured (the
interpreter does not load them or stops). Transfers use even widths (122 and 128) and `DrawSync(0)`; the GPU is never
used during an area transition. VRAM contents are lost on power-off/reset, so the slots are too.

CLUT rows 505 and 506 (x 368..383) were free in every area tested for the icons.

## 6. Reproducing the measurements

All scripts need `TOMBI_DECOMP_TOOLS` pointing at `Tombi-Decomp/tools` (or a clone in `third_party/Tombi-Decomp`) and a
`BOOT.state` made with `tests/mkboot.py` from the same image.

| Script | Question it answers |
|---|---|
| `tools/research/dead_code_scan.py CLEAN.bin symbol_addrs_scus94236.txt [MIN]` | static dead-function candidates |
| `tools/research/dead_code_runtime.py IMG BOOT AREAS ADDR:SIZE,...` | references in RAM with overlays loaded + execution |
| `tools/research/vram_survey.py IMG BOOT AREAS out.json` | VRAM blocks no area writes |
| `tools/research/high_ram_survey.py IMG BOOT AREAS` | how high the game's data reaches below the task table |
| `tools/research/reserve_writers.py IMG BOOT AREA` | who writes into the reserve during a load (finds thread stacks) |
