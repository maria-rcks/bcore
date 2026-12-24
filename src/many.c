/* A few threads for the work that only waits for the system: reading a large file into new memory, and new memory
 * itself. On a virtual machine that has been idle, new memory can cost a millisecond for every megabyte, and three
 * more threads take most of that away. The threads make their system calls themselves and use nothing of the C
 * library, whose variables are made for one thread here. */

#include <immintrin.h>

typedef unsigned long word;
typedef unsigned char byte;

int __clone(int (*run)(void *), void *stack, int flags, void *with, ...);
int sched_getaffinity(int pid, word size, void *set);

#define MOST 4
#define HUGE (2ul << 20)

static struct {
    int fd;
    byte *at;
    word from, size, part, next, count, stop;
    byte eol;
} job;
static struct { int id; byte stack[8192] __attribute__((aligned(16))); } many[MOST - 1];

static long many_call(long number, long a, long b, long c, long d) {
    long result;
    register long fourth __asm__("r10") = d;
    __asm__ volatile("syscall" : "=a"(result) : "a"(number), "D"(a), "S"(b), "d"(c), "r"(fourth) : "rcx", "r11", "memory");
    return result;
}

static word many_count(const byte *p, word n, byte c) {
    word all = 0;
    const __m256i want = _mm256_set1_epi8((char)c);
    for (; n >= 32; n -= 32, p += 32) all += (word)__builtin_popcount((unsigned)_mm256_movemask_epi8(_mm256_cmpeq_epi8(_mm256_loadu_si256((const __m256i *)p), want)));
    while (n--) all += *p++ == c;
    return all;
}

/* Each takes the next part until there is none. */
static int many_read(void *none) {
    (void)none;
    for (;;) {
        word from = __atomic_fetch_add(&job.next, job.part, __ATOMIC_RELAXED);
        if (from >= job.size) return 0;
        word n = job.size - from < job.part ? job.size - from : job.part, had = 0;
        while (had < n) {
            long got = many_call(17, job.fd, (long)(job.at + from + had), (long)(n - had), (long)(job.from + from + had)); /* pread */
            if (got == -4) continue; /* EINTR */
            if (got <= 0) break;
            had += (word)got;
        }
        __atomic_fetch_add(&job.count, many_count(job.at + from, had, job.eol), __ATOMIC_RELAXED);
        if (had == n) continue;
        /* The first place where something is missing. */
        word was = __atomic_load_n(&job.stop, __ATOMIC_RELAXED);
        while (from + had < was && !__atomic_compare_exchange_n(&job.stop, &was, from + had, 0, __ATOMIC_RELAXED, __ATOMIC_RELAXED)) {}
        return 0;
    }
}

static int many_touch(void *none) {
    (void)none;
    for (;;) {
        word from = __atomic_fetch_add(&job.next, job.part, __ATOMIC_RELAXED);
        if (from >= job.size) return 0;
        word n = job.size - from < job.part ? job.size - from : job.part;
        if (many_call(28, (long)(job.at + from), (long)n, 23, 0)) return 0; /* madvise, MADV_POPULATE_WRITE */
    }
}

/* Waits until none of the threads is left. */
static void many_wait(void) {
    for (int i = 0; i < MOST - 1; i++) for (int id; (id = __atomic_load_n(&many[i].id, __ATOMIC_ACQUIRE));) many_call(202, (long)&many[i].id, 0, id, 0); /* futex, wait */
}

/* Has up to three threads begin with `what`. */
static void many_start(int (*what)(void *)) {
    static int able;
    if (!able) {
        word set[128] = {0};
        if (sched_getaffinity(0, sizeof set, set) >= 0) for (int i = 0; i < 128; i++) able += __builtin_popcountl(set[i]);
    }
    job.next = 0;
    for (int i = 0; i < MOST - 1 && i + 1 < able; i++) {
        /* CLONE_VM, FS, FILES, SIGHAND, THREAD, SYSVSEM, PARENT_SETTID, CHILD_CLEARTID */
        if (__clone(what, many[i].stack + sizeof many[i].stack, 0x100 | 0x200 | 0x400 | 0x800 | 0x10000 | 0x40000 | 0x100000 | 0x200000, 0, &many[i].id, 0, &many[i].id) <= 0) {
            many[i].id = 0;
            break;
        }
    }
}

/* The next read of at least `least` bytes is one for all threads, which count the `eol` as well. */
static word many_least = ~0ul;
void many_next(word least, int eol) {
    many_least = least;
    job.eol = (byte)eol;
    job.count = ~0ul;
}

/* What that read counted, or all ones if it didn't come or something was missing. */
word many_counted(void) { return job.count; }

/* In place of the C library's. */
int *__errno_location(void);
long read(int fd, void *to, word n) {
    if (n >= many_least) {
        many_least = ~0ul;
        long from = many_call(8, fd, 0, 1, 0); /* lseek, SEEK_CUR */
        if (from >= 0) {
            job.fd = fd;
            job.from = (word)from;
            job.at = to;
            job.size = job.stop = n;
            job.part = 512ul << 10;
            job.count = 0;
            many_start(many_read);
            many_read(0);
            many_wait();
            if (job.stop < n) job.count = ~0ul;
            /* Without a byte the usual way below tells the end from an error. */
            if (job.stop && many_call(8, fd, from + (long)job.stop, 0, 0) >= 0) return (long)job.stop;
        }
    }
    long got = many_call(0, fd, (long)to, (long)n, 0);
    if (got >= 0) return got;
    *__errno_location() = (int)-got;
    return -1;
}

