/* Paint the latest DXVK headless ring v3 frame into the game's X11 window.
 *
 * Usage: ring_painter <ring_file> <window_title> [max_fps]
 *
 * The game renders offscreen (DXVK_HEADLESS=1) and writes RGBA frames into a
 * shared-memory ring with 3 slots and a seqlock header. This helper copies the
 * newest complete frame into the game's own X window (MIT-SHM when available)
 * so Steam Remote Play and screen capture show the real picture instead of a
 * white window. It repaints every 0.5 s so the window stays filled after
 * Expose events.
 *
 * Ring layout (v3):
 *   offset 0    global header page (4096 bytes):
 *     0  magic 'DXHR'   4 version(3)   8 slot_count   12 width
 *     16 height         20 format(0)   24 stride       28 slot_size
 *     32 data_offset    40 published (uint64 = serial<<2 | slot)
 *   slot i at data_offset + i*slot_size (4096-byte header, then pixels):
 *     0  magic          4 state (serial<<1 | 1 writing, serial<<1 ready)
 *     8  width          12 height      16 format       20 stride
 *     24..63 reserved   4096.. pixels RGBA8
 */
#include <X11/Xlib.h>
#include <X11/Xutil.h>
#include <X11/extensions/XShm.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ipc.h>
#include <sys/mman.h>
#include <sys/shm.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

#define MAGIC 0x52485844u
#define RING_HDR 4096u
#define SLOT_HDR 4096u

static double now_s(void) {
  struct timespec ts;
  clock_gettime(CLOCK_MONOTONIC, &ts);
  return (double)ts.tv_sec + (double)ts.tv_nsec / 1e9;
}

static int ignore_xerror(Display *dpy, XErrorEvent *ev) {
  (void)dpy;
  (void)ev;
  return 0;
}

static Window find_window_rec(Display *dpy, Window w, const char *title, int depth) {
  char *name = NULL;
  Window found = 0;
  if (XFetchName(dpy, w, &name) && name) {
    if (strstr(name, title)) found = w;
    XFree(name);
  }
  if (!found) {
    Atom netname = XInternAtom(dpy, "_NET_WM_NAME", False);
    Atom type = 0;
    int fmt = 0;
    unsigned long nitems = 0, after = 0;
    unsigned char *data = NULL;
    if (XGetWindowProperty(dpy, w, netname, 0, 256, False, AnyPropertyType,
                           &type, &fmt, &nitems, &after, &data) == Success && data) {
      if (nitems > 0 && strstr((char *)data, title)) found = w;
      XFree(data);
    }
  }
  if (found || depth <= 0) return found;
  Window r, parent, *kids = NULL;
  unsigned int n = 0;
  if (!XQueryTree(dpy, w, &r, &parent, &kids, &n)) return 0;
  for (unsigned int i = 0; i < n && !found; i++) {
    found = find_window_rec(dpy, kids[i], title, depth - 1);
  }
  if (kids) XFree(kids);
  return found;
}

static int make_shm_image(Display *dpy, Visual *vis, int depth, uint32_t w, uint32_t h,
                          XImage **out_img, XShmSegmentInfo *shm, unsigned char **out_buf) {
  XImage *img = XShmCreateImage(dpy, vis, depth, ZPixmap, NULL, shm, w, h);
  if (!img) return 0;
  shm->shmid = shmget(IPC_PRIVATE, (size_t)img->bytes_per_line * img->height, IPC_CREAT | 0777);
  if (shm->shmid < 0) {
    img->data = NULL;
    XDestroyImage(img);
    return 0;
  }
  shm->shmaddr = img->data = (char *)shmat(shm->shmid, NULL, 0);
  if (shm->shmaddr == (char *)-1) {
    shmctl(shm->shmid, IPC_RMID, NULL);
    img->data = NULL;
    XDestroyImage(img);
    return 0;
  }
  shm->readOnly = False;
  XShmAttach(dpy, shm);
  XSync(dpy, False);
  shmctl(shm->shmid, IPC_RMID, NULL); /* freed when detached/exited */
  *out_img = img;
  *out_buf = (unsigned char *)img->data;
  return 1;
}

static inline uint32_t clamp_u8(int v) {
  return (uint32_t)(v < 0 ? 0 : (v > 255 ? 255 : v));
}

