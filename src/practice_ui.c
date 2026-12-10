typedef unsigned char u8;
typedef unsigned short u16;
typedef signed short s16;
typedef unsigned int u32;
typedef signed int s32;
typedef struct { volatile u16 value; } PracticeStep;
typedef struct Task {
    u8 pad00[0x48]; volatile s16 state0; volatile u16 state1; volatile s16 state2;
    PracticeStep step; u8 pad50[0x18]; volatile u8 loadGameSelected;
} Task;
extern int practiceTryControls(void);
extern void drawDebugText(short,short,int,unsigned char*);
extern void drawHudIfShown(void);
#define PAD_HELD_US (*(volatile u16 *)0x8009C9D8u)
#define JOYPAD_STATE (*(volatile u16 *)0x1F8001FCu)
#define CURRENT_TASK (*(Task **)0x1F8001D4u)
#define LOAD_COMPLETE (*(volatile u8 *)0x1F8001CEu)
#define MOVIE_PLAY_STATE (*(volatile u8 *)0x1F8001CCu)
#define PENDING_CD (*(volatile s16 *)0x1F8001DCu)
#define LOADED_AREA (*(volatile s16 *)0x8009C610u)
#define LOADED_SECTION (*(volatile s16 *)0x8009C612u)
#define GAME_AREA (*(volatile s16 *)0x8009BCC8u)
#define GAME_SECTION (*(volatile s16 *)0x8009BCCAu)
#define PLAYER_VEL_H (*(volatile s16 *)0x800A5418u)
#define UI_MAGIC PB32(0xB00)
#define UI_OPEN PB8(0xB04)
#define UI_SPEED_ON PB8(0xB05)
#define UI_LATCH PB8(0xB06)
#define UI_TAG 0x53504431u
/* Practice state around 0x801FF000. The base goes through an empty asm so that clang does not treat it
   as a constant: every access is then  lbu offset(base)  instead of  ori + lbu  (saves space). */
#define PRACTICE_BASE 0x801FF000u
static __inline__ volatile unsigned char *practiceBase(void)
{
    volatile unsigned char *p;
    __asm__("" : "=r"(p) : "0"(PRACTICE_BASE));
    return p;
}
#define PB8(o) (*(volatile u8 *)(pb + (o)))
#define PB32(o) (*(volatile u32 *)(pb + (o)))
#define MSG_ID PB8(0xAFF)
#define MSG_TIMER PB8(0xB07)
#define MENU_CHORD 0x0D00u /* L1 + L2 + R1 */
/* menu options in the reserve (0x801FECE5..) */
#define UI_BOSS_ON PB8(-0x31B)
#define UI_CURSOR PB8(-0x31A)
#define UI_INPUT_ON PB8(-0x319)
#define UI_R2_ON PB8(-0x312)       /* 0x801FECEE: read by the R2 hook in the EXE (hooks.S) */
#define UI_PIG_ON PB8(-0x311)      /* 0x801FECEF */
#define MENU_ACTION PB8(-0x324)    /* 0x801FECDC: 1 SAVE 1, 2 SAVE 2, 3 LOAD 1, 4 LOAD 2 (run by practiceTryControls) */
/* byte of each ON/OFF option, relative to the base */
static const short optOff[5]={0xB05,-0x31B,-0x319,-0x312,-0x311};
/* raw pad (libpad buffer, active low): also shows the buttons Practice consumes */
#define PAD_STATUS (*(volatile u8 *)0x8009EB58u)
#define PAD_TYPE (*(volatile u8 *)0x8009EB59u)
#define PAD_BUTTONS (*(volatile u16 *)0x8009EB5Au)
#if PRACTICE_NO_SLOTS
#define MENU_ITEMS 5
#else
#define MENU_ITEMS 9
#endif
#define PAD_UP 0x0010u
#define PAD_DOWN 0x0040u
#define PAD_CIRCLE 0x2000u
#define PAD_CROSS 0x4000u

