/* What `less` and `more` ask of signals: whatever ends or stops them, the terminal gets its modes back first. */
typedef unsigned long word;
long syscall(long, ...);
struct pager_action { void (*call)(int); word flags; void (*back)(void); word mask; };
struct pager_poll { int fd; short want, came; };
__asm__(".text\n.type pager_return,@function\npager_return: mov $15, %eax\n syscall\n");
void pager_return(void);
static volatile int pager_bits, pager_tty = -1, pager_quits;
static unsigned pager_had[12], pager_raw[12];
static char pager_end[64], pager_begin[64];
static long pager_end_size, pager_begin_size;
/* Those that are noted instead: an interrupt, another size. They wait while nobody asks, so that none is missed. */
#define PAGER_NOTED (1UL << 1 | 1UL << 27)
static void pager_act(int sig, void (*call)(int), word flags) { struct pager_action act = { call, 0x04000000 | flags, pager_return, 0 }; syscall(13, (long)sig, &act, 0L, 8L); }
static void pager_restore(void) {
    if (pager_tty < 0) return;
    syscall(16, (long)pager_tty, 0x5402L, pager_had);
    /* After ^S the terminal takes nothing, and what is written waits for ever. This lets it go on. */
    syscall(16, (long)pager_tty, 0x540AL, 0L); syscall(16, (long)pager_tty, 0x540AL, 1L);
    if (pager_end_size) syscall(1, 1L, pager_end, pager_end_size);
}
static void pager_dies(int sig) {
    pager_restore();
    pager_act(sig, 0, 0);
    word all = 1UL << (sig - 1);
    syscall(14, 1L, &all, 0L, 8L);
    syscall(62, syscall(39), (long)sig);
}
static void pager_note(int sig) {
    /* `less -K` ends with 2 of its own, `more` as if nothing had caught it. */
    if (sig == 2 && pager_quits == 2) { pager_restore(); syscall(231, 2L); }
    if (sig == 2 && pager_quits) { pager_dies(2); return; }
    pager_bits |= sig == 2 ? 1 : 2;
}
static void pager_stops(int sig) {
    pager_restore();
    syscall(62, syscall(39), 19L);
    /* Here it goes on, after `fg`. */
    if (pager_tty >= 0) { syscall(16, (long)pager_tty, 0x5402L, pager_raw); if (pager_begin_size) syscall(1, 1L, pager_begin, pager_begin_size); }
    pager_bits |= 2; (void)sig;
}
/* Takes the terminal: `had` and `raw` are its modes before and from now on, `begin` and `end` what to send it at the start and at the end. */
void pager_take(int tty, const unsigned *had, const unsigned *raw, const char *begin, long nb, const char *end, long ne, int quits) {
    static const unsigned char dies[] = { 1, 4, 6, 7, 8, 11, 13, 14, 15, 24 };
    for (int i = 0; i < 12; i++) { pager_had[i] = had[i]; pager_raw[i] = raw[i]; }
    if (nb > 64) nb = 64;
    if (ne > 64) ne = 64;
    for (long i = 0; i < nb; i++) pager_begin[i] = begin[i];
    for (long i = 0; i < ne; i++) pager_end[i] = end[i];
    pager_begin_size = nb; pager_end_size = ne; pager_quits = quits; pager_tty = tty;
    for (unsigned i = 0; i < sizeof dies; i++) pager_act(dies[i], pager_dies, 0);
    pager_act(2, pager_note, 0); pager_act(28, pager_note, 0); pager_act(20, pager_stops, 0);
    pager_act(3, (void (*)(int))1, 0);
    word noted = PAGER_NOTED;
    syscall(14, 0L, &noted, 0L, 8L);
    syscall(16, (long)tty, 0x5402L, raw);
    if (nb) syscall(1, 1L, pager_begin, nb);
}
void pager_leave(void) { pager_restore(); pager_tty = -1; }
void pager_quit_on_int(int quits) { pager_quits = quits; }
/* What came since the last time: 1 for an interrupt, 2 for a screen that has to be drawn again. */
int pager_came(void) {
    struct { long s, n; } none = { 0, 0 };
    static const word open_mask;
    syscall(271, 0L, 0L, &none, &open_mask, 8L);
    const int b = pager_bits; pager_bits = 0; return b;
}
/* Waits up to `ms`, or for ever below 0, for one of two files. Answers 1 and 2 for those that have something, 4 if a signal came. */
int pager_wait(int a, int b, long ms) {
    struct pager_poll p[2] = { { a, 1, 0 }, { b, 1, 0 } };
    struct { long s, n; } t = { ms / 1000, ms % 1000 * 1000000 };
    static const word open_mask;
    if (pager_bits) return 4;
    const long n = syscall(271, p, 2L, ms < 0 ? 0L : &t, &open_mask, 8L);
    if (pager_bits) return 4;
    return n <= 0 ? 0 : (p[0].came ? 1 : 0) | (p[1].came ? 2 : 0);
}
