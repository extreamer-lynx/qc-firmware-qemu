/* Additional, local-only input for the CorOS 3.1.0 Qt4 XML parser.
 * Keep the normal import intact. Never replace an existing catalog. */
extern void *fopen(const char *,const char *);
extern size_t fread(void *,size_t,size_t,void *);
extern int fclose(void *);
extern int ferror(void *);
static void *catalog_file;
static unsigned local_amp, local_cab;

__attribute__((naked,noinline)) static void parse_original(void **,void *)
{
    __asm__ volatile("push {r4-r10,fp,lr}\n vpush {d8-d9}\n movw ip, #0xe48c\n movt ip, #0x40\n bx ip");
}

static void import_catalog(void **input,void *repo)
{
    parse_original(input,repo);
    if (!catalog_file) return;
    void *file=catalog_file;
    catalog_file=NULL;
    if (!repo || ((uint32_t *)repo)[2]) {
        fclose(file);
        fputs("[qc-catalog] skipped: repository unavailable or populated\n",stderr);
        return;
    }
    static char xml[2097153];
    size_t n=fread(xml,1,sizeof xml,file);
    int failed=ferror(file);
    fclose(file);
    if (failed || !n || n==sizeof xml) {
        fputs("[qc-catalog] invalid local file size or read failure\n",stderr);
        return;
    }
    /* Keep one Qt byte array for the lifetime of ZenUI. */
    static void *array;
    ((void (*)(void **,const char *,int))0x30294)(&array,xml,n);
    fprintf(stderr,"[qc-catalog] parsing local XML bytes=%u\n",(unsigned)n);
    parse_original(&array,repo);
    const unsigned *(*find)(void *,unsigned)=(void *)0x468f74;
    local_amp=*find(repo,14000);
    local_cab=*find(repo,12006);
    fprintf(stderr,"[qc-catalog] lookup 14000=%u 12006=%u\n",local_amp,local_cab);
}

/* Register control-only virtual modules in the compiler's capability map. */
__attribute__((naked,noinline)) static void discover_original(void *)
{
    __asm__ volatile("push {r4-r10,fp,lr}\n add fp,sp,#32\n movw ip,#0x2e24\n movt ip,#0x71\n bx ip");
}
static void discover_virtual(void *context)
{
    discover_original(context);
    if (local_amp!=14000 || local_cab!=12006) return;
    __atomic_store_n(&virtual_models,1,__ATOMIC_RELEASE);
    unsigned char *(*entry)(void *, const unsigned *)=(void *)0x714c54;
    int (*contains)(void *, unsigned)=(void *)0x70b4e0;
    /* The stock graph builder resolves the cab clone to base 12000. */
    const unsigned ids[]={14000,12000};
    for(unsigned i=0;i<sizeof ids/sizeof ids[0];i++) {
        unsigned id=ids[i];
        int previous=contains(context,id);
        if(!previous) {
            /* Identical empty names are deduplicated by the placement pass.
             * Use separate virtual identities in the native module-name map. */
            void *(*name_entry)(void *, const unsigned *)=(void *)0x716464;
            void *(*assign)(void *,const char *,unsigned)=(void *)0x3180c;
            void *name=name_entry((char *)context+7092,&id);
            assign(name,id==14000 ? "sim-amp" : "sim-cab",7);
            *entry((char *)context+388,&id)=1;
        }
        fprintf(stderr,"[qc-sharc] registry id=%u before=%d after=%d\n",id,previous,contains(context,id));
    }
}

/* The virtual core already implements these modules as parameter banks.
 * Its handle is the base model ID. The stock sender still builds every
 * start record, including the slot and the preset's own auxiliary word. */
__attribute__((naked,noinline)) static unsigned load_original(void *,unsigned,unsigned,unsigned)
{
    __asm__ volatile("push {r4-r10,fp,lr}\n add fp,sp,#32\n movw ip,#0xa7a8\n movt ip,#0x70\n bx ip");
}
static unsigned load_virtual(void *ctx,unsigned core,unsigned index,unsigned id)
{
    if (__atomic_load_n(&virtual_models,__ATOMIC_ACQUIRE) && core<sharc_cores &&
        index<max_slots && (id==14000 || id==12000 || id==12006)) {
        /* The program list retains the clone ID even when layout uses the base. */
        unsigned handle=id==12006 ? 12000 : id;
        fprintf(stderr,"[qc-sharc] load core=%u index=%u source=%u handle=%u\n",core,index,id,handle);
        return handle;
    }
    return load_original(ctx,core,index,id);
}
