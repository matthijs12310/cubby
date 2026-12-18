#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <pthread.h>
#include <sched.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

#define SHM_MAGIC 0x44504758u /* "XGPD" */
#define SHM_VERSION 1u
#define SHM_MAX_SLOTS 4
#define SHM_SIZE 4096u
#define DEFAULT_SHM_PATH "/dev/shm/gamepad_state.bin"

#define SDL_JOYSTICK_TYPE_GAMEPAD 1

#define SDL_HAT_CENTERED 0x00
#define SDL_HAT_UP 0x01
#define SDL_HAT_RIGHT 0x02
#define SDL_HAT_DOWN 0x04
#define SDL_HAT_LEFT 0x08

typedef uint32_t SDL_JoystickID;
typedef struct SDL_Joystick SDL_Joystick;

typedef struct SDL_VirtualJoystickDesc {
    uint32_t version;
    uint16_t type;
    uint16_t padding;
    uint16_t vendor_id;
    uint16_t product_id;
    uint16_t naxes;
    uint16_t nbuttons;
    uint16_t nballs;
    uint16_t nhats;
    uint16_t ntouchpads;
    uint16_t nsensors;
    uint16_t padding2[2];
    uint32_t button_mask;
    uint32_t axis_mask;
    const char *name;
    const void *touchpads;
    const void *sensors;
    void *userdata;
    void (*Update)(void *userdata);
    void (*SetPlayerIndex)(void *userdata, int player_index);
    bool (*Rumble)(void *userdata, uint16_t low_frequency_rumble, uint16_t high_frequency_rumble);
    bool (*RumbleTriggers)(void *userdata, uint16_t left_rumble, uint16_t right_rumble);
    bool (*SetLED)(void *userdata, uint8_t red, uint8_t green, uint8_t blue);
    bool (*SendEffect)(void *userdata, const void *data, int size);
    void (*Cleanup)(void *userdata);
    void *reserved_sdl34;
} SDL_VirtualJoystickDesc;

_Static_assert(sizeof(SDL_VirtualJoystickDesc) == 0x88, "SDL 3.4.0 desc size must be 136");

#pragma pack(push, 1)
typedef struct {
    uint32_t magic;
    uint32_t version;
    uint32_t max_slots;
    uint32_t reserved;
    uint8_t pad[48];
} ShmHeader;

typedef struct {
    uint32_t connected;
    uint32_t packet_num;
    uint16_t buttons;
    uint8_t lt;
    uint8_t rt;
    int16_t lx;
    int16_t ly;
    int16_t rx;
    int16_t ry;
    uint32_t rumble_seq;
    uint16_t rumble_left;
    uint16_t rumble_right;
    uint32_t seq;
    uint64_t updated_ms;
    uint8_t pad[24];
} ShmSlot;

typedef struct {
    ShmHeader hdr;
    ShmSlot slots[SHM_MAX_SLOTS];
} ShmLayout;
#pragma pack(pop)

typedef struct {
    SDL_JoystickID id;
    SDL_Joystick *joy;
    uint32_t last_pkt;
    uint64_t last_ok_ms;
    int neutralized;
} VirtPad;

/* Steam's built-in Xbox 360 SDL mapping has no D-pad entries; register one
   that maps D-pad buttons 11-14 (set below) to dpup/dpdown/dpleft/dpright. */
static const char kSdlMapping[] =
    "ff0003f05e0400008e02000000007601,Xbox 360 Controller,"
    "a:b0,b:b1,x:b2,y:b3,back:b4,guide:b5,start:b6,leftstick:b7,rightstick:b8,"
    "leftshoulder:b9,rightshoulder:b10,dpup:b11,dpdown:b12,dpleft:b13,dpright:b14,"
    "leftx:a0,lefty:a1,rightx:a2,righty:a3,lefttrigger:a4,righttrigger:a5,platform:Linux,";

static pthread_mutex_t g_mu = PTHREAD_MUTEX_INITIALIZER;
static __thread int g_in_hook = 0;

