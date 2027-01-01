/* Signals that `dd` answers between two blocks: USR1 asks how far it is, INT ends it with a word about that. */
typedef unsigned long word;
long syscall(long, ...);
static volatile int dd_came;
struct dd_action { void (*call)(int); word flags; void (*back)(void); word mask; };
__asm__(".text\n.type dd_return,@function\ndd_return: mov $15, %eax\n syscall\n");
void dd_return(void);
static void dd_note(int sig) { if (dd_came != 2) dd_came = sig; }
void dd_signals(void) {
    /* Without SA_RESTART, so that a read which waits comes back. */
    struct dd_action act = { dd_note, 0x04000000, dd_return, 0 }, had;
    syscall(13, 10, &act, 0L, 8L);
    if (!syscall(13, 2, 0L, &had, 8L) && had.call != (void (*)(int))1) syscall(13, 2, &act, 0L, 8L);
}
int dd_signal(void) { const int sig = dd_came; dd_came = 0; return sig; }
void dd_end(void) { struct dd_action act = { 0, 0, 0, 0 }; syscall(13, 2, &act, 0L, 8L); }
/* `xargs -P`: USR1 lets one more run at a time, USR2 one less, but never none. */
static volatile int xargs_most;
static void xargs_note(int sig) { if (sig == 10) { if (xargs_most < 0x7fffffff) xargs_most++; } else if (xargs_most > 1) xargs_most--; }
void xargs_signals(int most) {
    /* With SA_RESTART, for reading goes on as if nothing had been. */
    struct dd_action act = { xargs_note, 0x14000000, dd_return, 1UL << 9 | 1UL << 11 };
    xargs_most = most;
    syscall(13, 10L, &act, 0L, 8L); syscall(13, 12L, &act, 0L, 8L);
}
int xargs_limit(void) { return xargs_most; }
/* The signals that end a program, for one that has files to remove before. */
void signals_hear(void) {
    static const unsigned char all[4] = { 1, 2, 3, 15 };
    struct dd_action act = { dd_note, 0x04000000, dd_return, 0 }, had;
    dd_came = 0;
    for (int k = 0; k < 4; k++) if (!syscall(13, (long)all[k], 0L, &had, 8L) && had.call != (void (*)(int))1) syscall(13, (long)all[k], &act, 0L, 8L);
}
