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

static void start_cpuid(unsigned leaf, unsigned *a, unsigned *b, unsigned *c) {
    unsigned d;
    __asm__ volatile("cpuid" : "=a"(*a), "=b"(*b), "=c"(*c), "=d"(d) : "a"(leaf), "c"(0));
}

/* Whether the processor has all of x86-64-v3, as the psABI lists it, and the system saves the wide registers. On a
 * virtual machine every question goes to the host and takes up to a microsecond, so there are only two. */
static int start_able(void) {
    unsigned a, b, c;
    /* SSE3, SSSE3, FMA, CMPXCHG16B, SSE4.1, SSE4.2, MOVBE, POPCNT, XSAVE, OSXSAVE, AVX, F16C */
    const unsigned one = 1u << 0 | 1u << 9 | 1u << 12 | 1u << 13 | 1u << 19 | 1u << 20 | 1u << 22 | 1u << 23 | 1u << 26 | 1u << 27 | 1u << 28 | 1u << 29;
    start_cpuid(1, &a, &b, &c);
    if ((c & one) != one) return 0;
    /* The low and the high halves of the wide registers. */
    unsigned low, high;
    __asm__ volatile("xgetbv" : "=a"(low), "=d"(high) : "c"(0));
    if ((low & 6) != 6) return 0;
    /* BMI1, AVX2, BMI2. With XSAVE there are leaves up to 13, so this one exists. */
    const unsigned seven = 1u << 3 | 1u << 5 | 1u << 8;
    start_cpuid(7, &a, &b, &c);
    if ((b & seven) != seven) return 0;
    /* LZCNT. Without it the same bytes are BSR, which counts from the other end. LAHF needs no question, for only
     * the first 64-bit processors were without it. */
    word zeros;
    __asm__ volatile("lzcntq %1, %0" : "=r"(zeros) : "r"(1ul) : "cc");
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
static const char start_names[] = " base64 basename b2sum cat chmod cp cut date dirname env false head ln md5sum mkdir mktemp mv nice nl readlink realpath rm seq sha1sum sha256sum sha384sum sha512sum shasum sleep sort tail tee timeout touch tr true uniq wc ";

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

__attribute__((used)) static void start_check(word *stack) {
    if (start_able()) return;
    char **words = (char **)(stack + 1), **vars = words + stack[0] + 1;
    word *pairs = (word *)vars;
    while (*pairs) pairs++;
    const char *started = 0;
    for (pairs++; pairs[0]; pairs += 2) if (pairs[0] == 31) started = (const char *)pairs[1]; /* AT_EXECFN */
    start_original(words, vars, started);
}
