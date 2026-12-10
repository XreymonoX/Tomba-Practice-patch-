/*
 * Tomba! Practice — Quick Save / Quick Load / Restart Section / save slots (practiceTryControls).
 *
 * Called once per frame from practiceExtensionEntry while the Practice menu is closed.
 *
 *   L2 + START   Quick Save: checkpoint slot 0 (position, camera, RNG seed, whole GAME block)
 *   L2 + SELECT  Quick Load: restores slot 0 in the same section (no CD access) and places Tomba
 *   L1 + SELECT  Restart Section: restarts the section from the loaded spawn point.
 *                With BOSS ON in an Evil Pig room of AREA14 the fight restarts as the first time:
 *                the boss introduction plays again and Tomba gets the health he entered with.
 *   Practice menu SAVE 1/2, LOAD 1/2 (variant "full"): two save-state slots. Loading from another
 *                section or area performs a normal area transition (loading screen) and places
 *                Tomba when it finishes; in an Evil Pig room the fight starts from the introduction.
 *
 * Since v0.38.15 the three checkpoints (Quick Save = slot 0, slots 1 and 2) live in VRAM, in a region
 * the game never uses (see ckRect and docs/MEMORY_MAP.md). Before, the Quick Save copy lived at
 * 0x801FF150..0x801FFAF7 and the CD loader thread (thread 2, stack from 0x801FF400 downwards)
 * overwrote part of the GAME copy on every area load.
 *
 * Quick Load / slot load in three steps (restorePending):
 *   1  GAME restored and the section restarted; waiting for the first stable gameplay frame.
 *   2  Position applied; waiting for playerInitMode to start the section entrance
 *      (player b04 != 0). In that frame, before the player moves, the entrance is cancelled:
 *      normal mode, standing still, without the entrance invulnerability, with the saved facing,
 *      ground flag (GVARS_PLAYER_LANDED) and RNG seed.
 *   0  Done.
 * Without step 2 (v0.38 and older) Tomba walked forward for ~19 frames and braked for another
 * ~7 after every Quick Load.
 *
 * Since v0.38.3 step 1 happens inside the section restart itself: the EXE calls
 * practiceAfterSectionCamera right after initSectionCamera (step 0 of the area handler) and before
 * the objects are created. The player, the movement axes and the whole camera are placed there, so
 * the section is built around the saved point: the camera does not travel from the spawn point and
 * camera-dependent platforms/objects exist when Tomba appears.
 *
 * Origin: v0.32 (control logic), rewritten readable in v0.38.2-dev.
 */
#include "practice_min.h"

/* Base addresses that clang cannot treat as constants (empty, non-volatile asm: reused within each
   function). Every access then becomes  l?/s? offset(base)  instead of  lui+ori+l?/s?, which saves a
   lot of space in the extension. */
static __inline__ unsigned char *hideBase(u32 a)
{
    unsigned char *p;
    __asm__("" : "=r"(p) : "0"(a));
    return p;
}
#define PS_BASE 0x801FF000u           /* Practice state (heap reserve) */
#define PS(t, a) (*(volatile t *)(hideBase(PS_BASE) + ((a) - PS_BASE)))

extern short LOADED_AREA, LOADED_SECTION, LOADED_SPAWN_POINT;
extern void setAreaModeFromSection(void);
extern void *memcpy(void *dst, const void *src, u32 n);

/* pad (libpad buffer, active low) */
#define PAD_STATUS   (*(volatile u8 *)0x8009EB58)
#define PAD_TYPE     (*(volatile u8 *)0x8009EB59)
#define PAD_BUTTONS  (*(volatile u16 *)0x8009EB5A)

#define GAME_ADDR    0x8009BCC8
#define GAME         ((volatile u8 *)hideBase(GAME_ADDR))
#define GAME_AREA    (*(volatile u16 *)(GAME + 0))
#define GAME_SECTION (*(volatile u16 *)(GAME + 2))
#define GAME_SIZE    0x988u
#define PENDING_CD   (*(volatile s16 *)0x1F8001DC)
/* 1 = Tomba on the ground. Set by the end of the section entrance or by a landing;
   updatePauseMenu does not open menus (R2, inventory) while it is 0. */
#define GVARS_PLAYER_LANDED (*(volatile u8 *)0x8009BCA2)