static volatile ShmLayout *g_shm = NULL;
static int g_shm_writable = 0;
static uint64_t g_last_shm_probe_ms = 0;
static uint64_t g_last_sync_ms = 0;
static VirtPad g_pads[SHM_MAX_SLOTS];
static ShmSlot g_last_good[SHM_MAX_SLOTS];
static int g_has_last_good[SHM_MAX_SLOTS];

static int g_sdl_resolved = 0;
static SDL_JoystickID (*pSDL_AttachVirtualJoystick)(const SDL_VirtualJoystickDesc *desc) = NULL;
static bool (*pSDL_DetachVirtualJoystick)(SDL_JoystickID instance_id) = NULL;
static SDL_Joystick *(*pSDL_OpenJoystick)(SDL_JoystickID instance_id) = NULL;
static void (*pSDL_CloseJoystick)(SDL_Joystick *joystick) = NULL;
static bool (*pSDL_SetJoystickVirtualAxis)(SDL_Joystick *joystick, int axis, int16_t value) = NULL;
static bool (*pSDL_SetJoystickVirtualButton)(SDL_Joystick *joystick, int button, bool down) = NULL;
static bool (*pSDL_SetJoystickVirtualHat)(SDL_Joystick *joystick, int hat, uint8_t value) = NULL;
static const char *(*pSDL_GetError)(void) = NULL;
static int (*pSDL_AddGamepadMapping)(const char *mapping) = NULL;
static int g_mapping_added = 0;

static void (*real_UpdateJoysticks)(void) = NULL;
static void (*real_PumpEvents)(void) = NULL;
static bool (*real_PollEvent)(void *event) = NULL;
static SDL_JoystickID *(*real_GetJoysticks)(int *count) = NULL;
static void *(*real_dlsym)(void *handle, const char *name) = NULL;

static void *get_real_dlsym(void) {
    if (!real_dlsym) {
        real_dlsym = dlvsym(RTLD_NEXT, "dlsym", "GLIBC_2.34");
        if (!real_dlsym) real_dlsym = dlvsym(RTLD_NEXT, "dlsym", "GLIBC_2.2.5");
    }
    return (void *)real_dlsym;
}

static uint64_t mono_ms(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (uint64_t)ts.tv_sec * 1000u + (uint64_t)(ts.tv_nsec / 1000000u);
}

static void log_msg(const char *msg) {
    FILE *f = fopen("/tmp/steam_sdl3_gp.log", "a");
    if (f) {
        fprintf(f, "[pid=%d] %s\n", (int)getpid(), msg);
        fclose(f);
    }
}

static void *lookup_sdl_sym(const char *name) {
    get_real_dlsym();
    if (!real_dlsym) return NULL;
    void *sym = real_dlsym(RTLD_NEXT, name);
    if (!sym) {
        void *h = dlopen("libSDL3.so.0", RTLD_NOLOAD | RTLD_LAZY);
        if (h) sym = real_dlsym(h, name);
    }
    if (!sym) {
        sym = real_dlsym(RTLD_DEFAULT, name);
    }
    return sym;
}

static int resolve_sdl_locked(void) {
    if (g_sdl_resolved) return pSDL_AttachVirtualJoystick != NULL;
    g_sdl_resolved = 1;
    get_real_dlsym();
    pSDL_AttachVirtualJoystick = lookup_sdl_sym("SDL_AttachVirtualJoystick");
    pSDL_DetachVirtualJoystick = lookup_sdl_sym("SDL_DetachVirtualJoystick");
    pSDL_OpenJoystick = lookup_sdl_sym("SDL_OpenJoystick");
    pSDL_CloseJoystick = lookup_sdl_sym("SDL_CloseJoystick");
    pSDL_SetJoystickVirtualAxis = lookup_sdl_sym("SDL_SetJoystickVirtualAxis");
    pSDL_SetJoystickVirtualButton = lookup_sdl_sym("SDL_SetJoystickVirtualButton");
    pSDL_SetJoystickVirtualHat = lookup_sdl_sym("SDL_SetJoystickVirtualHat");
    pSDL_GetError = lookup_sdl_sym("SDL_GetError");
    pSDL_AddGamepadMapping = (int (*)(const char *))lookup_sdl_sym("SDL_AddGamepadMapping");
    if (!pSDL_AddGamepadMapping) {
        pSDL_AddGamepadMapping = (int (*)(const char *))lookup_sdl_sym("SDL_GameControllerAddMapping");
    }
    real_UpdateJoysticks = lookup_sdl_sym("SDL_UpdateJoysticks");
    real_PumpEvents = lookup_sdl_sym("SDL_PumpEvents");
    real_PollEvent = lookup_sdl_sym("SDL_PollEvent");
    real_GetJoysticks = lookup_sdl_sym("SDL_GetJoysticks");

    if (!pSDL_AttachVirtualJoystick || !pSDL_DetachVirtualJoystick ||
        !pSDL_OpenJoystick || !pSDL_CloseJoystick ||
        !pSDL_SetJoystickVirtualAxis || !pSDL_SetJoystickVirtualButton ||
        !pSDL_SetJoystickVirtualHat) {
        log_msg("resolve_sdl failed: missing SDL3 virtual joystick symbols");
        pSDL_AttachVirtualJoystick = NULL;
        return 0;
    }
    log_msg("SDL3 virtual joystick symbols resolved");
    return 1;
}

