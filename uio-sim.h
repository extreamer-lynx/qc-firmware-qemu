/* Include only in the optional ZenUI UIO build. Each IRQ line has a
 * 32-bit cumulative event counter. Control writes must not echo as IRQs. */
static int irq_fds[3] = {-1,-1,-1};
static uint32_t irq_seq[3], irq_armed[3];
static void irq_raise(unsigned n)
{
    int fd = __atomic_load_n(irq_fds+n, __ATOMIC_ACQUIRE);
    if (fd < 0 || !__atomic_exchange_n(irq_armed+n,0,__ATOMIC_ACQ_REL)) return;
    uint32_t seq = __atomic_add_fetch(irq_seq+n,1,__ATOMIC_RELAXED);
    if (syscall(arm_write,fd,&seq,4) != 4)
        fprintf(stderr,"[qc-uio] irq%u delivery failed\n",n);
}
static long irq_control(unsigned n,const void *data,size_t size)
{
    if (!data || size != 4) { *__errno_location() = 22; return -1; }
    uint32_t enabled;
    __builtin_memcpy(&enabled,data,4);
    __atomic_store_n(irq_armed+n,enabled != 0,__ATOMIC_RELEASE);
    if (enabled && !__atomic_load_n(irq_seq+n,__ATOMIC_RELAXED)) {
        fprintf(stderr,"[qc-uio] /dev/uio%u armed, startup test interrupt\n",n);
        irq_raise(n);
    }
    return 4;
}
long read(int fd,void *data,size_t size)
{
    long rc = syscall(3,fd,data,size);
    unsigned kind=descriptor_kind(fd);
    if (rc==4 && kind>=uio0 && kind<=uio2) {
        uint32_t seq;
        __builtin_memcpy(&seq,data,4);
        fprintf(stderr,"[qc-uio] ZenUI read uio%u count=%u\n",kind-uio0,(unsigned)seq);
    }
    return rc;
}
