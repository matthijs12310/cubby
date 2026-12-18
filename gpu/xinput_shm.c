#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#define SHM_MAGIC 0x44504758u /* "XGPD" */
#define SHM_VERSION 1u
#define SHM_MAX_SLOTS 4u
#define SHM_SIZE 4096u
#define SHM_FLAG_OVERLAY_ACTIVE 1u

#ifndef ERROR_DEVICE_NOT_CONNECTED
#define ERROR_DEVICE_NOT_CONNECTED 1167u
#endif
#ifndef ERROR_EMPTY
#define ERROR_EMPTY 4306u
#endif
#ifndef WM_DEVICECHANGE
#define WM_DEVICECHANGE 0x0219u
#endif
#ifndef DBT_DEVNODES_CHANGED
#define DBT_DEVNODES_CHANGED 0x0007u
#endif

#define XINPUT_DEVTYPE_GAMEPAD 0x01
#define XINPUT_DEVSUBTYPE_GAMEPAD 0x01
#define XINPUT_GAMEPAD_GUIDE 0x0400

#define BATTERY_TYPE_WIRED 0x01
#define BATTERY_LEVEL_FULL 0x03

typedef struct {
    WORD wButtons;
    BYTE bLeftTrigger;
    BYTE bRightTrigger;
    SHORT sThumbLX;
    SHORT sThumbLY;
    SHORT sThumbRX;
    SHORT sThumbRY;
} XINPUT_GAMEPAD;

typedef struct {
    DWORD dwPacketNumber;
    XINPUT_GAMEPAD Gamepad;
} XINPUT_STATE;

typedef struct {
    WORD wLeftMotorSpeed;
    WORD wRightMotorSpeed;
} XINPUT_VIBRATION;

typedef struct {
    BYTE Type;
    BYTE SubType;
    WORD Flags;
    XINPUT_GAMEPAD Gamepad;
    XINPUT_VIBRATION Vibration;
} XINPUT_CAPABILITIES;

typedef struct {
    XINPUT_CAPABILITIES Capabilities;
    WORD VendorId;
    WORD ProductId;
    WORD ProductVersion;
    WORD unk1;
    DWORD unk2;
} XINPUT_CAPABILITIES_EX;

typedef struct {
    BYTE BatteryType;
    BYTE BatteryLevel;
} XINPUT_BATTERY_INFORMATION;

typedef struct {
    WORD VirtualKey;
    WCHAR Unicode;
    WORD Flags;
    BYTE UserIndex;
    BYTE HidCode;
} XINPUT_KEYSTROKE;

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

static CRITICAL_SECTION g_cs;
static HANDLE g_file = INVALID_HANDLE_VALUE;
static HANDLE g_map = NULL;
static volatile ShmLayout *g_shm = NULL;
static int g_writable = 0;
static ULONGLONG g_last_probe = 0;

static ShmSlot g_last_good[SHM_MAX_SLOTS];
static uint8_t g_has_last_good[SHM_MAX_SLOTS];
static ULONGLONG g_last_conn_ms[SHM_MAX_SLOTS];
static uint8_t g_logged_poll[SHM_MAX_SLOTS];
static volatile LONG g_fallback_count = 0;
static volatile LONG g_stopping = 0;
static volatile LONG g_watcher_started = 0;
static HANDLE g_watcher_thread = NULL;

static void xshm_log(const char *msg) {
    char line[320];
    int n = snprintf(line, sizeof(line), "[pid=%lu t=%llu] %s\n",
                     (unsigned long)GetCurrentProcessId(),
                     (unsigned long long)GetTickCount64(),
                     msg ? msg : "");
    if (n <= 0) return;
    if (n >= (int)sizeof(line)) n = (int)sizeof(line) - 1;
    HANDLE f = CreateFileA(
        "Z:\\tmp\\xinput_shm.log",
        FILE_APPEND_DATA,
        FILE_SHARE_READ | FILE_SHARE_WRITE,
        NULL,
        OPEN_ALWAYS,
        FILE_ATTRIBUTE_NORMAL,
        NULL);
    if (f != INVALID_HANDLE_VALUE) {
        DWORD wr = 0;
        WriteFile(f, line, (DWORD)n, &wr, NULL);
        CloseHandle(f);
    }
}

