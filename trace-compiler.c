/* Read-only QEMU 11 TCG probe for the single-vCPU CorOS 3.1.0 guest.
 * Logs discovery lengths, model IDs and graph construction only. No guest code or data writes. */
#include <qemu-plugin.h>
#include <stdio.h>
#include <string.h>

QEMU_PLUGIN_EXPORT int qemu_plugin_version = QEMU_PLUGIN_VERSION;
static struct qemu_plugin_register *regs[16];
static GByteArray *buf;

static void init(qemu_plugin_id_t id, unsigned cpu)
{
    GArray *a = qemu_plugin_get_registers();
    buf = g_byte_array_new();
    for (unsigned i = 0; i < a->len; i++) {
        qemu_plugin_reg_descriptor d = g_array_index(a, qemu_plugin_reg_descriptor, i);
        unsigned r;
        char extra;
        if (sscanf(d.name, "r%u%c", &r, &extra) == 1 && r < 16) regs[r] = d.handle;
        if (!strcmp(d.name, "lr")) regs[14] = d.handle;
    }
    g_array_free(a, TRUE);
}

static unsigned reg(unsigned n)
{
    unsigned v;
    g_byte_array_set_size(buf, 0);
    if (!regs[n] || !qemu_plugin_read_register(regs[n], buf) || buf->len != 4)
        return UINT32_MAX;
    memcpy(&v, buf->data, 4);
    return GUINT32_FROM_LE(v);
}

static unsigned word(unsigned addr)
{
    unsigned v;
    g_byte_array_set_size(buf, 0);
    if (!qemu_plugin_read_memory_vaddr(addr, buf, 4)) return UINT32_MAX;
    memcpy(&v, buf->data, 4);
    return GUINT32_FROM_LE(v);
}

static void probe(unsigned cpu, void *opaque)
{
    uintptr_t pc = (uintptr_t)opaque;
    switch (pc) {
    case 0x70758c:
        /* r6..r8 and r4..r5 are begin/end pairs, before copying. */
        fprintf(stderr, "[compile] discovery bytes core1=%u core2=%u\n",
                reg(8)-reg(6), reg(5)-reg(4));
        break;
    case 0x55e580:
        if (reg(1)) fprintf(stderr, "[compile] lookup id=%u\n", reg(1));
        break;
    case 0x55e588:
        fprintf(stderr, "[compile] descriptor id=%u\n", reg(1));
        break;
    case 0x55eb00:
        fprintf(stderr, "[compile] missing id=%u set=%u\n", word(reg(11)-300), reg(1));
        break;
    case 0x48ed54:
    case 0x48e668:
        fprintf(stderr, "[compile] entry=%lx return_pc=%x\n", (unsigned long)pc, reg(14));
        break;
    case 0x40544c:
        fprintf(stderr, "[compile] row=%u col=%u id=%u\n", reg(6)/12, reg(4), reg(5));
        break;
    case 0x4052a4:
        fprintf(stderr, "[compile] graph lookup id=%u found=%u\n", reg(5), reg(0));
        break;
    case 0x710044:
        fprintf(stderr, "[compile] route core=1 slot=%u caller=%x\n", word(reg(1)+1376), reg(14)-4);
        break;
    case 0x48ee54:
        fprintf(stderr, "[compile] layout result=%u\n", reg(4));
        break;
    case 0x48ee58:
        fprintf(stderr, "[compile] layout will not fit\n");
        break;
    }
}

static void translate(qemu_plugin_id_t id, struct qemu_plugin_tb *tb)
{
    static const struct { uintptr_t pc; uint32_t op; } targets[] = {
        {0x70758c, 0xe3a03000},
        {0x55e580, 0xebfc2a7b},
        {0x55e588, 0xe3510000},
        {0x55eb00, 0xebf49afd},
        {0x48ed54, 0xe92d4ff0},
        {0x48e668, 0xe92d4ff0},
        {0x40544c, 0xe5973000},
        {0x4052a4, 0xe3500000},
        {0x710044, 0xe92d4ff0},
        {0x48ee54, 0x9a000012},
        {0x48ee58, 0xe30c09c4},
    };
    uint64_t start = qemu_plugin_tb_vaddr(tb);
    if (start < 0x400000 || start > 0x711000) return;
    for (size_t i = 0; i < qemu_plugin_tb_n_insns(tb); i++) {
        struct qemu_plugin_insn *ins = qemu_plugin_tb_get_insn(tb, i);
        uintptr_t pc = qemu_plugin_insn_vaddr(ins);
        for (size_t j = 0; j < G_N_ELEMENTS(targets); j++)
            if (pc == targets[j].pc) {
                uint32_t op;
                if (qemu_plugin_insn_data(ins, &op, sizeof op) != 4 ||
                    GUINT32_FROM_LE(op) != targets[j].op) continue;
                qemu_plugin_register_vcpu_insn_exec_cb(ins, probe,
                    QEMU_PLUGIN_CB_R_REGS, (void *)pc);
            }
    }
}

QEMU_PLUGIN_EXPORT int qemu_plugin_install(qemu_plugin_id_t id,
        const qemu_info_t *info, int argc, char **argv)
{
    if (!info->system_emulation || info->system.smp_vcpus != 1 ||
        strcmp(info->target_name, "arm")) return -1;
    qemu_plugin_register_vcpu_init_cb(id, init);
    qemu_plugin_register_vcpu_tb_trans_cb(id, translate);
    return 0;
}
