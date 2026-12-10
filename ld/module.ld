OUTPUT_ARCH(mips)
ENTRY(practiceExtensionEntry)
/* Practice extension inside SYS/LDSYS.BIN (loaded at 0x80097FA8).
   It starts at file offset 0x1E18 = RAM 0x80099DC0, right after the original LDSYS data
   (up to v0.38.5 it started at 0x2008 = 0x80099FB0).
   Hard limit: 0x8009AFA8 (6 LDSYS sectors; the EXE BSS starts at 0x8009AFB0).
   The .exeN sections are linked at addresses inside dead code of the EXE; build.py strips them from
   the LDSYS blob and writes them into SCUS_942.36 instead (see docs/MEMORY_MAP.md). */
SECTIONS {
  /* code placed in dead EXE functions (build.py copies it there), in address order */
  .exe3 0x8001AF30 : { *(.exe3) *(.exe3.*) }  /* tail of the displayDebugScreen body, after .h_cave */
  .exe6 0x800448D4 : { *(.exe6*) }     /* probeSlopeFloorAt (never called; verified statically, in RAM and at run time) */
  .exe7 0x8005606C : { *(.exe7*) }     /* pushObjectOutOfObjectBoxD (never called; verified statically, in RAM and at run time) */
  .exe2 0x8005DE90 : { *(.exe2*) }     /* DumpTPage + DumpClut */
  .exe1 0x8005E508 : { *(.exe1*) }     /* rest of DumpDrawEnv + DumpDispEnv, after the icon data */
  .exe5 0x8005FAB8 : { *(.exe5*) }     /* SetDrawEnv (no references; the game uses SetDrawEnv2) */
  . = 0x80099DC0;
  .header : { KEEP(*(.practice_header)) }
  .text   : { *(.text.practiceTryControls) *(.text*) } =0
  .rodata : { *(.rodata*) }
  .data   : { *(.data*) *(.sdata*) *(.sbss*) *(.bss*) *(COMMON) . = ALIGN(4); }
  __module_end = .;
  /DISCARD/ : { *(.comment) *(.note*) *(.mdebug*) *(.pdr) *(.reginfo) *(.MIPS.abiflags) *(.gnu.attributes) }
}
ASSERT(__module_end <= 0x8009AFA8, "extension does not fit in 6 LDSYS sectors / before the BSS")
ASSERT(SIZEOF(.exe1) <= 0x18C, "cave 0x8005E508..0x8005E694 overflow")
ASSERT(SIZEOF(.exe2) <= 0x110, "cave 0x8005DE90..0x8005DFA0 overflow")
ASSERT(SIZEOF(.exe3) <= 0xB4, "cave 0x8001AF30..0x8001AFE4 overflow")
ASSERT(SIZEOF(.exe5) <= 0x218, "SetDrawEnv cave overflow")
ASSERT(SIZEOF(.exe6) <= 0x238, "probeSlopeFloorAt cave overflow")
ASSERT(SIZEOF(.exe7) <= 0x218, "pushObjectOutOfObjectBoxD cave overflow")
