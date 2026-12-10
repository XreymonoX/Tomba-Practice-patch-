/*
 * Tomba! Practice — patches to the executable SCUS_942.36 (NTSC-U).
 *
 * Each section is linked at its absolute address (ld/hooks.ld) and build.py copies it
 * into the EXE at that address, after checking that the original bytes there match the
 * clean EXE. This file goes through cpp; build.py defines
 *
 *   PRACTICE_SIG_ADDR   RAM address of the extension signature
 *   PRACTICE_SIG0/1     the two signature words
 *   PRACTICE_ENTRY      per-frame entry (practiceExtensionEntry)
 *   PRACTICE_HUD        HUD wrapper (practiceHudDrawWrapper)
 *   PRACTICE_AFTER_CAMERA  practiceAfterSectionCamera (source builds only)
 *   LEGACY_V038         1 = reproduce v0.38 byte for byte (includes legacy padding words
 *                       and the unguarded call to the HUD wrapper)
 *
 * Address map (all in EXE code):
 *   0x8001AC00 gameplayStateDispatcher: first instruction -> trampoline
 *   0x8001AD60 displayDebugScreen (dead in retail): reduced to its prologue + a jump to its
 *              epilogue; its body 0x8001AD80..0x8001AFF8 becomes a code cave
 *              (0x8001AD80..0x8001AF30 here, 0x8001AF30..0x8001AFE4 = section .exe3 of the extension)
 *   0x8001B340/B7F4/C170/C4A0/C7C8  area handlers, step 0: jal initSectionCamera ->
 *              practiceSectionCameraHook (Quick Load / slot load: player and camera at the saved point)
 *   0x8001D860 updatePauseMenu: pause-menu branch -> R2 opens the save menu
 *   0x800222D4 queueSystemLoadList: forces the first LDSYS load if the extension is missing
 *   0x80046364 drawGameplayScene: jal drawHudIfShown -> HUD wrapper (all Practice text)
 *   0x8004FD28 computeRotatedQuad (no references in USA): code of the R2 shortcut
 *   0x8006B5E0 startup: libc heap 4 KB smaller -> reserve 0x801FEBF8..0x801FFBF8
 */
#define JTARGET(a) (a)

        .set    noreorder
        .set    noat

/* ------------------------------------------------------------------ dispatcher */
        .section .h_dispatch,"ax"
        j       practice_entry_trampoline
        nop

/* displayDebugScreen: keep the prologue and jump straight to its epilogue */
        .section .h_debugstub,"ax"
        addiu   $sp, $sp, -0x20
        sw      $ra, 0x18($sp)
        sw      $s1, 0x14($sp)
        sw      $s0, 0x10($sp)
        j       0x8001AFF8
        nop

/* ------------------------------------------------------------------ cave 0x8001AD80 */
        .section .h_cave,"ax"
        .globl  practice_entry_trampoline
practice_entry_trampoline:
        addiu   $sp, $sp, -0x30
        sw      $s0, 0x04($sp)
        sw      $s1, 0x08($sp)
        sw      $s2, 0x0c($sp)
        sw      $s3, 0x10($sp)
        sw      $s4, 0x14($sp)
        sw      $s5, 0x18($sp)
        sw      $s6, 0x1c($sp)
        sw      $s7, 0x20($sp)
        sw      $gp, 0x24($sp)
        sw      $fp, 0x28($sp)
        sw      $ra, 0x2c($sp)
        jal     practiceBridge
        nop
        lw      $s0, 0x04($sp)
        lw      $s1, 0x08($sp)
        lw      $s2, 0x0c($sp)
        lw      $s3, 0x10($sp)
        lw      $s4, 0x14($sp)
        lw      $s5, 0x18($sp)
        lw      $s6, 0x1c($sp)
        lw      $s7, 0x20($sp)
        lw      $gp, 0x24($sp)
        lw      $fp, 0x28($sp)
        lw      $ra, 0x2c($sp)
        addiu   $sp, $sp, 0x30
        /* instructions displaced from the original dispatcher */
        lui     $v0, 0x1f80
        lw      $v0, 0x1d4($v0)
        j       0x8001AC08
        nop
        .org    0x80        /* practiceBridge at 0x8001AE00 */