/* Practice menu (L1+L2+R1): up/down selects an option, X toggles it, Circle closes.
     SPEED  horizontal speedometer
     BOSS   L1+SELECT in an AREA14 fight restarts it as the first time (intro and entrance health)
     INPUT  input viewer: bottom left, only the pressed buttons
     R2 SAVE  R2 opens the native save menu (off by default)
     PIG    AREA14 fights: marks where the Evil Pig will reappear when it teleports
     SAVE 1/2, LOAD 1/2  save states (practice_controls.c, variant "full" only); X closes the menu and the
            action runs on the next safe frame, with the same messages as Quick Save
   Runs once per frame from the dispatcher bridge; it only reads buttons and changes state. Nothing is
   drawn here (see drawMenu). */
int practiceExtensionEntry(void)
{
    volatile u8 *pb=practiceBase();
    Task *t=CURRENT_TASK;
    u16 held=PAD_HELD_US, keys;
    if(UI_MAGIC!=UI_TAG){UI_OPEN=0;UI_SPEED_ON=0;UI_LATCH=0;UI_BOSS_ON=0;UI_CURSOR=0;UI_INPUT_ON=0;UI_R2_ON=0;UI_PIG_ON=0;UI_MAGIC=UI_TAG;}
    if((held&MENU_CHORD)!=MENU_CHORD) UI_LATCH&=(u8)~1u;
    /* only in normal gameplay (state0 1, state2 1): not during area transitions (state2 7), which
       keep coming through here while the loading screen is shown */
    else if(!(UI_LATCH&1u)&&t&&t->state0==1&&t->state2==1){UI_LATCH|=1u;UI_OPEN^=1;JOYPAD_STATE=0;return 1;}
    if(!UI_OPEN) return practiceTryControls();
    keys=held&(PAD_CROSS|PAD_CIRCLE|PAD_UP|PAD_DOWN);
    if(!keys) UI_LATCH&=(u8)~2u;
    else if(!(UI_LATCH&2u)){
        UI_LATCH|=2u;
        if(keys&PAD_CIRCLE) UI_OPEN=0;
        else if(keys&PAD_UP){ if(UI_CURSOR) UI_CURSOR--; }
        else if(keys&PAD_DOWN){ if(UI_CURSOR<MENU_ITEMS-1) UI_CURSOR++; }
        else if(UI_CURSOR<5) pb[optOff[UI_CURSOR]]^=1;
        else { MENU_ACTION=UI_CURSOR-4; UI_OPEN=0; }
    }
    JOYPAD_STATE=0;
    return 1;
}

/* The menu is drawn from here (inside drawGameplayScene, with the ordering table of the frame being
   built), never from the dispatcher: during transition frames the dispatcher keeps running while the
   loading screen draws on its own, and drawDebugText would link primitives into a list the GPU may be
   reading (hang on real hardware). */
static void drawMenu(volatile u8 *pb)
{
    static unsigned char title[]="PRACTICE";
    static unsigned char lineSpeed[]=" SPEED: OFF";
    static unsigned char lineBoss[]=" BOSS:  OFF";
    static unsigned char lineInput[]=" INPUT: OFF";
    static unsigned char lineR2[]=" R2 SAVE: OFF";
    static unsigned char linePig[]=" PIG:   OFF";
#if PRACTICE_NO_SLOTS
    static unsigned char *const lines[MENU_ITEMS]={lineSpeed,lineBoss,lineInput,lineR2,linePig};
#else
    static unsigned char lineS1[]=" SAVE 1";
    static unsigned char lineS2[]=" SAVE 2";
    static unsigned char lineL1[]=" LOAD 1";
    static unsigned char lineL2[]=" LOAD 2";
    static unsigned char *const lines[MENU_ITEMS]={lineSpeed,lineBoss,lineInput,lineR2,linePig,lineS1,lineS2,lineL1,lineL2};
#endif
    unsigned char *l;
    int i, v, on;
    drawDebugText(8,40,0,title);
    for(i=0;i<MENU_ITEMS;i++){
        l=lines[i];
        l[0]= i==UI_CURSOR ? '>' : ' ';
        if(i<5){                         /* "ON"/"OFF" at the end of the line */
            v= i==3 ? 10 : 8;
            on=pb[optOff[i]];
            l[v]='O';
            l[v+1]= on ? 'N' : 'F';
            l[v+2]= on ? 0 : 'F';
        }
        drawDebugText(8,50+10*i,0,l);
    }
}

