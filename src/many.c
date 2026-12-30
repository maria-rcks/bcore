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
#ifdef __AVX2__
    const __m256i want = _mm256_set1_epi8((char)c);
    for (; n >= 32; n -= 32, p += 32) all += (word)__builtin_popcount((unsigned)_mm256_movemask_epi8(_mm256_cmpeq_epi8(_mm256_loadu_si256((const __m256i *)p), want)));
#else
    const __m128i want = _mm_set1_epi8((char)c);
    for (; n >= 16; n -= 16, p += 16) all += (word)__builtin_popcount((unsigned)_mm_movemask_epi8(_mm_cmpeq_epi8(_mm_loadu_si128((const __m128i *)p), want)));
#endif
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