typedef struct {
    DWORD pid;
    DWORD(WINAPI *pGetWindowThreadProcessId)(HWND, LPDWORD);
    BOOL(WINAPI *pPostMessageW)(HWND, UINT, WPARAM, LPARAM);
    int sent;
} NotifyCtx;

static BOOL CALLBACK enum_win_cb(HWND hwnd, LPARAM lparam) {
    NotifyCtx *ctx = (NotifyCtx *)lparam;
    DWORD pid = 0;
    ctx->pGetWindowThreadProcessId(hwnd, &pid);
    if (pid == ctx->pid) {
        if (ctx->pPostMessageW(hwnd, WM_DEVICECHANGE, (WPARAM)DBT_DEVNODES_CHANGED, 0)) {
            ctx->sent++;
        }
    }
    return TRUE;
}

static void notify_device_change(void) {
    HMODULE u32 = GetModuleHandleA("user32.dll");
    if (!u32) return;
    BOOL(WINAPI *pEnumWindows)(WNDENUMPROC, LPARAM) =
        (BOOL(WINAPI *)(WNDENUMPROC, LPARAM))(void *)GetProcAddress(u32, "EnumWindows");
    DWORD(WINAPI *pGetWindowThreadProcessId)(HWND, LPDWORD) =
        (DWORD(WINAPI *)(HWND, LPDWORD))(void *)GetProcAddress(u32, "GetWindowThreadProcessId");
    BOOL(WINAPI *pPostMessageW)(HWND, UINT, WPARAM, LPARAM) =
        (BOOL(WINAPI *)(HWND, UINT, WPARAM, LPARAM))(void *)GetProcAddress(u32, "PostMessageW");
    if (!pEnumWindows || !pGetWindowThreadProcessId || !pPostMessageW) return;

    NotifyCtx ctx;
    ctx.pid = GetCurrentProcessId();
    ctx.pGetWindowThreadProcessId = pGetWindowThreadProcessId;
    ctx.pPostMessageW = pPostMessageW;
    ctx.sent = 0;
    pEnumWindows(enum_win_cb, (LPARAM)&ctx);

    char msg[96];
    snprintf(msg, sizeof(msg), "WM_DEVICECHANGE notified %d windows", ctx.sent);
    xshm_log(msg);
}

static int read_slot(DWORD idx, ShmSlot *out);

static DWORD WINAPI watcher_thread_proc(LPVOID param) {
    (void)param;
    uint32_t prev_conn[SHM_MAX_SLOTS];
    for (DWORD i = 0; i < SHM_MAX_SLOTS; i++) {
        ShmSlot s;
        prev_conn[i] = (read_slot(i, &s) && s.connected) ? 1u : 0u;
    }
    while (__atomic_load_n(&g_stopping, __ATOMIC_ACQUIRE) == 0) {
        Sleep(250);
        if (__atomic_load_n(&g_stopping, __ATOMIC_ACQUIRE) != 0) break;
        int any_hotplug = 0;
        for (DWORD i = 0; i < SHM_MAX_SLOTS; i++) {
            ShmSlot s;
            uint32_t cur = (read_slot(i, &s) && s.connected) ? 1u : 0u;
            if (cur && !prev_conn[i]) {
                char msg[96];
                snprintf(msg, sizeof(msg), "hotplug slot=%lu -> WM_DEVICECHANGE", (unsigned long)i);
                xshm_log(msg);
                any_hotplug = 1;
            }
            prev_conn[i] = cur;
        }
        if (any_hotplug) {
            notify_device_change();
        }
    }
    return 0;
}

static void unmap_shm_locked(void) {
    if (g_shm) {
        UnmapViewOfFile((LPCVOID)g_shm);
        g_shm = NULL;
    }
    if (g_map) {
        CloseHandle(g_map);
        g_map = NULL;
    }
    if (g_file != INVALID_HANDLE_VALUE) {
        CloseHandle(g_file);
        g_file = INVALID_HANDLE_VALUE;
    }
    g_writable = 0;
}