/* Called once per frame from the dispatcher (before it dispatches the current state). It does
   nothing while the CD loader is transferring (LOAD_COMPLETE == 0) or if the extension is not in
   RAM. The return value of the entry is ignored. */
        .globl  practiceBridge
practiceBridge:
        addiu   $sp, $sp, -0x10
        sw      $ra, 0x0c($sp)
        lui     $t0, 0x1f80
        lbu     $t1, 0x1ce($t0)         /* LOAD_COMPLETE */
#if !LEGACY_V038
        nop                             /* load delay slot: v0.38 read the previous $t1 here */
#endif
        beq     $t1, $zero, 1f
        nop
        lui     $t0, (PRACTICE_SIG_ADDR >> 16)
        ori     $t0, $t0, (PRACTICE_SIG_ADDR & 0xffff)
        lw      $t1, 0($t0)
        lui     $t2, (PRACTICE_SIG0 >> 16)
        ori     $t2, $t2, (PRACTICE_SIG0 & 0xffff)
        bne     $t1, $t2, 1f
        nop
        lw      $t1, 4($t0)
        lui     $t2, (PRACTICE_SIG1 >> 16)
        ori     $t2, $t2, (PRACTICE_SIG1 & 0xffff)
        bne     $t1, $t2, 1f
        nop
        jal     PRACTICE_ENTRY
        nop
1:      lw      $ra, 0x0c($sp)
        addiu   $sp, $sp, 0x10
        jr      $ra
        nop

/* queueSystemLoadList: $v0 = LOADED_LIST_FILE. Keeps the retail condition, but forces the
   LDSYS load if the extension is not present. */
        .globl  practiceEnsureLdsys
practiceEnsureLdsys:
        bnez    $v0, 1f
        nop
        lui     $t0, (PRACTICE_SIG_ADDR >> 16)
        ori     $t0, $t0, (PRACTICE_SIG_ADDR & 0xffff)
        lw      $t1, 0($t0)
        lui     $t2, (PRACTICE_SIG0 >> 16)
        ori     $t2, $t2, (PRACTICE_SIG0 & 0xffff)
        beq     $t1, $t2, 2f
        nop
1:      j       0x800222DC
        nop
2:      j       0x80022350
        nop

#if LEGACY_V038
        /* padding inherited from v0.25 (dead code, never executed) */
        .word   0, 0, 0, 0, 0x80000000
#else
/* drawGameplayScene: call the wrapper only if the extension is in RAM;
   otherwise the original drawHudIfShown. */
        .globl  practiceHudGuard
practiceHudGuard:
        lui     $t0, (PRACTICE_SIG_ADDR >> 16)
        ori     $t0, $t0, (PRACTICE_SIG_ADDR & 0xffff)
        lw      $t1, 0($t0)
        lui     $t2, (PRACTICE_SIG0 >> 16)
        ori     $t2, $t2, (PRACTICE_SIG0 & 0xffff)
        bne     $t1, $t2, 1f
        nop
        lw      $t1, 4($t0)
        lui     $t2, (PRACTICE_SIG1 >> 16)
        ori     $t2, $t2, (PRACTICE_SIG1 & 0xffff)
        bne     $t1, $t2, 1f
        nop
        j       PRACTICE_HUD
        nop
1:      j       0x8004E3EC
        nop

/* Step 0 of the area handlers (modes 1, 2, 4, 5, 6): replaces  jal initSectionCamera.
   After the spawn camera is initialised, and before the section objects are created, the
   extension may move the player and the camera (Quick Load or save-slot load in progress). */
        .globl  practiceSectionCameraHook
