/* The first code to run. The rest is compiled for x86-64-v3 or, with `./build.sh OUT x86-64`, for every such processor. This asks
 * whether the processor can do what it was compiled for, and says so if not. It must run on any of them and before the C
 * library is set up, so it calls nothing and makes its system calls itself.
 *
 * What it may read is on the stack as the kernel left it: the number of words, the words, a 0, the environment,
 * a 0, and pairs of a kind and a value (System V ABI for x86-64, "Initial Stack and Register State"). */

typedef unsigned long word;

/* Keeps every register that C may change, asks, and goes on as if nothing had been. */
__asm__(
    ".text\n.globl core_start\n.type core_start,@function\ncore_start:\n"
    " push %rax\n push %rcx\n push %rdx\n push %rsi\n push %rdi\n push %r8\n push %r9\n push %r10\n push %r11\n push %rbp\n"
    " lea 80(%rsp), %rdi\n"
    " mov %rsp, %rbp\n"
    " and $-16, %rsp\n"
    " call start_check\n"
    " mov %rbp, %rsp\n"
    " pop %rbp\n pop %r11\n pop %r10\n pop %r9\n pop %r8\n pop %rdi\n pop %rsi\n pop %rdx\n pop %rcx\n pop %rax\n"
    " jmp _start\n");

static long start_call(long number, long a, long b, long c) {
    long result;
    __asm__ volatile("syscall" : "=a"(result) : "a"(number), "D"(a), "S"(b), "d"(c) : "rcx", "r11", "memory");
    return result;
}

static long start_call4(long number, long a, long b, long c, long d) {
    long result;
    register long fourth __asm__("r10") = d;
    __asm__ volatile("syscall" : "=a"(result) : "a"(number), "D"(a), "S"(b), "d"(c), "r"(fourth) : "rcx", "r11", "memory");
    return result;
}

/* What was set for the signal before, and where to go on when it comes. */
struct start_action { void *call; word flags; void *back; word mask; };
static struct { word *stack; struct start_action had; } start_kept;

#ifndef BASELINE
static void start_restore(void) {
    start_call4(13, 4, (long)&start_kept.had, 0, 8); /* rt_sigaction, SIGILL */
}

__attribute__((noreturn)) static void start_end(const char *text, const char *why, int status);

static const char start_too_old[] = "bcore: this processor has no AVX2, FMA or BMI2. Build bcore with `./build.sh OUT x86-64` for it";

/* The processor doesn't know one of the instructions below. */
__attribute__((noreturn)) static void start_unknown(int signal) {
    (void)signal;
    start_restore();
    start_end(start_too_old, "", 126);
}

/* The same question by CPUID. */
static int start_asked(void) {
    unsigned a, b, c, d;
    __asm__ volatile("cpuid" : "=a"(a), "=b"(b), "=c"(c), "=d"(d) : "a"(1), "c"(0));
    /* SSSE3, FMA, SSE4.2, MOVBE, POPCNT, OSXSAVE, AVX, F16C */
    const unsigned first = 1u << 9 | 1u << 12 | 1u << 20 | 1u << 22 | 1u << 23 | 1u << 27 | 1u << 28 | 1u << 29;
    if ((c & first) != first) return 0;
    __asm__ volatile("xgetbv" : "=a"(a), "=d"(d) : "c"(0));
    if ((a & 6) != 6) return 0;
    __asm__ volatile("cpuid" : "=a"(a), "=b"(b), "=c"(c), "=d"(d) : "a"(7), "c"(0));
    if ((b & (1u << 3 | 1u << 5 | 1u << 8)) != (1u << 3 | 1u << 5 | 1u << 8)) return 0; /* BMI1, AVX2, BMI2 */
    __asm__ volatile("cpuid" : "=a"(a), "=b"(b), "=c"(c), "=d"(d) : "a"(0x80000001), "c"(0));
    return c >> 5 & 1; /* LZCNT */
}

/* Whether the processor has all of x86-64-v3, as the psABI lists it, and the system saves the wide registers. Asking
 * the processor by CPUID goes to the host on a virtual machine and takes longer than all else before `main`, so this
 * runs one instruction of each kind. What isn't there raises SIGILL. */