static volatile ShmLayout *ensure_shm_locked(void) {
    if (g_shm && g_shm->hdr.magic == SHM_MAGIC && g_shm->hdr.version == SHM_VERSION) {
        return g_shm;
    }
    uint64_t now = mono_ms();
    if (now - g_last_shm_probe_ms < 500) return NULL;
    g_last_shm_probe_ms = now;

    if (g_shm) {
        munmap((void *)g_shm, SHM_SIZE);
        g_shm = NULL;
        g_shm_writable = 0;
    }

    const char *path = getenv("GAMEPAD_FILE");
    if (!path || !*path) path = DEFAULT_SHM_PATH;

    int wr = 1;
    int fd = open(path, O_RDWR);
    if (fd < 0) {
        wr = 0;
        fd = open(path, O_RDONLY);
    }
    if (fd < 0) return NULL;

    struct stat st;
    if (fstat(fd, &st) != 0 || st.st_size < (off_t)SHM_SIZE) {
        close(fd);
        return NULL;
    }
    void *p = mmap(NULL, SHM_SIZE, wr ? (PROT_READ | PROT_WRITE) : PROT_READ, MAP_SHARED, fd, 0);
    close(fd);
    if (p == MAP_FAILED) return NULL;

    g_shm = (volatile ShmLayout *)p;
    g_shm_writable = wr;
    if (g_shm->hdr.magic != SHM_MAGIC || g_shm->hdr.version != SHM_VERSION) {
        munmap((void *)g_shm, SHM_SIZE);
        g_shm = NULL;
        g_shm_writable = 0;
        return NULL;
    }
    return g_shm;
}

static int read_slot(volatile ShmLayout *shm, int idx, ShmSlot *out) {
    if (idx < 0 || idx >= SHM_MAX_SLOTS) return 0;
    volatile const ShmSlot *slot = &shm->slots[idx];
    for (int attempt = 0; attempt < 64; attempt++) {
        uint32_t s1 = __atomic_load_n(&slot->seq, __ATOMIC_ACQUIRE);
        if (s1 & 1u) {
            if (attempt < 16) __asm__ __volatile__("pause" ::: "memory");
            else sched_yield();
            continue;
        }
        *out = *(const ShmSlot *)slot;
        __atomic_thread_fence(__ATOMIC_ACQUIRE);
        uint32_t s2 = __atomic_load_n(&slot->seq, __ATOMIC_ACQUIRE);
        if (s1 == s2) {
            g_last_good[idx] = *out;
            g_has_last_good[idx] = 1;
            return 1;
        }
        if (attempt < 16) __asm__ __volatile__("pause" ::: "memory");
        else sched_yield();
    }
    if (g_has_last_good[idx]) {
        *out = g_last_good[idx];
        return 1;
    }
    return 0;
}