practiceSectionCameraHook:
        addiu   $sp, $sp, -0x18
        sw      $ra, 0x10($sp)
        jal     0x800246B0              /* original initSectionCamera */
        nop
        lui     $t0, (PRACTICE_SIG_ADDR >> 16)
        ori     $t0, $t0, (PRACTICE_SIG_ADDR & 0xffff)
        lw      $t1, 0($t0)
        lui     $t2, (PRACTICE_SIG0 >> 16)
        ori     $t2, $t2, (PRACTICE_SIG0 & 0xffff)
        bne     $t1, $t2, 1f
        nop
        lw      $t1, 4($t0)
        lui     $t2, (PRACTICE_SIG1 >> 16)
        ori     $t2, $t2, (PRACTICE_SIG1 & 0xffff)
        bne     $t1, $t2, 1f
        nop
        jal     PRACTICE_AFTER_CAMERA
        nop
1:      lw      $ra, 0x10($sp)
        addiu   $sp, $sp, 0x18
        jr      $ra
        nop
#endif

#if !LEGACY_V038
#define CAMHOOK(n, addr) \
        .section .h_cam##n,"ax"; \
        jal     practiceSectionCameraHook
CAMHOOK(1, 0x8001B340)
CAMHOOK(2, 0x8001B7F4)
CAMHOOK(4, 0x8001C170)
CAMHOOK(5, 0x8001C4A0)
CAMHOOK(6, 0x8001C7C8)
#endif

#if LEGACY_V038
        .section .h_cavetail,"ax"   /* 0x8001AFE4 */
        .word   0x80000000
#endif

/* ------------------------------------------------------------------ pause menu / R2 */
        .section .h_pausebranch,"ax"    /* 0x8001D860: was  beqz $v0,0x8001DE10 ; addiu $v0,$zero,1 */
        j       r2_menu_hook
        move    $at, $v0

        .section .h_r2,"ax"             /* 0x8004FD28 */
r2_menu_hook:
        beqz    $at, 1f
        addiu   $v0, $zero, 1           /* original delay slot */
        j       0x8001D868              /* original not-taken path */
        nop
1:      andi    $v1, $a0, 0x0200        /* R2 just pressed */
        bnez    $v1, 3f
        nop
2:      j       0x8001DE10              /* original branch target */
        nop
3:
#if !LEGACY_V038
        /* only with the "R2 SAVE" option of the Practice menu on (and Practice initialised) */
        lui     $at, 0x8020
        lw      $v1, -0x500($at)        /* UI_MAGIC 0x801FFB00 */
        lui     $at, 0x5350
        ori     $at, $at, 0x4431        /* "SPD1" */
        bne     $v1, $at, 2b
        lui     $at, 0x8020
        lbu     $v1, -0x1312($at)       /* UI_R2_ON 0x801FECEE */
        nop
        beqz    $v1, 2b
        nop
#endif
        addiu   $a0, $zero, 10
        jal     0x80020058              /* SfxPlay2(10, 10) */
        addiu   $a1, $zero, 10
        jal     0x8001D610              /* openMenuScreen(4): save menu */
        addiu   $a0, $zero, 4
        j       0x8001DE10
        nop

/* ------------------------------------------------------------------ LDSYS */
        .section .h_ldsysload,"ax"      /* 0x800222D4: was  beqz $v0,... */
        j       practiceEnsureLdsys

/* ------------------------------------------------------------------ HUD */
        .section .h_hud,"ax"            /* 0x80046364: was  jal drawHudIfShown */
#if LEGACY_V038
        jal     PRACTICE_HUD
#else
        jal     practiceHudGuard
#endif
        nop

/* ------------------------------------------------------------------ heap reserve */
        .section .h_heap,"ax"           /* 0x8006B5E0..0x8006B5EF */
        lui     $at, 0x8009
        subu    $a1, $v0, $v1
        subu    $a1, $a1, $a0
        addiu   $a1, $a1, -0x1000       /* libc heap 4 KB smaller: reserve for Practice */
