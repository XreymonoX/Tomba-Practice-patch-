# Patches

| File | Applies to | Result |
|---|---|---|
| `Tomba_Practice_v0.38.15-dev.xdelta` | `Tomba! (USA).bin` | `Tomba_Practice_v0.38.15-dev.bin` (latest, with SAVE/LOAD slots) |
| `Tomba_Practice_v0.38.14-qsfix.xdelta` | `Tomba! (USA).bin` | `Tomba_Practice_v0.38.14-qsfix.bin` (v0.38.14 + Quick Save fix) |

Base image: *Tomba!* USA (SCUS-94236), single-track BIN, 280 193 760 bytes, SHA-1 `c259ec7ff6ef4163913991f4e4db2eff71702818`.

```sh
xdelta3 -d -s "Tomba! (USA).bin" Tomba_Practice_v0.38.15-dev.xdelta Tomba_Practice_v0.38.15-dev.bin
sha1sum -c SHA1SUMS --ignore-missing
```

Copy the matching `.cue` next to the output `.bin` (the cue refers to the bin by that exact file name).

These files are exactly what `build.py` produces from the sources in this repository (`--variant full` / `--variant qsfix`).
