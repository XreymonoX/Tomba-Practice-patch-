#ifndef PRACTICE_MIN_H
#define PRACTICE_MIN_H

typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
typedef signed char s8;
typedef signed short s16;
typedef signed int s32;
typedef unsigned char byte;

typedef struct Task {
    u8 _pad0000[0x48];
    s16 state0;                 /* 0x48 */
    u16 state1;                 /* 0x4A */
    s16 state2;                 /* 0x4C */
    union { volatile u16 volatile_value; u16 value; } step; /* 0x4E */
    u8 _pad0050[0x18];
    u8 loadGameSelected;        /* 0x68 */
} Task;

typedef struct gameConfig {
    u16 selectedArea;           /* 0x00 */
    u16 selectedSection;        /* 0x02 */
    u8 selectedPlane;           /* 0x04 */
    u8 area00_fogControl;
    u8 area00_introPhase;
    u8 keepBgm;
    s32 totalTimePlayed;        /* 0x08 */
    u32 playerAP;               /* 0x0C */
    u8 playerHealth;            /* 0x10 */
    u8 playerMaxHealth;
    s8 unk12;
    s8 unk13;
    u8 areaTransition;          /* 0x14 */
    u8 fadeScreenControl;
    u8 fadeScreenAmount;
    u8 saveSlot;
    u8 unk18[8];
    u8 playerLives;             /* 0x20 */
    u8 unk21;
    u16 selectedSpawnPoint;     /* 0x22 */
} gameConfig;

#define CURRENT_TASK (*(Task * volatile *)0x1F8001D4)
#define JOYPAD_STATE (*(u16 *)0x1F8001FC)
#define LOAD_COMPLETE (*(u8 *)0x1F8001CE)
#define MOVIE_PLAY_STATE (*(u8 *)0x1F8001CC)

enum { JOY_SELECT=0x0001, JOY_L1=0x0400, JOY_R1=0x0800 };

#endif

/* Guard the retail data-structure offsets used by the injected MIPS code. */
typedef char assert_task_state1_offset[( __builtin_offsetof(Task, state1) == 0x4A) ? 1 : -1];
typedef char assert_task_state2_offset[( __builtin_offsetof(Task, state2) == 0x4C) ? 1 : -1];
typedef char assert_task_step_offset[( __builtin_offsetof(Task, step) == 0x4E) ? 1 : -1];
typedef char assert_task_loadflag_offset[( __builtin_offsetof(Task, loadGameSelected) == 0x68) ? 1 : -1];
typedef char assert_game_transition_offset[( __builtin_offsetof(gameConfig, areaTransition) == 0x14) ? 1 : -1];
typedef char assert_game_spawn_offset[( __builtin_offsetof(gameConfig, selectedSpawnPoint) == 0x22) ? 1 : -1];
