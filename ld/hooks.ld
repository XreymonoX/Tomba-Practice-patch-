/* EXE patches (src/hooks.S), each section at its absolute RAM address. build.py copies them into
   SCUS_942.36 after checking the original bytes. */
OUTPUT_ARCH(mips)
SECTIONS {
  .h_dispatch     0x8001AC00 : { *(.h_dispatch) }
  .h_debugstub    0x8001AD60 : { *(.h_debugstub) }
  .h_cave         0x8001AD80 : { *(.h_cave) }
  .h_cavetail     0x8001AFE4 : { *(.h_cavetail) }
  .h_cam1         0x8001B340 : { *(.h_cam1) }   /* gameplayMainHandler  */
  .h_cam2         0x8001B7F4 : { *(.h_cam2) }   /* areaMode2Handler     */
  .h_cam4         0x8001C170 : { *(.h_cam4) }   /* areaMode4Handler     */
  .h_cam5         0x8001C4A0 : { *(.h_cam5) }   /* areaMode5Handler     */
  .h_cam6         0x8001C7C8 : { *(.h_cam6) }   /* areaMode6Handler     */
  .h_pausebranch  0x8001D860 : { *(.h_pausebranch) }
  .h_ldsysload    0x800222D4 : { *(.h_ldsysload) }
  .h_hud          0x80046364 : { *(.h_hud) }
  .h_r2           0x8004FD28 : { *(.h_r2) }
  .h_heap         0x8006B5E0 : { *(.h_heap) }
  /DISCARD/ : { *(.text) *(.data) *(.bss) *(.reginfo) *(.MIPS.abiflags) *(.pdr) *(.comment) *(.note*) }
}
ASSERT(SIZEOF(.h_cave) <= 0x1B0, "cave 0x8001AD80..0x8001AF30 overflow (.exe3 follows)")
ASSERT(SIZEOF(.h_r2) <= 0xFC, "computeRotatedQuad overflow")
ASSERT(SIZEOF(.h_heap) == 0x10, "heap patch must be exactly 4 instructions")