/* player object (TObj at 0x800A5398) */
#define PLAYER_OBJ   0x800A5398u
#define PL_U8(o)     (*(volatile u8 *)(hideBase(PLAYER_OBJ) + (o)))
#define PL_U16(o)    (*(volatile u16 *)(hideBase(PLAYER_OBJ) + (o)))
#define PL_S16(o)    (*(volatile s16 *)(hideBase(PLAYER_OBJ) + (o)))
#define PL_U32(o)    (*(volatile u32 *)(hideBase(PLAYER_OBJ) + (o)))
#define PL_ACTIVE    PL_U8(0x00)     /* 1 normal, 3 intangible (entrance) */
#define PL_VISIBLE   PL_U8(0x01)
#define PL_MODE      PL_U8(0x04)     /* b04: 0 init, 1 normal, 2 hurt, 5 event/entrance, 6 forced */
#define PL_STEP      PL_U8(0x05)
#define PL_STATE     PL_U8(0x06)
#define PL_SUBSTEP   PL_U8(0x07)
#define PL_X         PL_U32(0x10)
#define PL_Y         PL_U32(0x14)
#define PL_Z         PL_U32(0x18)
#define PL_TIMER     PL_S16(0x20)
#define PL_W22       PL_S16(0x22)    /* intangibility countdown after entering */
#define PL_ANIMFRAME PL_U16(0x2E)    /* bit 0: facing left */
#define PL_VELH      PL_S16(0x80)
#define PL_VELV      PL_S16(0x82)
#define PL_ROT       PL_U32(0x88)

/* Checkpoints in VRAM, in a free region below the framebuffers (the game uses 512x240 double buffering,
   y 0..479) and outside the texture pages and CLUTs of every measured area. Slot s: column
   x = 896 - 128*s, rows 480..490.
     GAME (0x988 bytes) -> 122x10 rect at y 480;  metadata (0x100 bytes) -> 128x1 rect at y 490
   The metadata is staged in RAM at META (0x801FF400: above the thread-2 stack, which ends at 0x801FF400
   and grows down, and outside the icon buffer). */
typedef struct { s16 x, y, w, h; } RECT;
extern void LoadImage(RECT *r, void *p);
extern void StoreImage(RECT *r, void *p);
extern int DrawSync(int mode);
#define META_ADDR    0x801FF400u
#define META         (&PS(u32, META_ADDR))
enum { CK_MAGIC, CK_X, CK_Y, CK_Z, CK_ROT, CK_AREASECT, CK_FLAGS, CK_SEED, CK_SPAWN };
/* CK_FLAGS: bit 0 facing left, bits 8-15 GVARS_PLAYER_LANDED, bits 16-31 AXIS_FLAG
   CK_SPAWN: bits 0-15 LOADED_SPAWN_POINT, 16-23 GAME[4], 24-31 GAME[5] */
#define CK_TAG       0x534C4F54u     /* "TOLS" */
#define META_CAMSCROLL (META_ADDR + 0x24)          /* 0x84 bytes */
#define META_VIEWCAM   (META_ADDR + 0xA8)          /* 0x38 bytes */
#define META_CAMCOPY   (META_ADDR + 0xE0)          /* 0x18 bytes, ends at META+0xF8 */
#define RAND_SEED      (*(volatile u32 *)0x1F800200u)
/* slot load in progress through an area transition: consumed by practiceAfterSectionCamera when the
   saved section finishes loading */
#define SL_TOKEN        PS(u32, 0x801FECD8u)
#define SL_TOKEN_TAG    0x4B4F544Cu                /* "LTOK" */
/* action requested from the Practice menu (written by practice_ui.c): 1 SAVE 1, 2 SAVE 2, 3 LOAD 1, 4 LOAD 2 */
#define MENU_ACTION     PS(u8, 0x801FECDCu)
/* slot + 1 whose load is in progress: practiceAfterSectionCamera restores its GAME block when the saved
   section finishes loading */
#define GAME_PENDING    PS(u8, 0x801FECDDu)

/* single-use token: set by Quick Load right before restarting the section and consumed by
   practiceAfterSectionCamera in that same frame. No other section restart ever sees it. */