/* Input viewer: the pressed buttons in a row, right of the lives icon.
   D-pad and triangle/circle/cross/square use the icons of the game's dialogue font (the ones from the
   AREA00 tutorial, 12x16, 4 bpp). build.py extracts them from the disc and stores them inside library
   functions the game never uses (ICON_DATA_A/B); here they are composed into a buffer and uploaded every
   frame to the lowercase rows of the debug font (VRAM 320,304: 8 cells of 16x16 = 2x2 characters), with
   their palettes in CLUT rows 505 (buttons, drawDebugText colour 9) and 506 (arrows, colour 10). That way
   they are drawn with drawDebugText like the rest of the text.
   L1 L2 R1 R2 SE ST stay as text: the game has no icons for them. */
typedef struct { short x, y, w, h; } RECT;
extern void LoadImage(RECT *r, void *p);
extern unsigned char ICON_DATA_A[], ICON_DATA_B[], ICON_CLUT[];
#define ICON_BUF ((unsigned char *)0x801FED00u)   /* 32 words x 16 rows = 1024 bytes (reserve, used within one frame only) */
#define ICON_CLUT_ROW 9

typedef struct { u16 mask; u8 icon; unsigned char txt[3]; } InputGlyph;   /* icon 0-7, or 0xFF = text */
static InputGlyph inputGlyphs[] = {
    {0x0080,2,""}, {0x0010,0,""}, {0x0040,1,""}, {0x0020,3,""},
    {0x1000,4,""}, {0x2000,5,""}, {0x4000,6,""}, {0x8000,7,""},
    {0x0400,0xFF,"L1"}, {0x0100,0xFF,"L2"}, {0x0800,0xFF,"R1"}, {0x0200,0xFF,"R2"},
    {0x0001,0xFF,"SE"}, {0x0008,0xFF,"ST"},
};
#define INPUT_X 40
#define INPUT_Y 196          /* icons are 16 px tall; text goes 4 px lower */

__attribute__((noinline, section(".exe2"))) static void uploadIcons(void)
{
    RECT r;
    int k, i;
    unsigned char *src, *dst = ICON_BUF;
    /* buffer row by row: 16 rows x 8 cells x 8 bytes (6 of icon + 2 zero) */
    for (k = 0; k < 16 * 8; k++) {
        src = ((k & 7) < 7 ? ICON_DATA_A + (k & 7) * 96 : ICON_DATA_B) + (k >> 3) * 6;
        for (i = 0; i < 8; i++)
            *dst++ = i < 6 ? src[i] : 0;
    }
    r.x = 320; r.y = 304; r.w = 32; r.h = 16;
    LoadImage(&r, ICON_BUF);
    r.x = 368; r.y = 496 + ICON_CLUT_ROW; r.w = 16; r.h = 2;     /* rows 505 (buttons) and 506 (arrows) */
    LoadImage(&r, ICON_CLUT);
}

static void drawInputViewer(void)
{
    static unsigned char cell[3];
    u16 raw=PAD_BUTTONS, held;
    u8 pt=(u8)((PAD_TYPE>>4)&7);
    short x=INPUT_X;
    InputGlyph *g;
    int k;
    if(PAD_STATUS!=0 || (pt!=4 && pt!=7)) return;
    held=(u16)~raw;
    if(!(held&0xF0F0)) goto text;           /* no d-pad nor face buttons: no icon upload needed */
    uploadIcons();
text:
    for(g=inputGlyphs; g<inputGlyphs+sizeof(inputGlyphs)/sizeof(inputGlyphs[0]); g++){
        if(!(held&g->mask)) continue;
        if(g->icon!=0xFF){
            k=g->icon*2;
            cell[0]=0x60+k; cell[1]=0x61+k;
            drawDebugText(x,INPUT_Y,ICON_CLUT_ROW+(k<8),cell);
            cell[0]=0x70+k; cell[1]=0x71+k;
            drawDebugText(x,INPUT_Y+8,ICON_CLUT_ROW+(k<8),cell);
            x+=14;
        } else {
            drawDebugText(x,INPUT_Y+4,0,g->txt);
            x+=20;
        }
    }
}