static volatile ShmLayout *ensure_mapped(void) {
    volatile ShmLayout *shm = __atomic_load_n(&g_shm, __ATOMIC_ACQUIRE);
    if (shm && shm->hdr.magic == SHM_MAGIC && shm->hdr.version == SHM_VERSION) {
        return shm;
    }

    EnterCriticalSection(&g_cs);
    shm = g_shm;
    if (shm && shm->hdr.magic == SHM_MAGIC && shm->hdr.version == SHM_VERSION) {
        LeaveCriticalSection(&g_cs);
        return shm;
    }

    ULONGLONG now = GetTickCount64();
    if (now - g_last_probe < 250) {
        LeaveCriticalSection(&g_cs);
        return NULL;
    }
    g_last_probe = now;

    unmap_shm_locked();

    char path[MAX_PATH];
    DWORD n = GetEnvironmentVariableA("XINPUT_SHM_FILE", path, sizeof(path));
    if (n == 0 || n >= sizeof(path)) {
        lstrcpynA(path, "Z:\\dev\\shm\\gamepad_state.bin", sizeof(path));
    }

    DWORD share = FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE;
    HANDLE fh = CreateFileA(path, GENERIC_READ | GENERIC_WRITE, share, NULL, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, NULL);
    int writable = 1;
    if (fh == INVALID_HANDLE_VALUE) {
        fh = CreateFileA(path, GENERIC_READ, share, NULL, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, NULL);
        writable = 0;
    }
    if (fh == INVALID_HANDLE_VALUE) {
        LeaveCriticalSection(&g_cs);
        return NULL;
    }

    HANDLE mh = CreateFileMappingA(fh, NULL, writable ? PAGE_READWRITE : PAGE_READONLY, 0, SHM_SIZE, NULL);
    if (!mh) {
        CloseHandle(fh);
        LeaveCriticalSection(&g_cs);
        return NULL;
    }

    void *view = MapViewOfFile(mh, writable ? FILE_MAP_WRITE : FILE_MAP_READ, 0, 0, SHM_SIZE);
    if (!view) {
        CloseHandle(mh);
        CloseHandle(fh);
        LeaveCriticalSection(&g_cs);
        return NULL;
    }

    g_file = fh;
    g_map = mh;
    g_writable = writable;
    __atomic_store_n(&g_shm, (volatile ShmLayout *)view, __ATOMIC_RELEASE);
    shm = g_shm;
    LeaveCriticalSection(&g_cs);

    if (shm->hdr.magic != SHM_MAGIC || shm->hdr.version != SHM_VERSION) {
        return NULL;
    }
    xshm_log(writable ? "mapped gamepad SHM (rw)" : "mapped gamepad SHM (ro)");
    if (__atomic_load_n(&g_stopping, __ATOMIC_ACQUIRE) == 0 &&
        InterlockedCompareExchange(&g_watcher_started, 1, 0) == 0) {
        HANDLE th = CreateThread(NULL, 0, watcher_thread_proc, NULL, 0, NULL);
        if (th) {
            g_watcher_thread = th;
        } else {
            InterlockedExchange(&g_watcher_started, 0);
        }
    }
    return shm;
}