#define QL_TOKEN        PS(u32, 0x801FECE0u)
#define QL_TOKEN_TAG    0x4B4F5451u                /* "QTOK" */
/* same for the Practice section restart */
#define RS_TOKEN        PS(u32, 0x801FECF0u)
#define RS_TOKEN_TAG    0x4B4F5452u                /* "RTOK" */
/* state when the section was entered through a normal game path (not QL nor a Practice restart) */
#define ENTRY_KEY       PS(u32, 0x801FECE8u)  /* loaded area<<16 | section */
#define ENTRY_HEALTH    PS(u8, 0x801FECECu)
#define ENTRY_MAXHEALTH PS(u8, 0x801FECEDu)
/* BOSS option of the Practice menu (written by practice_ui.c) */
#define UI_BOSS_ON      PS(u8, 0x801FECE5u)
/* AREA14: one byte per section (0-7, Evil Pig rooms). 2 = the boss already said its introduction;
   evilPigBossIntroTalk checks it and skips the intro when it is 2. (GCD+0x20B, inside GAME) */
#define BOSS_AREA       14
#define BOSS_SECTIONS   8
#define BOSS_INTRO_SEEN ((volatile u8 *)0x8009C273u)

/* camera */
#define CAMERA_SCROLL   0x800A38B8u                /* CameraScroll, 0x84 bytes */
#define CAMSCROLL_SIZE  0x84u
#define VIEW_CAMERA     0x1F8000C0u                /* matrix + rot + pos, 0x38 bytes */
#define VIEWCAM_SIZE    0x38u
#define CAM_COPY        0x1F800174u                /* copies of the camera position, 0x18 bytes */
#define CAMCOPY_SIZE    0x18u
/* bit 0: the player horizontal axis is z (rotated stretches); set by the spawn row */
#define AXIS_FLAG       (*(volatile u16 *)0x1F8001C8)
#define PL_AXIS_H       PL_U32(0x40)
#define PL_AXIS_D       PL_U32(0x44)

#define STATE_MAGIC     PS(u32, 0x801FFAF8u)
#define GAME_NEXT_AREA  (*(volatile u16 *)(GAME + 0x434))
#define GAME_NEXT_SECT  (*(volatile u16 *)(GAME + 0x436))
#define GAME_NEXT_SPAWN (*(volatile u16 *)(GAME + 0x440))
#define STATE_TAG       0x50524331u  /* "PRC1" */
#define chordArmed      PS(u8, 0x801FFAFCu)
#define restorePending  PS(u8, 0x801FFAFDu)
#define settleFrames    PS(u8, 0x801FFAFEu)
/* on-screen message (drawn by practiceHudDrawWrapper) */
#define practiceMsgId    PS(u8, 0x801FFAFFu)
#define practiceMsgTimer PS(u8, 0x801FFB07u)
enum { MSG_NONE, MSG_QL_NO_SAVE, MSG_QL_OTHER_SECTION, MSG_QS_DONE, MSG_QL_DONE, MSG_RESTART_DONE, MSG_BLOCKED, MSG_BOSS_RESTART,
       MSG_ST_SAVED, MSG_ST_LOADED, MSG_ST_EMPTY };
#define practiceMsgArg PS(u8, 0x801FECE4u)   /* letter of the blocking condition / slot number */
#define MSG_FRAMES 90
#define MSG_FRAMES_SHORT 45

static void showMsg(u8 id, u8 frames) { practiceMsgId = id; practiceMsgTimer = frames; }

#define SAVE_CHORD    0x0108u        /* L2 + START  */
#define LOAD_CHORD    0x0101u        /* L2 + SELECT */
#define RESTART_CHORD 0x0401u        /* L1 + SELECT */
#define CONSUMED_MASK 0x0509u        /* L1 L2 START SELECT: the game does not see them that frame */
#define SETTLE_LIMIT  30             /* maximum frames waiting for playerInitMode */

enum { ACTION_NONE, ACTION_SAVE, ACTION_LOAD, ACTION_RESTART };

static int isAreaMode(u16 m) { return m == 1 || m == 2 || m == 4 || m == 5 || m == 6; }
static u32 loadedAreaSection(void) { return ((u32)(u16)LOADED_AREA << 16) | (u16)LOADED_SECTION; }

static void ckRect(RECT *r, int slot, int meta)
{
    r->x = (s16)(896 - 128 * slot);
    r->y = meta ? 490 : 480;
    r->w = meta ? 128 : 122;       /* even widths: GAME = 122x10 halfwords, metadata = 128x1 */
    r->h = meta ? 1 : 10;
}