/* Evil Pig marker (AREA14, rooms 0-7; the pig of room N is the object of type 59+N that has a
   destination table).
   The pig loops teleport (step +5 == 0) -> attack (1) -> wait (2). In teleport state 0 it checks which
   entries of its table (+0x94, 16 entries of 8 bytes {x, y, wait, subtype}) are inside the camera, calls
   Rand()&15 up to 16 times until it hits a visible one (otherwise the first visible one) and stores the
   index at +0xAE; at the end of state 4 (~80 frames later) it appears there.
   Rand is the library LCG with its seed at 0x1F800200, so on any frame we can compute where the pig
   would go if the teleport started now. Drawn:
     +    every possible destination with the current camera (white)
     [ ]  blue, around the + of the predicted destination, with the wait countdown next to it
     [+]  red: destination already decided (teleport in progress)
   The prediction changes if the camera moves (the visible set changes) or if something calls Rand
   (teleport rings, the attack decision, projectiles); during the wait nothing does, except in room 7
   the attack decision when Tomba gets close.
   Screen position: world - view camera + (160,110); off screen it sticks to the nearest edge.
   The functions are spread over dead EXE code (sections .exe1/.exe3/.exe5). */
#define OBJECT_POOL ((u8 *)0x800A5970u)
#define OBJ_SIZE 0xD4
#define OBJ_COUNT 200
#define VIEW_CAM_X (*(volatile s16 *)0x1F8000EEu)
#define VIEW_CAM_Y (*(volatile s16 *)0x1F8000F2u)
#define RAND_SEED (*(volatile u32 *)0x1F800200u)
__attribute__((section(".exe3.data"))) static unsigned char pigBox[]="[+]";
__attribute__((section(".exe3.data"))) static unsigned char pigFrame[]="[ ]";
__attribute__((section(".exe3.data"))) static unsigned char pigDot[]="+";
__attribute__((section(".exe3.data"))) static unsigned char pigCount[]="000";

/* draws s centred (w = half width) on world point e, clamped to the screen edge */
__attribute__((noinline, section(".exe1"))) static void pigMark(s16 *e, int c, unsigned char *s, int w)
{
    int x=e[0]-VIEW_CAM_X+160-w;
    int y=e[1]-VIEW_CAM_Y+110-4;
    if(x<0) x=0;
    if(x>296) x=296;
    if(y<8) y=8;
    if(y>208) y=208;
    drawDebugText(x,y,c,s);
}

/* same computation as evilPigBossTeleport state 0: mask of visible destinations (drawing a + on each)
   and simulated Rand */
__attribute__((noinline, section(".exe1"))) static u32 pigVisible(s16 *t)
{
    u32 m=0, b;
    int cx=VIEW_CAM_X-0xA0, cy=VIEW_CAM_Y-0x6E;
    for(b=1;b!=0x10000u;b<<=1,t+=4)
        if((u16)(t[0]-cx)<0x141u && (u16)(t[1]-cy)<0xDDu){
            m|=b;
            pigMark(t,0,pigDot,4);
        }
    return m;
}
__attribute__((noinline, section(".exe3"))) static int pigPredict(u32 m)
{
    u32 s=RAND_SEED, u;
    int i;
    if(!m) return 0;
    for(i=0;i<16;i++){
        s=s*0x41C64E6Du+0x3039u;
        u=s;
        if((s32)u<0) u+=0xFFFFu;
        u=(u>>16)&15u;
        if((m>>u)&1u) return u;
    }
    for(i=0;!((m>>i)&1u);i++);
    return i;
}