static int start_able(void) {
    word blocked = 0;
    const struct start_action mine = {(void *)start_unknown, 0x44000000, (void *)start_unknown, 0}; /* SA_NODEFER, SA_RESTORER */
    /* Where the signal is blocked it couldn't be caught, and one that waits already has to stay where it is. */
    start_call4(14, 0, 0, (long)&blocked, 8); /* rt_sigprocmask, only asks */
    if (blocked & 1 << 3) return start_asked();
    if (start_call4(13, 4, (long)&mine, (long)&start_kept.had, 8)) return start_asked();
    word a, zeros;
    /* SSSE3, AVX2 and FMA with the wide registers, F16C, SSE4.2, POPCNT, MOVBE, BMI1, BMI2 */
    __asm__ volatile(
        "pshufb %%xmm0, %%xmm0\n vpxor %%ymm0, %%ymm0, %%ymm0\n vpaddd %%ymm0, %%ymm0, %%ymm0\n vfmadd231ps %%ymm0, %%ymm0, %%ymm0\n vcvtph2ps %%xmm0, %%ymm0\n"
        " vpcmpgtq %%xmm0, %%xmm0, %%xmm0\n popcntq %1, %0\n movbeq (%2), %0\n andnq %0, %0, %0\n shlxq %0, %0, %0\n rorxq $1, %0, %0\n vzeroupper\n"
        : "=&r"(a) : "r"(1ul), "r"(start_kept.stack) : "cc", "memory");
    /* LZCNT. Without it the same bytes are BSR, which counts from the other end. LAHF needs no question, for only
     * the first 64-bit processors were without it. */
    __asm__ volatile("lzcntq %1, %0" : "=r"(zeros) : "r"(1ul) : "cc");
    start_restore();
    return zeros == 63;
}
#endif

static word start_length(const char *s) {
    word n = 0;
    while (s[n]) n++;
    return n;
}

static const char *start_last(const char *path) {
    const char *last = path;
    for (; *path; path++) if (*path == '/') last = path + 1;
    return last;
}

static int start_program(const char *name) { return name[0] == 'b' && name[1] == 'c' && name[2] == 'o' && name[3] == 'r' && name[4] == 'e' && !name[5]; }

struct start_part { const char *at; word size; };

__attribute__((noreturn)) static void start_end(const char *text, const char *why, int status) {
    struct start_part parts[3] = {{text, start_length(text)}, {why, start_length(why)}, {"\n", 1}};
    start_call(20, 2, (long)parts, 3); /* writev */
    for (;;) start_call(231, status, 0, 0); /* exit_group */
}

/* The mark of a Blood tool, and which one it is. The linker puts notes in front of everything else, so it is found
 * at the start of the file, under whatever name and as often as it was copied. `strip` leaves it, because it is
 * loaded with the program. */
__attribute__((used, section(".note.blood-tool"), aligned(4))) static const struct { unsigned name, text, kind; char who[12], what[8]; } start_mark = {
    sizeof "blood-tool", sizeof "bcore", 1, "blood-tool", "bcore"};

static int start_same(const char *a, const char *b) {
    while (*a && *a == *b) { a++; b++; }
    return *a == *b;
}

/* What the program's variables start with. build.sh fills this in and takes them out of what the system loads: it then
 * has one file less to map and no page to copy, only an empty one to give. Without that step `size` is 0. */
__attribute__((used, section(".rodata.start_image"), aligned(8))) static const volatile struct { char mark[24]; word *at, size, words[256]; } start_image = {"bcore variables go here"};

/* When the system refuses memory and there is no other. The program ends as the original would, for Blood can't be told that there is
 * none. `diff` and its like have a status of their own for trouble. */
__attribute__((noreturn)) void memory_refused(void) {
    char **words = (char **)(start_kept.stack + 1);
    const char *name = start_kept.stack[0] ? start_last(*words) : "bcore";
    if (start_program(name) && words[1]) name = start_last(words[1]);
    const int status = start_same(name, "sort") || start_same(name, "cmp") || start_same(name, "ls") ? 2 : start_same(name, "expr") ? 3 : start_same(name, "env") || start_same(name, "nice") || start_same(name, "timeout") ? 125 : 1;
    start_end(name, ": memory exhausted", status);
}

__attribute__((used)) static void start_check(word *stack) {
    for (word i = 0; i < start_image.size; i++) start_image.at[i] = start_image.words[i];
    start_kept.stack = stack;
#ifndef BASELINE
    if (!start_able()) start_end(start_too_old, "", 126);
#endif
}