/* VRAM <-> RAM: always the metadata; with game != 0 also GAME (directly from/to GAME) */
__attribute__((noinline, section(".exe7"))) static void ckTransfer(int slot, int game, int store)
{
    RECT r;
    ckRect(&r, slot, 1);
    if (store) LoadImage(&r, (void *)META_ADDR); else StoreImage(&r, (void *)META_ADDR);
    if (game) {
        ckRect(&r, slot, 0);
        if (store) LoadImage(&r, (void *)GAME_ADDR); else StoreImage(&r, (void *)GAME_ADDR);
    }
    DrawSync(0);
}

static void saveCheckpoint(int slot)
{
    volatile u32 *b = META;
    b[CK_MAGIC] = CK_TAG;
    b[CK_X] = PL_X;
    b[CK_Y] = PL_Y;
    b[CK_Z] = PL_Z;
    b[CK_ROT] = PL_ROT;
    b[CK_AREASECT] = loadedAreaSection();
    b[CK_FLAGS] = (PL_ANIMFRAME & 1u) | ((u32)GVARS_PLAYER_LANDED << 8) | ((u32)AXIS_FLAG << 16);
    b[CK_SEED] = RAND_SEED;
    b[CK_SPAWN] = (u16)LOADED_SPAWN_POINT | ((u32)GAME[4] << 16) | ((u32)GAME[5] << 24);
    memcpy((void *)META_CAMSCROLL, (const void *)CAMERA_SCROLL, CAMSCROLL_SIZE);
    memcpy((void *)META_VIEWCAM, (const void *)VIEW_CAMERA, VIEWCAM_SIZE);
    memcpy((void *)META_CAMCOPY, (const void *)CAM_COPY, CAMCOPY_SIZE);
    ckTransfer(slot, 1, 1);
}

static void applyCheckpointPosition(void)
{
    volatile u32 *b = META;
    PL_X = b[CK_X];
    PL_Y = b[CK_Y];
    PL_Z = b[CK_Z];
    PL_ROT = b[CK_ROT];
}

/* Arrival of a slot load (from practiceAfterSectionCamera): the slot's GAME block is restored before the
   objects are created. GAME is never touched during the transition itself: restoring it earlier made the
   code of the area being left run with another area's data, and Tomba kept executing steps from the old
   area's overlay while it was being replaced (crash). In an Evil Pig room the fight starts from the
   introduction, with the saved health, and Tomba enters through the spawn point: the arrival counts as a
   normal entrance (it records the entrance health for the BOSS restart). */
__attribute__((noinline, section(".exe7"))) static void slotArrival(void)
{
    volatile u32 *b = META;
    int slot = GAME_PENDING - 1;
    GAME_PENDING = 0;
    if (b[CK_AREASECT] == loadedAreaSection()) {
        ckTransfer(slot, 1, 0);
        if (LOADED_AREA == BOSS_AREA && (u16)LOADED_SECTION < BOSS_SECTIONS) {
            BOSS_INTRO_SEEN[(u16)LOADED_SECTION] = 0;
            SL_TOKEN = 0;
            restorePending = 0;
        }
    } else {
        SL_TOKEN = 0;
        restorePending = 0;
    }
}

/* Called by the EXE in step 0 of every area handler, right after initSectionCamera.
   It only acts during a Quick Load or a slot load (restorePending == 1). */
__attribute__((section(".exe6"))) void practiceAfterSectionCamera(void)
{
    volatile u32 *b = META;
    u32 flags;

    if (GAME_PENDING) slotArrival();
    if (QL_TOKEN != QL_TOKEN_TAG && !(SL_TOKEN == SL_TOKEN_TAG && b[CK_AREASECT] == loadedAreaSection())) {
        if (RS_TOKEN == RS_TOKEN_TAG) {     /* Practice restart: not a new entrance */
            RS_TOKEN = 0;
            return;
        }
        /* normal entrance (transition, death, ...): remember the health on entry */
        ENTRY_KEY = loadedAreaSection();
        ENTRY_HEALTH = GAME[0x10];
        ENTRY_MAXHEALTH = GAME[0x11];
        return;
    }
    QL_TOKEN = 0;
    SL_TOKEN = 0;
    if (restorePending != 1 || b[CK_MAGIC] != CK_TAG || b[CK_AREASECT] != loadedAreaSection())
        return;

    /* movement axes as they were (initPlayerAtSpawn set them from the spawn row) */
    flags = b[CK_FLAGS];
    AXIS_FLAG = (u16)(flags >> 16);
    if (flags & 0x10000u) {
        PL_AXIS_H = PLAYER_OBJ + 0x18;
        PL_AXIS_D = PLAYER_OBJ + 0x10;
    } else {
        PL_AXIS_H = PLAYER_OBJ + 0x10;
        PL_AXIS_D = PLAYER_OBJ + 0x18;
    }
    GAME[4] = (u8)(b[CK_SPAWN] >> 16);     /* selectedPlane */
    GAME[5] = (u8)(b[CK_SPAWN] >> 24);     /* AREA00 plane/fog (spawn row) */
    applyCheckpointPosition();

    /* whole camera as it was when saved */
    memcpy((void *)CAMERA_SCROLL, (const void *)META_CAMSCROLL, CAMSCROLL_SIZE);
    memcpy((void *)VIEW_CAMERA, (const void *)META_VIEWCAM, VIEWCAM_SIZE);
    memcpy((void *)CAM_COPY, (const void *)META_CAMCOPY, CAMCOPY_SIZE);

    restorePending = 2;
    settleFrames = 0;
}

