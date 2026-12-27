/* Quad Cortex application-side peripheral interfaces for an offline QEMU guest. */
#include <stdarg.h>
#include <stddef.h>
#include <stdint.h>

extern void *dlsym(void *, const char *);
extern int strcmp(const char *, const char *);
extern int strncmp(const char *, const char *, size_t);
extern void *memset(void *, int, size_t);
extern int *__errno_location(void);
extern long syscall(long, ...);
extern int posix_openpt(int);
extern int grantpt(int);
extern int unlockpt(int);
extern int ptsname_r(int, char *, size_t);
extern int puts(const char *);

enum {
    display = 1, touchinfo, jack, encoder, midi, uio0, uio1, uio2,
    open_create = 0x40, open_tmpfile = 0x404000,
    open_nonblock = 0x800, open_readwrite = 2, open_noctty = 0x100,
    open_cloexec = 0x80000,
    arm_close = 6, arm_write = 4, arm_ioctl = 54,
    bad_address = 14, not_tty = 25, too_many_files = 24
};
static unsigned char descriptors[1024];
static uint32_t jack_registers[34];
static uint32_t brightness = 100;
static int master = -1;

static unsigned descriptor_kind(int fd)
{
    return fd >= 0 && (unsigned)fd < sizeof descriptors
        ? __atomic_load_n(descriptors + fd, __ATOMIC_RELAXED) : 0;
}

#ifdef QC_UIO
extern int fprintf(void *,const char *,...);
extern void *stderr;
#include "uio-sim.h"
#endif

static unsigned kind_for_path(const char *path)
{
    if (!path) return 0;
#ifdef QC_UIO
    if (!strcmp(path,"/dev/uio0")) return uio0;
    if (!strcmp(path,"/dev/uio1")) return uio1;
    if (!strcmp(path,"/dev/uio2")) return uio2;
#endif
    if (!strcmp(path, "/dev/zendisplay/fd") || !strcmp(path, "/dev/zendisplay-dev"))
        return display;
    if (!strcmp(path, "/dev/touchinfo")) return touchinfo;
    if (!strncmp(path, "/dev/zjack/soundcard", 20)) return jack;
    if (!strncmp(path, "/dev/zencoder/", 14)) return encoder;
    if (!strcmp(path, "/dev/ttySC1")) return midi;
    return 0;
}

static int open_device(const char *symbol, const char *path, int flags, unsigned mode)
{
    int (*real_open)(const char *, int, ...) = dlsym((void *)-1, symbol);
    unsigned kind = kind_for_path(path);
    if (!kind) return real_open(path, flags, mode);
    int fd;
    if (kind == midi) {
        if (master < 0) {
            int candidate = posix_openpt(open_readwrite | open_noctty | open_cloexec);
            if (candidate < 0) return -1;
            if (grantpt(candidate) || unlockpt(candidate)) {
                int saved_errno = *__errno_location();
                syscall(arm_close, candidate);
                *__errno_location() = saved_errno;
                return -1;
            }
            master = candidate;
        }
        char slave[64];
        int error = ptsname_r(master, slave, sizeof slave);
        if (error) { *__errno_location() = error; return -1; }
        fd = real_open(slave, flags | open_noctty);
    } else {
        /* The guest creates FIFO nodes. Read ends stay idle until a producer
         * writes an event, so Qt's poll/select never spins at EOF. */
        fd = real_open(path, open_readwrite | open_nonblock | open_cloexec);
    }
    if (fd < 0) return -1;
    if ((unsigned)fd >= sizeof descriptors) {
        syscall(arm_close, fd);
        *__errno_location() = too_many_files;
        return -1;
    }
    __atomic_store_n(descriptors + fd, kind, __ATOMIC_RELAXED);
#ifdef QC_UIO
    if (kind >= uio0 && kind <= uio2) {
        __atomic_store_n(irq_fds+(kind-uio0),fd,__ATOMIC_RELEASE);
        fprintf(stderr,"[qc-uio] open %s fd=%d\n",path,fd);
    }
#endif
    return fd;
}