static bool cb_rumble(void *userdata, uint16_t low_freq, uint16_t high_freq) {
    int slot_idx = (int)(intptr_t)userdata;
    if (slot_idx < 0 || slot_idx >= SHM_MAX_SLOTS) return false;
    volatile ShmLayout *shm = g_shm;
    if (!shm || !g_shm_writable) return false;
    volatile ShmSlot *slot = &shm->slots[slot_idx];
    __atomic_store_n(&slot->rumble_left, low_freq, __ATOMIC_RELAXED);
    __atomic_store_n(&slot->rumble_right, high_freq, __ATOMIC_RELAXED);
    __atomic_add_fetch(&slot->rumble_seq, 1u, __ATOMIC_RELEASE);
    return true;
}

static int16_t negate_i16(int16_t v) {
    if (v == -32768) return 32767;
    return (int16_t)(-v);
}

/* Only Steam processes may use the hooks. The shim is preloaded into
   Proton/Wine children too (inherited LD_PRELOAD); hooking dlsym there
   deadlocks Wine startup next to gameoverlayrenderer.so. */
static int is_steam_process(void) {
    static int cached = -1;
    if (cached >= 0) return cached;
    cached = 0;
    /* Use /proc/self/exe, not comm: pv-adverb presents as "steam" via comm
       while processing preloads, and must not scrub its own environment. */
    char path[512];
    ssize_t n = readlink("/proc/self/exe", path, sizeof(path) - 1);
    if (n > 0) {
        path[n] = '\0';
        const char *base = strrchr(path, '/');
        base = base ? base + 1 : path;
        if (strcmp(base, "steam") == 0 || strcmp(base, "steamwebhelper") == 0) cached = 1;
    }
    return cached;
}

/* Remove ourselves from LD_PRELOAD in this process's environment. We are
   already loaded (that's fine for Steam), but Steam must not forward the
   shim to Proton/Wine children: shim+gameoverlayrenderer loaded in Wine
   processes hangs Wine startup under pressure-vessel/gVisor. */
static int has_lifetime_fd_arg(void) {
    FILE *f = fopen("/proc/self/cmdline", "rb");
    if (!f) return 0;
    char buf[4096];
    size_t n = fread(buf, 1, sizeof(buf) - 1, f);
    fclose(f);
    if (n == 0) return 0;
    /* cmdline is NUL-separated; strstr would stop at argv[0]. */
    return memmem(buf, n, "-steam-lifetime-fd", 18) != NULL;
}

__attribute__((constructor)) static void scrub_shim_from_ld_preload(void) {
    /* Only the inner Steam main (inside the pv container, launched by
       pv-adverb with -steam-lifetime-fd): the outer bootstrap binary is
       also named "steam" but must keep LD_PRELOAD intact so pv can
       forward it into the container. pv-adverb must not scrub either. */
    if (!is_steam_process()) return;
    if (!has_lifetime_fd_arg()) return;
    const char *cur = getenv("LD_PRELOAD");
    if (!cur || !strstr(cur, "libsteam_gamepad_sdl3")) return;
    char *copy = strdup(cur);
    char *out = malloc(strlen(cur) + 1);
    if (!copy || !out) {
        free(copy);
        free(out);
        return;
    }
    size_t len = 0;
    char *save = NULL;
    for (char *tok = strtok_r(copy, ":", &save); tok; tok = strtok_r(NULL, ":", &save)) {
        if (strstr(tok, "libsteam_gamepad_sdl3")) continue;
        if (len) out[len++] = ':';
        size_t tl = strlen(tok);
        memcpy(out + len, tok, tl);
        len += tl;
    }
    out[len] = '\0';
    free(copy);
    /* Also rewrite the initial environ string in place: Steam reads
       /proc/self/environ (initial block, unaffected by unsetenv) when
       building game launch environments. */
    char *val = getenv("LD_PRELOAD");
    if (val) {
        memcpy(val, out, len);
        val[len] = '\0';
    }
    if (len == 0) unsetenv("LD_PRELOAD");
    else setenv("LD_PRELOAD", out, 1);
    free(out);
}

