/* Practice extension header (RAM 0x80099DC0, LDSYS offset 0x1E18).
   The EXE trampolines check these two words before jumping into the module,
   so nothing runs if LDSYS is not loaded or another file occupies that RAM. */
        .section .practice_header,"a"
        .globl  practiceHeader
practiceHeader:
        .ascii  "TPRC"                  /* 0x43525054 */
        .word   PRACTICE_BUILD_ID       /* version, defined by build.py */
