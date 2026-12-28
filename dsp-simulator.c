/* Userspace DSP transport for the CorOS 3.1.0 QEMU guest. */
#include <stddef.h>
#include <stdint.h>

extern int unsetenv(const char *);
extern int mprotect(void *, size_t, int);
extern void exit(int);
extern int puts(const char *);
extern int fputs(const char *, void *);
extern int fprintf(void *, const char *, ...);
extern void *stderr;

enum {
    core_count = 5,
    request_header_size = 16,
    request_max_size = 2048,
    dsp_send_address = 0x72d444,
    shared_send_address = 0x467854,
    soc1_ready_address = 0x735410,
    uio_receiver_start_address = 0x739004,
    runlist_ready_flags = 0xcfd758,
    soc1_response_address = 0x72e5e0,
    bulk_start_request = 0x1c,
    bulk_start_response = 0x0c,
    max_slots = 30,
    bulk_start_record_size = 12
};

/* Native SOC1 response header followed by core, started and failed bitmaps. */
struct bulk_start_reply {
    uint32_t type;
    uint32_t length;
    uint32_t core;
    uint32_t started;
    uint32_t failed;
};

#if defined(QC_UIO) && !defined(QC_NATIVE_DISCOVERY)
#define QC_NATIVE_DISCOVERY
#define QC_STARTUP_REPLIES
#endif
#ifdef QC_UIO
#include "peripherals.c"
#include "sharc-state.h"
/* One pending bitmap per core, consumed by ZenUI's native RX thread. */
static uint32_t pending[4];
static struct bulk_start_reply rx[4];
#ifdef QC_STARTUP_REPLIES
/* SOC1 dispatch consumes bytes [8,length). A single zero is a transport
 * probe only. It does not represent a real SHARC catalog. */
static struct { uint32_t type, length; uint8_t payload; } startup[2] = {
    {0x21,9,0}, {0x22,9,0}
};
static unsigned boot_state[2];
static void startup_request(unsigned type)
{
    if (type != 0x4b && type != 0x4c) return;
    unsigned line = type - 0x4b, expected = 0;
    if (__atomic_compare_exchange_n(boot_state+line,&expected,1,0,
                                    __ATOMIC_RELEASE,__ATOMIC_RELAXED)) {
        fprintf(stderr,"[qc-boot] tx=%02x scheduling rx=%02x\n",type,startup[line].type);
        irq_raise(line);
    }
}
#endif
static int queue_peek(void *shared, unsigned core, void **data, unsigned *token)
{
    (void)shared;
    if (core >= 4) return 0;
#ifdef QC_STARTUP_REPLIES
    unsigned expected = 1;
    if (core < 2 && __atomic_compare_exchange_n(boot_state+core,&expected,2,0,
                                               __ATOMIC_ACQ_REL,__ATOMIC_RELAXED)) {
        *token = 0;
        *data = startup+core;
        fprintf(stderr,"[qc-boot] queue=%u rx=%02x length=%u\n",core,
                startup[core].type,startup[core].length);
        return startup[core].length;
    }
#endif
    unsigned mask = __atomic_exchange_n(pending+core,0,__ATOMIC_ACQ_REL);
    if (!mask) return 0;
    rx[core] = (struct bulk_start_reply){bulk_start_response,sizeof rx[core],core,mask,0};
    *token=0;
    *data=rx+core;
    fprintf(stderr,"[qc-uio] native receiver core=%u mask=%x\n",core,mask);
    return sizeof rx[core];
}
static void queue_release(void *shared, unsigned core, unsigned token)
{
    (void)shared; (void)core; (void)token;
}
#endif

static void acknowledge_modules(void *context, unsigned core,
                                const uint8_t *data, unsigned size)
{
    unsigned bytes = size - request_header_size;
    if (core >= 4 || bytes % bulk_start_record_size)
        return;
    struct bulk_start_reply reply = {
        .type = bulk_start_response,
        .length = sizeof reply,
        .core = core,
    };
    for (unsigned offset = request_header_size; offset < size;
         offset += bulk_start_record_size) {
        /* Each outgoing record stores its slot in the low half of word 2. */
        unsigned slot = data[offset + 4] | (unsigned)data[offset + 5] << 8;
        if (slot < max_slots)
            reply.started |= UINT32_C(1) << slot;
    }
    if (reply.started) {
#ifdef QC_UIO
        (void)context;
        __atomic_fetch_or(pending+core,reply.started,__ATOMIC_RELEASE);
        irq_raise(core==1 ? 1 : 0);
#else
        void (*receive)(void *, const void *) = (void *)soc1_response_address;
        receive(context, &reply);
#endif
        fprintf(stderr, "[qc-dsp] module start reply core=%u slots=%08x\n",
                core, (unsigned)reply.started);
    }
}