int main(int argc, char **argv) {
  const char *path = argc > 1 ? argv[1] : "/dev/shm/dxvk_ring.bin";
  const char *title = argc > 2 ? argv[2] : "Deep Rock Galactic";
  int maxfps = argc > 3 ? atoi(argv[3]) : 240;
  if (maxfps <= 0) maxfps = 240;
  double min_period = 1.0 / maxfps;

  XSetErrorHandler(ignore_xerror);
  Display *dpy = XOpenDisplay(NULL);
  if (!dpy) {
    fprintf(stderr, "ring_painter: cannot open display\n");
    return 1;
  }
  int scr = DefaultScreen(dpy);
  Visual *vis = DefaultVisual(dpy, scr);
  int depth = DefaultDepth(dpy, scr);
  Window root = RootWindow(dpy, scr);

  int fd = -1;
  dev_t dev = 0;
  ino_t ino = 0;
  unsigned char *map = NULL;
  size_t map_size = 0;
  uint32_t w = 0, h = 0, fmt = 0, slot_count = 0, data_offset = 0;
  uint64_t slot_size = 0, frame_bytes = 0, last_pub = 0;
  unsigned char *raw = NULL, *out = NULL;
  XImage *img = NULL;
  XShmSegmentInfo shm;
  int use_shm = 0;
  GC gc = 0;
  Window win = 0;
  double last_find = 0.0, last_paint = 0.0, t0 = now_s();
  unsigned long frames = 0;

  while (1) {
    double t = now_s();
    /* Reopen the ring file if it was replaced. */
    if (fd >= 0) {
      struct stat pst;
      if (stat(path, &pst) == 0 && (pst.st_ino != ino || pst.st_dev != dev)) {
        close(fd);
        munmap(map, map_size);
        fd = -1;
        map = NULL;
        map_size = 0;
        w = h = 0;
      }
    }
    if (fd < 0) {
      fd = open(path, O_RDONLY);
      if (fd < 0) {
        usleep(50000);
        continue;
      }
      struct stat fst;
      if (fstat(fd, &fst) != 0 || fst.st_size < 64) {
        close(fd);
        fd = -1;
        usleep(20000);
        continue;
      }
      ino = fst.st_ino;
      dev = fst.st_dev;
      w = h = 0;
    }
    if (!map) {
      struct stat st;
      if (fstat(fd, &st) != 0 || st.st_size < RING_HDR) {
        usleep(20000);
        continue;
      }
      size_t msz = (size_t)st.st_size;
      unsigned char *m = mmap(NULL, msz, PROT_READ, MAP_SHARED, fd, 0);
      if (m == MAP_FAILED) {
        usleep(20000);
        continue;
      }
      uint32_t hdr[10];
      uint64_t pub = 0;
      memcpy(hdr, m, 40);
      memcpy(&pub, m + 40, 8);
      (void)pub;
      if (hdr[0] != MAGIC || hdr[1] != 3u || hdr[2] < 1u || hdr[2] > 8u ||
          hdr[3] == 0 || hdr[3] > 7680 || hdr[4] == 0 || hdr[4] > 4320 || hdr[5] > 1u ||
          (hdr[5] == 1u && ((hdr[3] & 1u) || (hdr[4] & 1u)))) {
        munmap(m, msz);
        usleep(20000);
        continue;
      }
      uint32_t rw = hdr[3], rh = hdr[4], rfmt = hdr[5], slots = hdr[2], doff = hdr[8];
      uint64_t fbytes = (rfmt == 1u) ? ((uint64_t)rw * rh * 3u / 2u) : ((uint64_t)rw * rh * 4u);
      uint64_t ssz = hdr[7];
      uint64_t need = (uint64_t)doff + (uint64_t)slots * ssz;
      if (ssz < (uint64_t)SLOT_HDR + fbytes || need > msz || doff < 64u) {
        munmap(m, msz);
        usleep(20000);
        continue;
      }
      map = m;
      map_size = msz;
      w = rw;
      h = rh;
      fmt = rfmt;
      slot_count = slots;
      data_offset = doff;
      slot_size = ssz;
      frame_bytes = fbytes;
      last_pub = 0;

      raw = malloc(frame_bytes);
      if (!raw) return 1;
      memset(&shm, 0, sizeof(shm));
      use_shm = make_shm_image(dpy, vis, depth, w, h, &img, &shm, &out);
      if (!use_shm) {
        out = malloc((size_t)w * h * 4u);
        if (!out) return 1;
        img = XCreateImage(dpy, vis, depth, ZPixmap, 0, (char *)out, w, h, 32, (int)(w * 4u));
      }
      if (!img) {
        fprintf(stderr, "ring_painter: XCreateImage failed\n");
        return 1;
      }
      fprintf(stderr, "ring_painter: ring %ux%u fmt=%u slot %llu x%u (%s)\n", w, h, fmt,
              (unsigned long long)slot_size, slot_count, use_shm ? "shm" : "putimage");
    }
    if (t - last_paint < min_period) {
      usleep(500);
      continue;
    }

    uint64_t pub = 0;
    memcpy(&pub, map + 40, 8);
    __sync_synchronize();
    uint32_t slot = (uint32_t)(pub & 3u);
    uint32_t serial = (uint32_t)(pub >> 2);
    if (pub == 0 || serial == 0 || slot >= slot_count) {
      usleep(1000);
      continue;
    }
    uint64_t base = (uint64_t)data_offset + (uint64_t)slot * slot_size;
    uint32_t shdr[6];
    memcpy(shdr, map + base, 24);
    if (shdr[0] != MAGIC || shdr[2] != w || shdr[3] != h || shdr[4] != fmt || shdr[1] != (serial << 1)) {
      usleep(500);
      continue;
    }
    int changed = (pub != last_pub);
    if (!changed && (t - last_paint) < 0.5) {
      usleep(1000);
      continue;
    }
    if (changed) {
      memcpy(raw, map + base + SLOT_HDR, frame_bytes);
      __sync_synchronize();
      uint64_t pub2 = 0;
      uint32_t state2 = 0;
      memcpy(&pub2, map + 40, 8);
      memcpy(&state2, map + base + 4, 4);
      if (pub2 != pub || state2 != shdr[1]) {
        continue; /* writer reused the slot or started a new one */
      }
      int bpl = img->bytes_per_line;
      if (fmt == 1u) {
        const uint8_t *yplane = raw;
        const uint8_t *uvplane = raw + (size_t)w * h;
        for (uint32_t y = 0; y < h; y++) {
          const uint8_t *yp = yplane + (size_t)y * w;
          const uint8_t *uvp = uvplane + (size_t)(y >> 1) * w;
          uint32_t *d = (uint32_t *)(img->data + (size_t)y * bpl);
          for (uint32_t x = 0; x < w; x++) {
            int C = (int)yp[x] - 16;
            int D = (int)uvp[(x & ~1u)] - 128;
            int E = (int)uvp[(x & ~1u) + 1u] - 128;
            int c298 = 298 * C + 128;
            uint32_t r = clamp_u8((c298 + 459 * E) >> 8);
            uint32_t g = clamp_u8((c298 - 55 * D - 136 * E) >> 8);
            uint32_t b = clamp_u8((c298 + 541 * D) >> 8);
            d[x] = (r << 16) | (g << 8) | b;
          }
        }
      } else {
        uint32_t *src = (uint32_t *)raw;
        size_t npx = (size_t)w * h;
        if (bpl == (int)(w * 4u)) {
          uint32_t *dst = (uint32_t *)img->data;
          for (size_t i = 0; i < npx; i++) {
            uint32_t p = src[i];
            dst[i] = (p & 0x0000ff00u) | ((p & 0x000000ffu) << 16) | ((p >> 16) & 0x000000ffu);
          }
        } else {
          for (uint32_t y = 0; y < h; y++) {
            uint32_t *s = src + (size_t)y * w;
            uint32_t *d = (uint32_t *)(img->data + (size_t)y * bpl);
            for (uint32_t x = 0; x < w; x++) {
              uint32_t p = s[x];
              d[x] = (p & 0x0000ff00u) | ((p & 0x000000ffu) << 16) | ((p >> 16) & 0x000000ffu);
            }
          }
        }
      }
      last_pub = pub;
    }
    while (XPending(dpy)) {
      XEvent ev;
      XNextEvent(dpy, &ev);
      if (ev.type == DestroyNotify && ev.xdestroywindow.window == win) {
        if (gc) {
          XFreeGC(dpy, gc);
          gc = 0;
        }
        win = 0;
        last_find = 0.0;
      }
    }
    if (win) {
      XWindowAttributes wa;
      if (!XGetWindowAttributes(dpy, win, &wa) || wa.map_state != IsViewable) {
        if (gc) {
          XFreeGC(dpy, gc);
          gc = 0;
        }
        win = 0;
        last_find = 0.0;
      }
    }
    if (!win || t - last_find > 1.0) {
      Window nw = find_window_rec(dpy, root, title, 4);
      if (nw != win) {
        if (gc) {
          XFreeGC(dpy, gc);
          gc = 0;
        }
        if (nw) {
          XSelectInput(dpy, nw, ExposureMask | StructureNotifyMask);
          gc = XCreateGC(dpy, nw, 0, NULL);
          fprintf(stderr, "ring_painter: painting window 0x%lx\n", (unsigned long)nw);
        }
        win = nw;
      }
      last_find = t;
    }
    if (win) {
      if (use_shm) {
        XShmPutImage(dpy, win, gc, img, 0, 0, 0, 0, w, h, False);
        XSync(dpy, False);
      } else {
        XPutImage(dpy, win, gc, img, 0, 0, 0, 0, w, h);
        XFlush(dpy);
      }
      last_paint = t;
      frames++;
      if (frames == 1 || (frames % 600) == 0) {
        double dt = t - t0;
        fprintf(stderr, "ring_painter: %lu frames %.1f fps (serial %u)\n", frames, dt > 0 ? frames / dt : 0.0, serial);
      }
    }
    usleep(500);
  }
  return 0;
}