static int read_slot(DWORD idx, ShmSlot *out) {
    if (idx >= SHM_MAX_SLOTS) return 0;
    volatile ShmLayout *shm = ensure_mapped();
    if (!shm) return 0;
    volatile const ShmSlot *slot = &shm->slots[idx];

    for (int attempt = 0; attempt < 64; attempt++) {
        uint32_t s1 = __atomic_load_n(&slot->seq, __ATOMIC_ACQUIRE);
        if (s1 & 1u) {
            if (attempt < 16) __asm__ __volatile__("pause" ::: "memory");
            else SwitchToThread();
            continue;
        }
        *out = *(const ShmSlot *)slot;
        __atomic_thread_fence(__ATOMIC_ACQUIRE);
        uint32_t s2 = __atomic_load_n(&slot->seq, __ATOMIC_ACQUIRE);
        if (s1 == s2) {
            EnterCriticalSection(&g_cs);
            g_last_good[idx] = *out;
            g_has_last_good[idx] = 1;
            LeaveCriticalSection(&g_cs);
            return 1;
        }
        if (attempt < 16) __asm__ __volatile__("pause" ::: "memory");
        else SwitchToThread();
    }

    int have = 0;
    EnterCriticalSection(&g_cs);
    if (g_has_last_good[idx]) {
        *out = g_last_good[idx];
        have = 1;
    }
    LeaveCriticalSection(&g_cs);
    if (have) {
        LONG cnt = InterlockedIncrement(&g_fallback_count);
        if (cnt <= 5 || (cnt % 100) == 0) {
            char msg[96];
            snprintf(msg, sizeof(msg), "seqlock fallback slot=%lu count=%ld",
                     (unsigned long)idx, (long)cnt);
            xshm_log(msg);
        }
        return 1;
    }
    return 0;
}

static int is_slot_connected_or_grace(DWORD idx, ShmSlot *out, int *in_grace) {
    if (in_grace) *in_grace = 0;
    if (idx >= SHM_MAX_SLOTS) return 0;
    if (!read_slot(idx, out)) return 0;

    ULONGLONG now = GetTickCount64();
    if (out->connected) {
        int first = 0;
        EnterCriticalSection(&g_cs);
        g_last_conn_ms[idx] = now;
        if (!g_logged_poll[idx]) {
            g_logged_poll[idx] = 1;
            first = 1;
        }
        LeaveCriticalSection(&g_cs);
        if (first) {
            char msg[96];
            snprintf(msg, sizeof(msg), "first connected poll slot=%lu pkt=%lu",
                     (unsigned long)idx, (unsigned long)out->packet_num);
            xshm_log(msg);
        }
        return 1;
    }

    int was_conn = 0;
    EnterCriticalSection(&g_cs);
    ULONGLONG last = g_last_conn_ms[idx];
    if (last != 0 && (now - last) < 3000ULL) {
        if (in_grace) *in_grace = 1;
        LeaveCriticalSection(&g_cs);
        return 1;
    }
    if (last != 0) {
        g_last_conn_ms[idx] = 0;
        g_logged_poll[idx] = 0;
        was_conn = 1;
    }
    LeaveCriticalSection(&g_cs);
    if (was_conn) {
        char msg[96];
        snprintf(msg, sizeof(msg), "slot=%lu disconnected after 3s grace", (unsigned long)idx);
        xshm_log(msg);
    }
    return 0;
}

static DWORD get_state_internal(DWORD dwUserIndex, XINPUT_STATE *pState, WORD buttonMask) {
    if (!pState) return ERROR_BAD_ARGUMENTS;
    if (dwUserIndex >= SHM_MAX_SLOTS) return ERROR_DEVICE_NOT_CONNECTED;

    ShmSlot s;
    int in_grace = 0;
    if (!is_slot_connected_or_grace(dwUserIndex, &s, &in_grace)) {
        return ERROR_DEVICE_NOT_CONNECTED;
    }

    pState->dwPacketNumber = s.packet_num;
    /* Always report real state: games call XInputEnable(FALSE) on focus
       loss and may never re-enable this DLL instance, which previously
       zeroed the pad permanently after the first focus change.
       Mute inputs (while keeping connected) when Steam Desktop/BPM is active. */
    volatile ShmLayout *shm = g_shm;
    uint32_t hdr_flags = (shm != NULL) ? __atomic_load_n(&shm->hdr.reserved, __ATOMIC_ACQUIRE) : 0u;
    if (in_grace || (hdr_flags & SHM_FLAG_OVERLAY_ACTIVE)) {
        memset(&pState->Gamepad, 0, sizeof(pState->Gamepad));
    } else {
        pState->Gamepad.wButtons = (WORD)(s.buttons & buttonMask);
        pState->Gamepad.bLeftTrigger = s.lt;
        pState->Gamepad.bRightTrigger = s.rt;
        pState->Gamepad.sThumbLX = s.lx;
        pState->Gamepad.sThumbLY = s.ly;
        pState->Gamepad.sThumbRX = s.rx;
        pState->Gamepad.sThumbRY = s.ry;
    }
    return ERROR_SUCCESS;
}