#define WRAP_OPEN(name) \
    int name(const char *path, int flags, ...) { \
        unsigned mode = 0; \
        if ((flags & open_create) || (flags & open_tmpfile) == open_tmpfile) { \
            va_list args; va_start(args, flags); mode = va_arg(args, unsigned); va_end(args); \
        } \
        return open_device(#name, path, flags, mode); \
    }
WRAP_OPEN(open)
WRAP_OPEN(open64)

int close(int fd)
{
#ifdef QC_UIO
    unsigned kind=descriptor_kind(fd);
    if (kind>=uio0 && kind<=uio2) {
        __atomic_store_n(irq_fds+(kind-uio0),-1,__ATOMIC_RELEASE);
        __atomic_store_n(irq_armed+(kind-uio0),0,__ATOMIC_RELEASE);
    }
#endif
    if (descriptor_kind(fd))
        __atomic_store_n(descriptors + fd, 0, __ATOMIC_RELAXED);
    return syscall(arm_close, fd);
}

long write(int fd, const void *data, size_t size)
{
#ifdef QC_UIO
    unsigned kind=descriptor_kind(fd);
    if (kind>=uio0 && kind<=uio2) return irq_control(kind-uio0,data,size);
#endif
    if (descriptor_kind(fd) == midi) return (long)size;
    return syscall(arm_write, fd, data, size);
}

static int jack_request(unsigned request, uint32_t *value)
{
    /* Linux zenjack_fops_ioctl maps these command numbers to MCU registers.
     * Writing a setting updates the same storage its getter reads. */
    static const unsigned char setters[] = {
        5, 11, 9, 6, 12, 10, 13, 14, 15, 7, 8, 20, 21, 22, 23, 24, 25, 16
    };
    static const unsigned char getters[] = {
        11, 9, 6, 12, 10, 13, 14, 15, 7, 8, 20, 21, 22, 23, 24, 25, 16
    };
    if (request == 0x4010e024) {
        if (!value) return -bad_address;
        memset(value, 0, 16);  /* No cables inserted, no pending input events. */
        return 0;
    }
    if ((request & 0xffffff00u) != 0x4004e000u) return -not_tty;
    if (!value) return -bad_address;
    unsigned command = request & 255u;
    if (command < sizeof setters) {
        __atomic_store_n(jack_registers + setters[command], *value, __ATOMIC_RELAXED);
        return 0;
    }
    if (command >= 0x13 && command <= 0x23) {
        *value = __atomic_load_n(jack_registers + getters[command - 0x13], __ATOMIC_RELAXED);
        return 0;
    }
    switch (command) {
    case 0x26: *value = 0xd11a; return 0;
    case 0x27: *value = 0xb113; return 0;
    case 0x29: return 0;
    default: return -not_tty;
    }
}

/* The third AAPCS argument is passed through unchanged for other devices,
 * including argument-free requests whose kernel handler ignores it. */
int ioctl(int fd, unsigned request, uintptr_t arg)
{
    uint32_t *value = (uint32_t *)arg;
    int result = -not_tty;
    switch (descriptor_kind(fd)) {
    case jack:
        result = jack_request(request, value);
        break;
    case encoder:
        switch (request) {
        case 0x4004e102:
            if (!value) break;
            *value = 122; /* ZenUI scales (raw - 2) / 240. */
            {
                int state = syscall(5, "/tmp/qc-volume", open_cloexec, 0);
                if (state >= 0) {
                    uint32_t raw;
                    if (syscall(3, state, &raw, sizeof raw) == 4 && raw <= 242)
                        *value = raw;
                    syscall(arm_close, state);
                }
            }
            return 0;
        case 0x4004e103: if (value) { *value = 0xd10e; return 0; } break;
        case 0x4004e105: if (value) { *value = 0xb103; return 0; } break;
        case 0x4004e101: case 0x4001e101: case 0x4004e106: case 0x4004e107:
            return 0; /* Virtual encoder LEDs and tempo timer. */
        }
        break;
    case display:
        if ((request >= 0xe203 && request <= 0xe205) || request == 0xe207)
            return 0;
        if (request == 0x4004e206 && value) {
            __atomic_store_n(&brightness, *value, __ATOMIC_RELAXED);
            return 0;
        }
        break;
    case touchinfo:
        if (request == 0x80046162 && value) { *value = 0; return 0; }
        break;
    default: return syscall(arm_ioctl, fd, request, arg);
    }
    if (result >= 0) return result;
    *__errno_location() = -result;
    return -1;
}

__attribute__((constructor))
static void announce(void) { puts("[qc-peripherals] local display, jack, encoder and MIDI interfaces enabled"); }