/* wait countdown to the right of the predicted mark */
__attribute__((noinline, section(".exe5"))) static void pigCountdown(s16 *e, int n)
{
    unsigned char *d=pigCount+3;
    if(n<=0) return;                         /* first frame of the wait: timer not loaded yet */
    do{ *--d='0'+(u32)n%10u; n=(u32)n/10u; }while(d!=pigCount);
    pigMark(e,1,pigCount,-14);
}

__attribute__((noinline, section(".exe5"))) static void pigMarker(void)
{
    u8 *o;
    s16 *t;
    u32 m;
    int k;
    int type=LOADED_SECTION+59;              /* each room has its own variant: types 59..66 */
    if(LOADED_AREA!=14 || (u32)(type-59)>=8u) return;
    /* the pig is the object of the room's type that has a destination table: room 3 (Fire Pig)
       has two other type-62 objects without one */
    for(o=OBJECT_POOL; ; o+=OBJ_SIZE){
        if(o>=OBJECT_POOL+OBJ_COUNT*OBJ_SIZE) return;
        t=*(s16 **)(o+0x94);
        if(o[0] && o[2]==type && t) break;
    }
    /* b04: 0 introduction, 1 fight, 2 hit (steps 3-4 = defeated) */
    if(o[4]==1 && o[5]==0 && (u8)(o[6]-1)<4u){
        pigMark(t+4*(*(u16 *)(o+0xAE)),2,pigBox,12);
        return;
    }
    if(o[4]!=1 && !(o[4]==2 && o[5]<3)) return;
    m=pigVisible(t);
    k=pigPredict(m);
    t+=4*k;
    pigMark(t,1,pigFrame,12);                /* [ ] around the predicted + */
    if(o[4]==1 && o[5]==2)                   /* wait: frames until the teleport */
        pigCountdown(t,*(s16 *)(o+0x20)+1);
}

/* Called from drawGameplayScene after all world and HUD primitives have been
   added to the current ordering table. This is deliberately not called from
   gameplayStateDispatcher (the previous pre-render hook). */
void practiceHudDrawWrapper(void)
{
    static unsigned char speed[]="SPD 000";
    volatile u8 *pb=practiceBase();
    s32 v;
    u32 n;
    drawHudIfShown();
    if(MSG_TIMER && !UI_OPEN){
        static unsigned char noSave[]="QL: NO SAVE";
        static unsigned char otherSect[]="QL: SAVE IS FROM ANOTHER SECTION";
        static unsigned char qsDone[]="QS: SAVED";
        static unsigned char qlDone[]="QL: LOADED";
        static unsigned char rsDone[]="SECTION RESTART";
        static unsigned char blocked[]="NOT AVAILABLE HERE: ?";
        static unsigned char bossRs[]="BOSS RESTART";
        static unsigned char stSaved[]="STATE ?: SAVED";
        static unsigned char stLoaded[]="STATE ?: LOADED";
        static unsigned char stEmpty[]="STATE ?: EMPTY";
        unsigned char *msg;
        switch(MSG_ID){
        case 1: msg=noSave; break;
        case 2: msg=otherSect; break;
        case 3: msg=qsDone; break;
        case 4: msg=qlDone; break;
        case 6: blocked[20]=PB8(-0x31C); msg=blocked; break;
        case 7: msg=bossRs; break;
        case 8: msg=stSaved; goto slot;
        case 9: msg=stLoaded; goto slot;
        case 10: msg=stEmpty;
        slot: msg[6]=PB8(-0x31C); break;
        default: msg=rsDone; break;
        }
        MSG_TIMER--;
        drawDebugText(8,28,0,msg);
    }
    if(UI_OPEN){ drawMenu(pb); return; }
    if(UI_INPUT_ON) drawInputViewer();
    if(UI_PIG_ON) pigMarker();
    if(!UI_SPEED_ON) return;
    v=PLAYER_VEL_H;
    if(v<0) v=-v;
    n=((u32)v*15u)>>6;
    if(n>999u) n=999u;
    speed[4]='0'+((n/100u)%10u);
    speed[5]='0'+((n/10u)%10u);
    speed[6]='0'+(n%10u);
    drawDebugText(8,16,0,speed);
}