DWORD WINAPI XInputGetState(DWORD dwUserIndex, XINPUT_STATE *pState) {
    return get_state_internal(dwUserIndex, pState, (WORD)~XINPUT_GAMEPAD_GUIDE);
}

DWORD WINAPI XInputGetStateEx(DWORD dwUserIndex, XINPUT_STATE *pState) {
    return get_state_internal(dwUserIndex, pState, 0xFFFFu);
}

DWORD WINAPI XInputSetState(DWORD dwUserIndex, XINPUT_VIBRATION *pVibration) {
    if (!pVibration) return ERROR_BAD_ARGUMENTS;
    if (dwUserIndex >= SHM_MAX_SLOTS) return ERROR_DEVICE_NOT_CONNECTED;

    ShmSlot s;
    int in_grace = 0;
    if (!is_slot_connected_or_grace(dwUserIndex, &s, &in_grace)) {
        return ERROR_DEVICE_NOT_CONNECTED;
    }

    volatile ShmLayout *shm = g_shm;
    uint32_t hdr_flags = (shm != NULL) ? __atomic_load_n(&shm->hdr.reserved, __ATOMIC_ACQUIRE) : 0u;
    if (shm && g_writable && !in_grace && s.connected && !(hdr_flags & SHM_FLAG_OVERLAY_ACTIVE)) {
        volatile ShmSlot *slot = &shm->slots[dwUserIndex];
        __atomic_store_n(&slot->rumble_left, pVibration->wLeftMotorSpeed, __ATOMIC_RELAXED);
        __atomic_store_n(&slot->rumble_right, pVibration->wRightMotorSpeed, __ATOMIC_RELAXED);
        __atomic_add_fetch(&slot->rumble_seq, 1u, __ATOMIC_RELEASE);
    }
    return ERROR_SUCCESS;
}

DWORD WINAPI XInputGetCapabilities(DWORD dwUserIndex, DWORD dwFlags, XINPUT_CAPABILITIES *pCapabilities) {
    (void)dwFlags;
    if (!pCapabilities) return ERROR_BAD_ARGUMENTS;
    if (dwUserIndex >= SHM_MAX_SLOTS) return ERROR_DEVICE_NOT_CONNECTED;

    ShmSlot s;
    if (!is_slot_connected_or_grace(dwUserIndex, &s, NULL)) {
        return ERROR_DEVICE_NOT_CONNECTED;
    }

    memset(pCapabilities, 0, sizeof(*pCapabilities));
    pCapabilities->Type = XINPUT_DEVTYPE_GAMEPAD;
    pCapabilities->SubType = XINPUT_DEVSUBTYPE_GAMEPAD;
    pCapabilities->Flags = 0;
    pCapabilities->Gamepad.wButtons = 0xF3FFu;
    pCapabilities->Gamepad.bLeftTrigger = 0xFFu;
    pCapabilities->Gamepad.bRightTrigger = 0xFFu;
    pCapabilities->Gamepad.sThumbLX = (SHORT)-64;
    pCapabilities->Gamepad.sThumbLY = (SHORT)-64;
    pCapabilities->Gamepad.sThumbRX = (SHORT)-64;
    pCapabilities->Gamepad.sThumbRY = (SHORT)-64;
    pCapabilities->Vibration.wLeftMotorSpeed = 0xFFFFu;
    pCapabilities->Vibration.wRightMotorSpeed = 0xFFFFu;
    return ERROR_SUCCESS;
}

DWORD WINAPI XInputGetCapabilitiesEx(DWORD a1, DWORD dwUserIndex, DWORD dwFlags, XINPUT_CAPABILITIES_EX *pCapsEx) {
    (void)a1;
    if (!pCapsEx) return ERROR_BAD_ARGUMENTS;
    memset(pCapsEx, 0, sizeof(*pCapsEx));
    DWORD rc = XInputGetCapabilities(dwUserIndex, dwFlags, &pCapsEx->Capabilities);
    if (rc != ERROR_SUCCESS) return rc;
    pCapsEx->VendorId = 0x045Eu;
    pCapsEx->ProductId = 0x028Eu;
    pCapsEx->ProductVersion = 0x0114u;
    return ERROR_SUCCESS;
}