/* Has the system give the memory behind `at`, while this thread goes on and takes the first of it itself. */
void many_need(void *at, word size) {
    word from = ((word)at + HUGE) & ~(HUGE - 1), to = ((word)at + size) & ~4095ul;
    many_wait();
    if (to <= from) return;
    job.at = (byte *)from;
    job.size = to - from;
    job.part = HUGE;
    many_start(many_touch);
}

/* How much more memory this process may take: what is free, or less where a limit is set for the process or for the
 * group it is in. The original looks at the first two, but not at the group's. Without
 * `all` only the limits of the process count, which are quick to ask for. */

static word left_number(const char *p, const char *end) {
    word n = 0;
    while (p < end && (*p == ' ' || *p == '\t')) p++;
    if (p == end || *p < '0' || *p > '9') return ~0ul;
    for (; p < end && *p >= '0' && *p <= '9'; p++) n = n > ~0ul / 16 ? ~0ul / 16 : n * 10 + (word)(*p - '0');
    return n;
}

static long left_read(const char *path, char *to, long size) {
    long fd = many_call(2, (long)path, 0x80000, 0, 0); /* open, O_CLOEXEC */
    if (fd < 0) return 0;
    long all = 0, n;
    while (all < size && (n = many_call(0, fd, (long)(to + all), size - all, 0)) > 0) all += n;
    many_call(3, fd, 0, 0, 0);
    return all;
}

/* The number behind `name` at the start of a line. */
static word left_field(const char *text, long size, const char *name) {
    for (long at = 0; at < size;) {
        long k = 0;
        while (name[k] && at + k < size && text[at + k] == name[k]) k++;
        if (!name[k]) return left_number(text + at + k, text + size);
        while (at < size && text[at] != '\n') at++;
        at++;
    }
    return ~0ul;
}

static word left_group(char *path, long n, const char *most, const char *now) {
    char text[8192];
    long k = 0;
    for (; most[k]; k++) path[n + k] = most[k];
    path[n + k] = 0;
    long got = left_read(path, text, 64);
    word limit = got ? left_number(text, text + got) : ~0ul;
    if (limit >= ~0ul / 32) return ~0ul;
    for (k = 0; now[k]; k++) path[n + k] = now[k];
    path[n + k] = 0;
    got = left_read(path, text, 64);
    word used = got ? left_number(text, text + got) : 0;
    /* What the group holds of files goes when memory is needed. */
    const char *stat = "/memory.stat";
    for (k = 0; stat[k]; k++) path[n + k] = stat[k];
    path[n + k] = 0;
    got = left_read(path, text, sizeof text);
    word files = left_field(text, got, "inactive_file ");
    if (files != ~0ul) used -= files < used ? files : used;
    return limit > used ? limit - used : 0;
}

word memory_left(int all) {
    char text[4096], path[4200];
    word least = all ? left_field(text, left_read("/proc/meminfo", text, sizeof text), "MemAvailable:") : ~0ul;
    if (least != ~0ul) least *= 1024;
    for (int what = 2; what <= 9; what += 7) { /* RLIMIT_DATA, RLIMIT_AS */
        word limits[2];
        if (!many_call(97, what, (long)limits, 0, 0) && limits[0] < least) least = limits[0];
    }
    if (!all) return least;
    long size = left_read("/proc/self/cgroup", text, sizeof text - 1);
    for (long at = 0; at < size; at++) {
        /* `0::/a/b` is the one tree of today, `5:memory:/a/b` the older kind. */
        long end = at, colon = 0, name = 0;
        while (end < size && text[end] != '\n') { if (text[end] == ':' && colon < 2 && ++colon == 2) name = end + 1; end++; }
        int today = text[at] == '0' && text[at + 1] == ':' && text[at + 2] == ':', older = 0;
        for (long i = at; i + 8 <= name; i++) if (text[i] == 'm' && text[i + 1] == 'e' && text[i + 2] == 'm' && text[i + 3] == 'o' && text[i + 4] == 'r' && text[i + 5] == 'y' && (text[i + 6] == ':' || text[i + 6] == ',')) older = 1;
        if (name && (today || older)) {
            const char *top = today ? "/sys/fs/cgroup" : "/sys/fs/cgroup/memory";
            long n = 0, base;
            while (top[n]) { path[n] = top[n]; n++; }
            base = n;
            for (long i = name; i < end && n < 4100; i++) path[n++] = text[i];
            while (n > base && path[n - 1] == '/') n--;
            /* Every group above counts, too. In a container the top one is its own. */
            for (;;) {
                word left = today ? left_group(path, n, "/memory.max", "/memory.current") : left_group(path, n, "/memory.limit_in_bytes", "/memory.usage_in_bytes");
                if (left < least) least = left;
                if (n <= base) break;
                while (n > base && path[n - 1] != '/') n--;
                if (n > base) n--;
            }
        }
        at = end;
    }
    return least;
}