static void sync_virtual_pads(void) {
    if (!is_steam_process()) return;
    if (g_in_hook) return;
    g_in_hook = 1;

    pthread_mutex_lock(&g_mu);
    if (!resolve_sdl_locked()) {
        pthread_mutex_unlock(&g_mu);
        g_in_hook = 0;
        return;
    }

    if (!g_mapping_added) {
        g_mapping_added = 1;
        if (pSDL_AddGamepadMapping) {
            int rc = pSDL_AddGamepadMapping(kSdlMapping);
            char msg[64];
            snprintf(msg, sizeof(msg), "SDL_AddGamepadMapping (with D-pad) rc=%d", rc);
            log_msg(msg);
        } else {
            log_msg("SDL_AddGamepadMapping symbol not found");
        }
    }

    uint64_t now = mono_ms();
    if (now - g_last_sync_ms < 4) {
        pthread_mutex_unlock(&g_mu);
        g_in_hook = 0;
        return;
    }
    g_last_sync_ms = now;

    volatile ShmLayout *shm = ensure_shm_locked();
    for (int i = 0; i < SHM_MAX_SLOTS; i++) {
        ShmSlot st;
        memset(&st, 0, sizeof(st));
        int ok = (shm != NULL) && read_slot(shm, i, &st) && st.connected;
        /* Grace: keep the virtual pad attached (neutral state) for 2.5 s
           after the SHM drops, so brief browser/WS blips don't flap it. */
        int grace = 0;
        if (ok) {
            g_pads[i].last_ok_ms = now;
            g_pads[i].neutralized = 0;
        } else if (g_pads[i].id != 0 && g_pads[i].last_ok_ms != 0 &&
                   now - g_pads[i].last_ok_ms < 2500) {
            grace = 1;
        }
        if (ok && g_pads[i].id == 0) {
            SDL_VirtualJoystickDesc desc;
            memset(&desc, 0, sizeof(desc));
            desc.version = (uint32_t)sizeof(desc);
            desc.type = SDL_JOYSTICK_TYPE_GAMEPAD;
            desc.vendor_id = 0x045eu;
            desc.product_id = 0x028eu;
            desc.naxes = 6;
            desc.nbuttons = 15;
            desc.nhats = 1;
            desc.name = "Xbox 360 Controller";
            desc.userdata = (void *)(intptr_t)i;
            desc.Rumble = cb_rumble;
            SDL_JoystickID id = pSDL_AttachVirtualJoystick(&desc);
            if (id != 0) {
                g_pads[i].id = id;
                g_pads[i].joy = pSDL_OpenJoystick(id);
                g_pads[i].last_pkt = 0xFFFFFFFFu;
                char msg[128];
                snprintf(msg, sizeof(msg), "attached virtual Xbox 360 slot=%d id=%u joy=%p",
                         i, (unsigned)id, (void *)g_pads[i].joy);
                log_msg(msg);
            } else {
                char msg[192];
                snprintf(msg, sizeof(msg), "attach failed slot=%d: %s",
                         i, pSDL_GetError ? pSDL_GetError() : "unknown");
                log_msg(msg);
            }
        } else if (!ok && !grace && g_pads[i].id != 0) {
            if (g_pads[i].joy) {
                pSDL_CloseJoystick(g_pads[i].joy);
                g_pads[i].joy = NULL;
            }
            pSDL_DetachVirtualJoystick(g_pads[i].id);
            char msg[96];
            snprintf(msg, sizeof(msg), "detached virtual slot=%d id=%u", i, (unsigned)g_pads[i].id);
            log_msg(msg);
            g_pads[i].id = 0;
            g_pads[i].last_pkt = 0;
            g_pads[i].last_ok_ms = 0;
            g_pads[i].neutralized = 0;
        }

        if (ok && g_pads[i].joy && st.packet_num != g_pads[i].last_pkt) {
            g_pads[i].last_pkt = st.packet_num;
            SDL_Joystick *j = g_pads[i].joy;
            pSDL_SetJoystickVirtualAxis(j, 0, st.lx);
            pSDL_SetJoystickVirtualAxis(j, 1, negate_i16(st.ly));
            pSDL_SetJoystickVirtualAxis(j, 2, st.rx);
            pSDL_SetJoystickVirtualAxis(j, 3, negate_i16(st.ry));
            pSDL_SetJoystickVirtualAxis(j, 4, (int16_t)((int)st.lt * 257 - 32768));
            pSDL_SetJoystickVirtualAxis(j, 5, (int16_t)((int)st.rt * 257 - 32768));

            static const uint16_t btn_bits[15] = {
                0x1000u, /* 0: A */
                0x2000u, /* 1: B */
                0x4000u, /* 2: X */
                0x8000u, /* 3: Y */
                0x0020u, /* 4: Back */
                0x0400u, /* 5: Guide */
                0x0010u, /* 6: Start */
                0x0040u, /* 7: LS */
                0x0080u, /* 8: RS */
                0x0100u, /* 9: LB */
                0x0200u, /* 10: RB */
                0x0001u, /* 11: DUp (Steam mapping has no hat D-pad) */
                0x0002u, /* 12: DDown */
                0x0004u, /* 13: DLeft */
                0x0008u, /* 14: DRight */
            };
            for (int b = 0; b < 15; b++) {
                pSDL_SetJoystickVirtualButton(j, b, (st.buttons & btn_bits[b]) != 0);
            }

            uint8_t hat = SDL_HAT_CENTERED;
            if (st.buttons & 0x0001u) hat |= SDL_HAT_UP;
            if (st.buttons & 0x0002u) hat |= SDL_HAT_DOWN;
            if (st.buttons & 0x0004u) hat |= SDL_HAT_LEFT;
            if (st.buttons & 0x0008u) hat |= SDL_HAT_RIGHT;
            pSDL_SetJoystickVirtualHat(j, 0, hat);
        } else if (grace && g_pads[i].joy && !g_pads[i].neutralized) {
            g_pads[i].neutralized = 1;
            g_pads[i].last_pkt = 0xFFFFFFFFu;
            SDL_Joystick *j = g_pads[i].joy;
            for (int a = 0; a < 4; a++) pSDL_SetJoystickVirtualAxis(j, a, 0);
            pSDL_SetJoystickVirtualAxis(j, 4, -32768);
            pSDL_SetJoystickVirtualAxis(j, 5, -32768);
            for (int b = 0; b < 15; b++) pSDL_SetJoystickVirtualButton(j, b, false);
            pSDL_SetJoystickVirtualHat(j, 0, SDL_HAT_CENTERED);
        }
    }

    pthread_mutex_unlock(&g_mu);
    g_in_hook = 0;
}