void WINAPI XInputEnable(BOOL enable) {
    (void)enable; /* no-op: always report real SHM state */
}

DWORD WINAPI XInputGetBatteryInformation(DWORD dwUserIndex, BYTE devType, XINPUT_BATTERY_INFORMATION *pBatteryInformation) {
    (void)devType;
    if (!pBatteryInformation) return ERROR_BAD_ARGUMENTS;
    if (dwUserIndex >= SHM_MAX_SLOTS) return ERROR_DEVICE_NOT_CONNECTED;

    ShmSlot s;
    if (!is_slot_connected_or_grace(dwUserIndex, &s, NULL)) {
        return ERROR_DEVICE_NOT_CONNECTED;
    }

    pBatteryInformation->BatteryType = BATTERY_TYPE_WIRED;
    pBatteryInformation->BatteryLevel = BATTERY_LEVEL_FULL;
    return ERROR_SUCCESS;
}

DWORD WINAPI XInputGetKeystroke(DWORD dwUserIndex, DWORD dwReserved, XINPUT_KEYSTROKE *pKeystroke) {
    (void)dwReserved;
    if (!pKeystroke) return ERROR_BAD_ARGUMENTS;
    if (dwUserIndex >= SHM_MAX_SLOTS && dwUserIndex != 0xFFu) {
        return ERROR_DEVICE_NOT_CONNECTED;
    }
    return ERROR_EMPTY;
}

DWORD WINAPI XInputGetDSoundAudioDeviceGuids(DWORD dwUserIndex, GUID *pDSoundRenderGuid, GUID *pDSoundCaptureGuid) {
    if (dwUserIndex >= SHM_MAX_SLOTS) return ERROR_DEVICE_NOT_CONNECTED;
    ShmSlot s;
    if (!is_slot_connected_or_grace(dwUserIndex, &s, NULL)) {
        return ERROR_DEVICE_NOT_CONNECTED;
    }
    if (pDSoundRenderGuid) memset(pDSoundRenderGuid, 0, sizeof(GUID));
    if (pDSoundCaptureGuid) memset(pDSoundCaptureGuid, 0, sizeof(GUID));
    return ERROR_SUCCESS;
}

DWORD WINAPI XInputGetAudioDeviceIds(DWORD dwUserIndex, LPWSTR pRenderDeviceId, UINT *pRenderCount, LPWSTR pCaptureDeviceId, UINT *pCaptureCount) {
    (void)pRenderDeviceId;
    (void)pCaptureDeviceId;
    if (dwUserIndex >= SHM_MAX_SLOTS) return ERROR_DEVICE_NOT_CONNECTED;
    ShmSlot s;
    if (!is_slot_connected_or_grace(dwUserIndex, &s, NULL)) {
        return ERROR_DEVICE_NOT_CONNECTED;
    }
    if (pRenderCount) *pRenderCount = 0;
    if (pCaptureCount) *pCaptureCount = 0;
    return ERROR_SUCCESS;
}

BOOL WINAPI DllMain(HINSTANCE hinst, DWORD reason, LPVOID reserved) {
    (void)hinst;
    if (reason == DLL_PROCESS_ATTACH) {
        InitializeCriticalSection(&g_cs);
        xshm_log("DllMain DLL_PROCESS_ATTACH");
    } else if (reason == DLL_PROCESS_DETACH) {
        __atomic_store_n(&g_stopping, 1, __ATOMIC_RELEASE);
        if (reserved != NULL) {
            return TRUE;
        }
        if (g_watcher_thread) {
            CloseHandle(g_watcher_thread);
            g_watcher_thread = NULL;
        }
        EnterCriticalSection(&g_cs);
        unmap_shm_locked();
        LeaveCriticalSection(&g_cs);
        DeleteCriticalSection(&g_cs);
    }
    return TRUE;
}
