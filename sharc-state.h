/* Control-only SHARC model. Only real outbound ZenUI messages update slots. */
enum { sharc_cores = 4, sharc_params = 256 };
struct sharc_slot {
    unsigned model;
    unsigned bits[sharc_params];
    unsigned char format[sharc_params];
};
static struct sharc_slot sharc[sharc_cores][max_slots];
static unsigned char sharc_lock;
static int virtual_models;

static unsigned sharc_u32(const uint8_t *p)
{
    return p[0] | p[1]<<8 | p[2]<<16 | (unsigned)p[3]<<24;
}

static void sharc_parameter(unsigned core, unsigned slot, unsigned index,
                            unsigned bits, unsigned op)
{
    if (slot >= max_slots || index >= sharc_params) return;
    struct sharc_slot *s = &sharc[core][slot];
    if (!s->model) return;
    s->bits[index] = bits;
    s->format[index] = op == 3 ? 3 : 2;
    if (s->model != 14000 && s->model != 12000) return;
    if (op == 3)
        fprintf(stderr,"[qc-sharc] core=%u slot=%u model=%u op=03 param=%u int=%d\n",
                core,slot,s->model,index,(int32_t)bits);
    else {
        float value;
        __builtin_memcpy(&value,&bits,4);
        fprintf(stderr,"[qc-sharc] core=%u slot=%u model=%u op=%02x param=%u float=%.7g\n",
                core,slot,s->model,op,index,(double)value);
    }
}

/* Validate the entire message before changing a slot. */
static void sharc_accept(unsigned core, const uint8_t *p, unsigned size)
{
    if (!__atomic_load_n(&virtual_models,__ATOMIC_ACQUIRE) || core >= sharc_cores || size < 16 || p[1] != core ||
        sharc_u32(p+8) != size) return;
    unsigned op=p[0], count=sharc_u32(p+12);
    if (op==0x1c || op==0x1d) {
        if ((size-16)%12 || (size-16)/12 != count) return;
    } else if ((op!=2 && op!=3) || size != 20) return;

    while (__atomic_test_and_set(&sharc_lock,__ATOMIC_ACQUIRE)) {}
    if (op==2 || op==3)
        sharc_parameter(core,p[2],sharc_u32(p+4),sharc_u32(p+16),op);
    else for (unsigned i=0; i<count; ++i) {
        const uint8_t *r=p+16+12*i;
        unsigned a=sharc_u32(r), b=sharc_u32(r+4);
        if (op==0x1d) {
            sharc_parameter(core,a,b,sharc_u32(r+8),op);
            continue;
        }
        unsigned slot=b & 0xffff;
        if (slot >= max_slots) continue;
        struct sharc_slot *s=&sharc[core][slot];
        __builtin_memset(s,0,sizeof *s);
        s->model=a;
        fprintf(stderr,"[qc-sharc] core=%u slot=%u model=%u op=1c started\n",core,slot,a);
    }
    __atomic_clear(&sharc_lock,__ATOMIC_RELEASE);
}