void SDL_UpdateJoysticks(void) {
    sync_virtual_pads();
    if (!real_UpdateJoysticks) real_UpdateJoysticks = lookup_sdl_sym("SDL_UpdateJoysticks");
    if (real_UpdateJoysticks) real_UpdateJoysticks();
}

void SDL_PumpEvents(void) {
    sync_virtual_pads();
    if (!real_PumpEvents) real_PumpEvents = lookup_sdl_sym("SDL_PumpEvents");
    if (real_PumpEvents) real_PumpEvents();
}

bool SDL_PollEvent(void *event) {
    sync_virtual_pads();
    if (!real_PollEvent) real_PollEvent = lookup_sdl_sym("SDL_PollEvent");
    return real_PollEvent ? real_PollEvent(event) : false;
}

SDL_JoystickID *SDL_GetJoysticks(int *count) {
    sync_virtual_pads();
    if (!real_GetJoysticks) real_GetJoysticks = lookup_sdl_sym("SDL_GetJoysticks");
    return real_GetJoysticks ? real_GetJoysticks(count) : NULL;
}

void *dlsym(void *handle, const char *symbol) {
    get_real_dlsym();
    if (!real_dlsym) return NULL;
    if (!is_steam_process()) return real_dlsym(handle, symbol);
    if (handle != RTLD_NEXT) {
        if (strcmp(symbol, "SDL_UpdateJoysticks") == 0) return (void *)SDL_UpdateJoysticks;
        if (strcmp(symbol, "SDL_PumpEvents") == 0) return (void *)SDL_PumpEvents;
        if (strcmp(symbol, "SDL_PollEvent") == 0) return (void *)SDL_PollEvent;
        if (strcmp(symbol, "SDL_GetJoysticks") == 0) return (void *)SDL_GetJoysticks;
    }
    return real_dlsym(handle, symbol);
}
