/* The first code to run. The rest is compiled for x86-64-v3, so this asks whether the processor can do that,
 * and starts the original if not. It must run on any x86-64 processor and before the C library is set up, so it
 * calls nothing and makes its system calls itself.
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

/* What a signal handler needs: where the kernel left the words, and what was set for the signal before. */
struct start_action { void *call; word flags; void *back; word mask; };
static struct { word *stack; struct start_action had; } start_kept;

static void start_restore(void) {
    start_call4(13, 4, (long)&start_kept.had, 0, 8); /* rt_sigaction, SIGILL */
}

__attribute__((noreturn)) static void start_give_up(word *stack);

/* The processor doesn't know one of the instructions below. */
__attribute__((noreturn)) static void start_unknown(int signal) {
    (void)signal;
    start_restore();
    start_give_up(start_kept.stack);
}

/* Whether the processor has all of x86-64-v3, as the psABI lists it, and the system saves the wide registers. Asking
 * the processor by CPUID goes to the host on a virtual machine and takes longer than all else before `main`, so this
 * runs one instruction of each kind. What isn't there raises SIGILL. */
static int start_able(word *stack) {
    word blocked = 0;
    const struct start_action mine = {(void *)start_unknown, 0x44000000, (void *)start_unknown, 0}; /* SA_NODEFER, SA_RESTORER */
    start_kept.stack = stack;
    /* Whoever has blocked the signal gets the original without a trial: it couldn't be caught, and one that waits already
     * has to stay where it is. */
    start_call4(14, 0, 0, (long)&blocked, 8); /* rt_sigprocmask, only asks */
    if (blocked & 1 << 3) start_give_up(stack);
    if (start_call4(13, 4, (long)&mine, (long)&start_kept.had, 8)) return 0;
    word a, zeros;
    /* SSSE3, AVX2 and FMA with the wide registers, F16C, SSE4.2, POPCNT, MOVBE, BMI1, BMI2 */
    __asm__ volatile(
        "pshufb %%xmm0, %%xmm0\n vpxor %%ymm0, %%ymm0, %%ymm0\n vpaddd %%ymm0, %%ymm0, %%ymm0\n vfmadd231ps %%ymm0, %%ymm0, %%ymm0\n vcvtph2ps %%xmm0, %%ymm0\n"
        " vpcmpgtq %%xmm0, %%xmm0, %%xmm0\n popcntq %1, %0\n movbeq (%2), %0\n andnq %0, %0, %0\n shlxq %0, %0, %0\n rorxq $1, %0, %0\n vzeroupper\n"
        : "=&r"(a) : "r"(1ul), "r"(stack) : "cc", "memory");
    /* LZCNT. Without it the same bytes are BSR, which counts from the other end. LAHF needs no question, for only
     * the first 64-bit processors were without it. */
    __asm__ volatile("lzcntq %1, %0" : "=r"(zeros) : "r"(1ul) : "cc");
    start_restore();
    return zeros == 63;
}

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

/* The same names as in main.blood, with a space around each. */
static const char start_names[] = " [ base64 basename b2sum cat chmod chown cksum cmp cp cut date df dirname du echo env expr false head id ln ls md5sum mkdir mktemp mv nice nl nproc od printenv printf pwd readlink realpath rm rmdir seq sha1sum sha224sum sha256sum sha384sum sha512sum shasum sleep sort stat tail tee test timeout touch tr true uname uniq wc which xargs ";

static int start_known(const char *name) {
    const char *at = start_names;
    while (*at == ' ' && at[1]) {
        const char *n = name;
        at++;
        while (*n && *at == *n) { at++; n++; }
        if (*at == ' ' && !*n) return n != name;
        while (*at != ' ') at++;
    }
    return 0;
}

static int start_program(const char *name) { return name[0] == 'b' && name[1] == 'c' && name[2] == 'o' && name[3] == 'r' && name[4] == 'e' && !name[5]; }

struct start_part { const char *at; word size; };

__attribute__((noreturn)) static void start_end(const char *text, const char *name, const char *why, int status) {
    struct start_part parts[4] = {{text, start_length(text)}, {name, start_length(name)}, {why, start_length(why)}, {"\n", 1}};
    start_call(20, 2, (long)parts, 4); /* writev */
    for (;;) start_call(231, status, 0, 0); /* exit_group */
}

/* The mark of a Blood tool, and which one it is. The linker puts notes in front of everything else, so it is found
 * at the start of the file, under whatever name and as often as it was copied. `strip` leaves it, because it is
 * loaded with the program. */
__attribute__((used, section(".note.blood-tool"), aligned(4))) static const struct { unsigned name, text, kind; char who[12], what[8]; } start_mark = {
    sizeof "blood-tool", sizeof "bcore", 1, "blood-tool", "bcore"};