/* Cancels the section entrance that playerInitMode just scheduled and leaves Tomba standing still,
   in normal mode, at the checkpoint position and facing, with the saved Rand seed. */
static void settlePlayer(void)
{
    volatile u32 *b = META;
    applyCheckpointPosition();
    PL_MODE = 1;
    PL_STEP = 0;
    PL_STATE = 0;
    PL_SUBSTEP = 0;
    PL_TIMER = 0;
    PL_W22 = 0;
    PL_VELH = 0;
    PL_VELV = 0;
    PL_ACTIVE = 1;
    PL_VISIBLE = 1;
    PL_ANIMFRAME = (u16)(b[CK_FLAGS] & 1u);
    GVARS_PLAYER_LANDED = (u8)(b[CK_FLAGS] >> 8);
    RAND_SEED = b[CK_SEED];
}

int practiceTryControls(void)
{
    u16 raw, held;
    u8 padType;
    int act = ACTION_NONE, area, safe, slot = 0, boss;
    u8 blocked;
    volatile Task *t;

    if (STATE_MAGIC != STATE_TAG) {
        chordArmed = 1;
        restorePending = 0;
        settleFrames = 0;
        practiceMsgId = MSG_NONE;
        practiceMsgTimer = 0;
        STATE_MAGIC = STATE_TAG;
    }

    QL_TOKEN = 0;     /* never survives the frame Quick Load was pressed in */
    RS_TOKEN = 0;

    raw = PAD_BUTTONS;
    padType = (u8)((PAD_TYPE >> 4) & 7);
    held = (PAD_STATUS == 0 && raw != 0 && (padType == 4 || padType == 7)) ? (u16)~raw : 0;

    if ((held & SAVE_CHORD) == SAVE_CHORD) act = ACTION_SAVE;
    else if ((held & LOAD_CHORD) == LOAD_CHORD) act = ACTION_LOAD;
    else if ((held & RESTART_CHORD) == RESTART_CHORD) act = ACTION_RESTART;

    /* edge: one action per chord press */
    if (act == ACTION_NONE) {
        chordArmed = 1;
    } else if (!chordArmed) {
        act = ACTION_NONE;
    } else {
        chordArmed = 0;
    }
    /* SAVE 1/2, LOAD 1/2 from the Practice menu (the menu closes when one is chosen) */
    if (MENU_ACTION) {
        slot = 2 - (MENU_ACTION & 1);
        act = MENU_ACTION > 2 ? ACTION_LOAD : ACTION_SAVE;
        MENU_ACTION = 0;
    }
    if (act == ACTION_NONE && !restorePending)
        return 0;

    t = (volatile Task *)CURRENT_TASK;
    area = t != 0 && t->state0 == 1 && isAreaMode((u16)t->state2);
    /* Safe moment. GAME_SECTION == LOADED_SECTION is not required: some contiguous sections share
       the loaded data and the game changes GAME.selectedSection when crossing them without loading
       anything (AREA00: updateA00ScrollController, sections 0-1-2 after the river). The first
       failing condition is kept as a letter for the NOT AVAILABLE HERE message. */
    blocked = 0;
    if (!area) blocked = 'T';
    else if (t->step.value != 1) blocked = 'S';
    else if (t->loadGameSelected != 0) blocked = 'G';
    else if (LOAD_COMPLETE == 0) blocked = 'L';
    else if (MOVIE_PLAY_STATE != 0) blocked = 'M';
    else if (GAME_AREA != (u16)LOADED_AREA) blocked = 'A';
    else if (PENDING_CD != -1) blocked = 'P';
    safe = blocked == 0;

    if (area && act != ACTION_NONE)
        JOYPAD_STATE = (u16)(JOYPAD_STATE & (u16)~CONSUMED_MASK);

    if (restorePending && safe) {
        if (restorePending == 1) {
            applyCheckpointPosition();
            restorePending = 2;
            settleFrames = 0;
        } else if (PL_MODE != 0) {
            settlePlayer();
            restorePending = 0;
        } else if (++settleFrames >= SETTLE_LIMIT) {
            restorePending = 0;     /* should not happen: do not lock the controls */
        }
        return 1;
    }
    if (act == ACTION_NONE)
        return 0;
    if (!safe) {
        if (area) {
            practiceMsgArg = blocked;
            showMsg(MSG_BLOCKED, MSG_FRAMES_SHORT);
        }
        return 0;
    }

    practiceMsgArg = (u8)('0' + slot);
    if (act == ACTION_SAVE) {
        saveCheckpoint(slot);
        showMsg(slot ? MSG_ST_SAVED : MSG_QS_DONE, MSG_FRAMES_SHORT);
        return 1;
    }
    if (act == ACTION_LOAD) {
        volatile u32 *b = META;
        u32 as;
        ckTransfer(slot, 0, 0);
        as = b[CK_AREASECT];
        if (b[CK_MAGIC] != CK_TAG || (!slot && as != loadedAreaSection())) {
            /* no checkpoint (or, for Quick Load, one from another section) */
            showMsg(slot ? MSG_ST_EMPTY : b[CK_MAGIC] != CK_TAG ? MSG_QL_NO_SAVE : MSG_QL_OTHER_SECTION, MSG_FRAMES);
            return 1;
        }
        restorePending = 1;
        boss = slot && (as >> 16) == BOSS_AREA && (u16)as < BOSS_SECTIONS;   /* Quick Load never restarts the boss */
        showMsg(slot ? MSG_ST_LOADED : MSG_QL_DONE, MSG_FRAMES_SHORT);
        if (!boss && as == loadedAreaSection()) {
            ckTransfer(slot, 1, 0);             /* same section: like Quick Load, no CD access */
            QL_TOKEN = QL_TOKEN_TAG;
            setAreaModeFromSection();
            return 1;
        }
        /* another section (or a boss room): normal area transition to the saved section; GAME and the
           position are restored when it finishes loading (practiceAfterSectionCamera) */
        GAME_PENDING = (u8)(slot + 1);
        SL_TOKEN = SL_TOKEN_TAG;
        GAME_NEXT_AREA = (u16)(as >> 16);
        GAME_NEXT_SECT = (u16)as;
        GAME_NEXT_SPAWN = (u16)b[CK_SPAWN];
        t->state2 = 7;
        t->step.value = 0;
        return 1;
    }
    if (act == ACTION_RESTART) {
        /* to the loaded section and its entry point (even if the game advanced
           GAME.selectedSection through contiguous sections) */
        GAME_SECTION = (u16)LOADED_SECTION;
        GAME[0x22] = (u8)LOADED_SPAWN_POINT;
        GAME[0x23] = (u8)((u16)LOADED_SPAWN_POINT >> 8);
        restorePending = 0;     /* a restart never uses the checkpoint */
        QL_TOKEN = 0;
        RS_TOKEN = RS_TOKEN_TAG;
        if (UI_BOSS_ON && LOADED_AREA == BOSS_AREA && (u16)LOADED_SECTION < BOSS_SECTIONS) {
            /* as the first time: the boss introduces itself again and Tomba gets the entrance health */
            BOSS_INTRO_SEEN[(u16)LOADED_SECTION] = 0;
            if (ENTRY_KEY == loadedAreaSection()) {
                GAME[0x10] = ENTRY_HEALTH;
                GAME[0x11] = ENTRY_MAXHEALTH;
            }
            showMsg(MSG_BOSS_RESTART, MSG_FRAMES_SHORT);
        } else {
            showMsg(MSG_RESTART_DONE, MSG_FRAMES_SHORT);
        }
        setAreaModeFromSection();
        return 1;
    }
    return 0;
}