static int acknowledge_transport(unsigned core, const uint8_t *data, int size)
{
    if (core >= core_count || !data || size < request_header_size ||
        size > request_max_size)
        return 0;

    unsigned type = data[0];
#ifdef QC_UIO
    sharc_accept(core,data,(unsigned)size);
#endif
#ifdef QC_TRACE_PRESET
    /* Log the slot and parameter traffic before synchronous replies. */
    if (type == 0x1c || type == 0x1d || type == 2 || type == 3) {
        static unsigned counts[256];
        if (__atomic_fetch_add(&counts[type], 1, __ATOMIC_RELAXED) < 160) {
            char hex[4097];
            const char digits[] = "0123456789abcdef";
            for (int i = 0; i < size; ++i) {
                hex[2*i] = digits[data[i] >> 4];
                hex[2*i+1] = digits[data[i] & 15];
            }
            hex[2*size] = 0;
            fprintf(stderr, "[qc-tx] core=%u bytes=%d data=%s\n", core, size, hex);
        }
    } else {
        static unsigned seen[256];
        if (__atomic_fetch_add(&seen[type], 1, __ATOMIC_RELAXED) < 4)
            fprintf(stderr, "[qc-op] core=%u type=%02x len=%d\n", core, type, size);
    }
#endif
    if (type == 0x02 || type == 0x03 || type == 0x12 ||
        type == 0x43 || type == 0x4b || type == 0x4c) {
        fprintf(stderr, "[qc-dsp] core=%u type=%02x len=%d\n", core, type, size);
    }

#ifdef QC_STARTUP_REPLIES
    if (core == 0 && size == 16) startup_request(type);
#endif
    if (type == 0x43 && data[1] < 4)
        __atomic_store_n((uint8_t *)(runlist_ready_flags + 4u * data[1]),
                         1, __ATOMIC_RELEASE);
    return 1;
}

static int simulate_send(void *context, unsigned core, const uint8_t *data,
                         int size)
{
    if (!acknowledge_transport(core, data, size))
        return 0;
    if (data[0] == bulk_start_request)
        acknowledge_modules(context, core, data, (unsigned)size);
    return 1;
}

static int simulate_shared_send(void *shared, unsigned core, const uint8_t *data,
                                int size)
{
    (void)shared;
    return acknowledge_transport(core, data, size);
}

static unsigned report_ready(void)
{
    return 1;
}

#ifndef QC_UIO
static void skip_uio_receiver(void)
{
}
#endif

#ifndef QC_NATIVE_DISCOVERY
/* The virtual DSP has no downloadable model catalog. Return two empty
 * vectors from the discovery routine using its original return path. */
static void install_empty_catalog_result(void)
{
    uint32_t *code = (uint32_t *)0x707558;
    void *page = (void *)0x707000;
    if (code[0] != 0xe3025710 || code[1] != 0xe1580006 ||
        mprotect(page, 4096, 7)) {
        fputs("[qc-dsp] cannot configure empty DSP catalog\n", stderr);
        exit(125);
    }
    code[0] = 0xe3a05000; /* mov r5, #0 */
    code[1] = 0xea00000a; /* b 0x70758c */
    __builtin___clear_cache((char *)code, (char *)(code + 2));
    if (mprotect(page, 4096, 5))
        exit(125);
}

#endif

#ifdef QC_UIO
#include "local-catalog.h"
#endif

struct hook {
    uintptr_t entry;
    uint32_t expected[2];
    uintptr_t replacement;
};

static void fail_install(uintptr_t address)
{
    fprintf(stderr, "[qc-dsp] cannot install hook at %08x\n", (unsigned)address);
    exit(125);
}

__attribute__((constructor))
static void install_simulator(void)
{
    /* Only ZenUI owns these ARM addresses. Do not inject into Qt child processes. */
    unsetenv("LD_PRELOAD");
#ifdef QC_UIO
    catalog_file=fopen("/tmp/qc-catalog.xml","rb");
#endif
    const struct hook hooks[] = {
#ifdef QC_UIO
        {0x40e484, {0xe92d4ff0,0xed2d8b04}, catalog_file ? (uintptr_t)import_catalog : 0},
        {0x712e1c, {0xe92d4ff0,0xe28db020}, catalog_file ? (uintptr_t)discover_virtual : 0},
        {0x70a7a0, {0xe92d4ff0,0xe28db020}, catalog_file ? (uintptr_t)load_virtual : 0},
#endif
        {dsp_send_address, {0xe92d48f0, 0xe28db014}, (uintptr_t)simulate_send},
        {shared_send_address, {0xe92d4ff0, 0xed2d8b02}, (uintptr_t)simulate_shared_send},
        {soc1_ready_address, {0xe52db004, 0xe28db000}, (uintptr_t)report_ready},
#ifdef QC_UIO
        {0x468b1c, {0xe92d4830,0xe28db00c}, (uintptr_t)queue_peek},
        {0x468d68, {0xe52db004,0xe28db000}, (uintptr_t)queue_release},
#else
        {uio_receiver_start_address, {0xe92d48f0, 0xe28db014},
         (uintptr_t)skip_uio_receiver},
#endif
    };
    for (unsigned i = 0; i < sizeof hooks / sizeof hooks[0]; ++i) {
        const struct hook *hook = &hooks[i];
        if (!hook->replacement) continue;
        uint32_t *code = (uint32_t *)hook->entry;
        if (code[0] != hook->expected[0] || code[1] != hook->expected[1])
            fail_install(hook->entry);
    }
    for (unsigned i = 0; i < sizeof hooks / sizeof hooks[0]; ++i) {
        const struct hook *hook = &hooks[i];
        if (!hook->replacement) continue;
        uint32_t *code = (uint32_t *)hook->entry;
        void *page = (void *)(hook->entry & ~4095u);
        if (mprotect(page, 4096, 7))
            fail_install(hook->entry);
        code[0] = 0xe51ff004; /* ldr pc, [pc, #-4] */
        code[1] = hook->replacement;
        __builtin___clear_cache((char *)code, (char *)(code + 2));
        if (mprotect(page, 4096, 5))
            fail_install(hook->entry);
    }
#ifndef QC_NATIVE_DISCOVERY
    install_empty_catalog_result();
#else
    puts("[qc-uio] using native DSP discovery");
#endif
    puts("[qc-dsp] installed simulated ARM transport");
}