static int start_same(const char *a, const char *b, word n) {
    while (n && *a == *b) { a++; b++; n--; }
    return !n;
}

static int start_letter(char c) { return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') || c == '_'; }

/* Why a file must not be started as the original, or 0: 1 for bcore itself, under any name, or a script that starts
 * it, 2 for another Blood tool, 3 for a file that can't be read and so may be either. Any of them could look for the
 * original again, for ever. */
int start_barred(const char *path) {
    char head[1024];
    long fd = start_call(2, (long)path, 0x80000, 0); /* open, O_CLOEXEC */
    if (fd == -2 || fd == -20) return 0; /* ENOENT, ENOTDIR: starting it fails, too, and says why */
    if (fd < 0) return 3;
    long size = start_call(0, fd, (long)head, sizeof head); /* read */
    start_call(3, fd, 0, 0); /* close */
    if (size < 0) return 3;
    for (long at = 0; at + 20 <= size; at += 4)
        if (start_same(head + at, "blood-tool", sizeof "blood-tool")) return start_same(head + at + 12, "bcore", sizeof "bcore") ? 1 : 2;
    if (size > 2 && head[0] == '#' && head[1] == '!')
        for (long at = 2; at + 5 <= size; at++)
            if (start_same(head + at, "bcore", 5) && !start_letter(head[at - 1]) && (at + 5 == size || !start_letter(head[at + 5]))) return 1;
    return 0;
}

/* Becomes the original, picked by the rules of main.blood. */
__attribute__((noreturn)) static void start_original(char **words, char **vars, const char *started) {
    static const char *const folders[] = {"/usr/bin/", "/bin/", "/usr/sbin/", "/sbin/"};
    const char *name = started ? start_last(started) : "";
    if (!start_known(name)) {
        name = *words ? start_last(*words) : "";
        while (start_program(name)) {
            if (!words[1]) start_end("usage: bcore NAME [WORD]...", "", "", 2);
            words++;
            name = start_last(*words);
        }
    }
    word size = start_length(name);
    int barred = 0;
    const int known = start_known(name);
    /* No file has a longer name. */
    if (size > 0 && size <= 255) for (int i = 0; i < 4; i++) {
        char path[272];
        word n = 0;
        for (const char *f = folders[i]; *f; f++) path[n++] = *f;
        for (word k = 0; k <= size; k++) path[n++] = name[k];
        const int why = start_barred(path);
        /* `bcore ps` may start another Blood tool, for that one never comes back here. */
        if (why && (known || why != 2)) barred = barred ? barred : why;
        else start_call(59, (long)path, (long)words, (long)vars); /* execve */
    }
    start_end("bcore: cannot start the original ", name, barred == 1 ? ": only bcore itself is there" : barred == 2 ? ": only another Blood tool is there" : barred ? ": what is there can't be read" : "", 127);
}

__attribute__((noreturn)) static void start_give_up(word *stack) {
    char **words = (char **)(stack + 1), **vars = words + stack[0] + 1;
    word *pairs = (word *)vars;
    while (*pairs) pairs++;
    const char *started = 0;
    for (pairs++; pairs[0]; pairs += 2) if (pairs[0] == 31) started = (const char *)pairs[1]; /* AT_EXECFN */
    start_original(words, vars, started);
}

/* What the program's variables start with. build.sh fills this in and takes them out of what the system loads: it then
 * has one file less to map and no page to copy, only an empty one to give. Without that step `size` is 0. */
__attribute__((used, section(".rodata.start_image"), aligned(8))) static const volatile struct { char mark[24]; word *at, size, words[256]; } start_image = {"bcore variables go here"};

/* When the system refuses memory and there is no other. As long as nothing was printed, and standard input can be put
 * back to where it was, the original does the call instead, with the words it was started with. Otherwise the program ends
 * as the original would, for Blood can't be told that there is none. */
static int refused_firm;
static long refused_at = -1;
void memory_firm(void) { refused_firm = 1; }
void memory_back(long at) { refused_at = at; }
__attribute__((noreturn)) void memory_refused(void) {
    if (refused_firm) {
        char **words = (char **)(start_kept.stack + 1);
        const char *name = start_kept.stack[0] ? start_last(*words) : "bcore";
        if (start_program(name) && words[1]) name = start_last(words[1]);
        start_end(name, ": memory exhausted", "", start_same(name, "sort", 5) ? 2 : 1);
    }
    refused_firm = 1;
    if (refused_at >= 0) start_call(8, 0, refused_at, 0); /* lseek, SEEK_SET */
    start_give_up(start_kept.stack);
}

__attribute__((used)) static void start_check(word *stack) {
    for (word i = 0; i < start_image.size; i++) start_image.at[i] = start_image.words[i];
    if (!start_able(stack)) start_give_up(stack);
}
