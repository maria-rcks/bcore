/* Copying and memory, in place of the C library's. Its copy is made for size and slow to start, which shows when a
 * text goes out line by line. Its memory costs several calls to the system before a tool has done anything. */

#include <immintrin.h>

typedef unsigned long word;
typedef unsigned char byte;

typedef word word_at __attribute__((aligned(1), may_alias));
typedef unsigned half_at __attribute__((aligned(1), may_alias));
typedef unsigned short pair_at __attribute__((aligned(1), may_alias));

#ifdef __AVX2__
typedef __m256i wide;
#define LOAD(p) _mm256_loadu_si256((const __m256i *)(p))
#define STORE(p, v) _mm256_storeu_si256((__m256i *)(p), v)
#else
/* In a build for every x86-64 processor, two registers do the work of one. */
typedef struct { __m128i a, b; } wide;
static inline __attribute__((always_inline)) wide LOAD(const byte *p) { return (wide){_mm_loadu_si128((const __m128i *)p), _mm_loadu_si128((const __m128i *)(p + 16))}; }
static inline __attribute__((always_inline)) void STORE(byte *p, wide v) { _mm_storeu_si128((__m128i *)p, v.a); _mm_storeu_si128((__m128i *)(p + 16), v.b); }
#endif

/* Up to 128 bytes. Everything is read before anything is written, so the two may overlap. The first and the last
 * piece meet or overlap in the middle, which leaves only a few cases. */
static inline __attribute__((always_inline)) void copy_short(byte *to, const byte *from, word n) {
    if (n > 64) {
        wide a = LOAD(from), b = LOAD(from + 32), c = LOAD(from + n - 64), d = LOAD(from + n - 32);
        STORE(to, a);
        STORE(to + 32, b);
        STORE(to + n - 64, c);
        STORE(to + n - 32, d);
    } else if (n > 32) {
        wide a = LOAD(from), b = LOAD(from + n - 32);
        STORE(to, a);
        STORE(to + n - 32, b);
    } else if (n >= 16) {
        __m128i a = _mm_loadu_si128((const __m128i *)from), b = _mm_loadu_si128((const __m128i *)(from + n - 16));
        _mm_storeu_si128((__m128i *)to, a);
        _mm_storeu_si128((__m128i *)(to + n - 16), b);
    } else if (n >= 8) {
        word a = *(const word_at *)from, b = *(const word_at *)(from + n - 8);
        *(word_at *)to = a;
        *(word_at *)(to + n - 8) = b;
    } else if (n >= 4) {
        unsigned a = *(const half_at *)from, b = *(const half_at *)(from + n - 4);
        *(half_at *)to = a;
        *(half_at *)(to + n - 4) = b;
    } else if (n >= 2) {
        unsigned short a = *(const pair_at *)from, b = *(const pair_at *)(from + n - 2);
        *(pair_at *)to = a;
        *(pair_at *)(to + n - 2) = b;
    } else if (n) {
        *to = *from;
    }
}

/* More than 128 bytes, to a place that isn't behind `from` within them. */
static void copy_up(byte *to, const byte *from, word n) {
    wide a = LOAD(from + n - 128), b = LOAD(from + n - 96), c = LOAD(from + n - 64), d = LOAD(from + n - 32);
    byte *end = to + n;
    for (; n > 128; n -= 128, to += 128, from += 128) {
        wide e = LOAD(from), f = LOAD(from + 32), g = LOAD(from + 64), h = LOAD(from + 96);
        STORE(to, e);
        STORE(to + 32, f);
        STORE(to + 64, g);
        STORE(to + 96, h);
    }
    STORE(end - 128, a);
    STORE(end - 96, b);
    STORE(end - 64, c);
    STORE(end - 32, d);
}

/* The same from the end, for a place behind `from`. */
static void copy_down(byte *to, const byte *from, word n) {
    wide a = LOAD(from), b = LOAD(from + 32), c = LOAD(from + 64), d = LOAD(from + 96);
    for (; n > 128; n -= 128) {
        wide e = LOAD(from + n - 128), f = LOAD(from + n - 96), g = LOAD(from + n - 64), h = LOAD(from + n - 32);
        STORE(to + n - 32, h);
        STORE(to + n - 64, g);
        STORE(to + n - 96, f);
        STORE(to + n - 128, e);
    }
    STORE(to, a);
    STORE(to + 32, b);
    STORE(to + 64, c);
    STORE(to + 96, d);
}

void *memmove(void *to, const void *from, word n) {
    if (n <= 128) copy_short(to, from, n);
    else if ((word)to - (word)from >= n) copy_up(to, from, n);
    else copy_down(to, from, n);
    return to;
}

void *memcpy(void *restrict to, const void *restrict from, word n) {
    if (n <= 128) copy_short(to, from, n);
    else copy_up(to, from, n);
    return to;
}

/* Memory. Most calls are over in less than a millisecond, and what counts then is every call to the system and every
 * page touched. So small blocks are cut one after the other from room that belongs to the program, and a block
 * that is given back waits in a list for the next of its size. Only large ones come from the system. bcore has one
 * thread, so nothing is locked. */

#define ROOM (512ul << 10)
#define LARGE (128ul << 10)
#define HUGE (4ul << 20)

/* In front of every block, which begins on a multiple of 16 bytes: how much it holds, and for a large one the
 * start of its pages. */
struct head { word size; void *pages; };
struct idle { struct idle *next; };

void *mmap(void *at, word n, int may, int kind, int fd, long offset);
void *mremap(void *at, word had, word n, int how, ...);
int munmap(void *at, word n);
int madvise(void *at, word n, int advice);
void *memset(void *to, int value, word n);

/* The room is an object of its own, so that the linker can put it where build.sh wants it. The alignment is for the
 * page on which the program's variables begin. */
extern byte room[ROOM];
byte *room_at __attribute__((aligned(4096))) = room;
static byte *room_end = room + ROOM;
/* Below this the free part of the room may hold something other than zeros. */
static byte *room_used = room;
static struct idle *idle[80];

/* Sizes go up in steps of 16 bytes to 512, and from there in quarters of a power of two. */
static word step_of(word n, word *size) {
    if (n <= 512) {
        word k = n ? (n + 15) / 16 : 1;
        *size = k * 16;
        return k;
    }
    word top = 63 - (word)__builtin_clzl(n - 1), quarter = 1ul << (top - 2), k = (n - 1 - (1ul << top)) / quarter;
    *size = (1ul << top) + (k + 1) * quarter;
    return 33 + (top - 9) * 4 + k;
}

/* Large blocks up to this size are wanted whole and at once. Whoever sets it has counted, for what is taken in advance
 * is gone whether it gets used or not. */
static word ahead;
void many_need(void *at, word size);
__attribute__((noreturn)) void memory_refused(void); /* in start.c */
void memory_ahead(word most) { ahead = most; }

/* Pages of 2 MB for a very large block, where the system leaves that to the program: the first use of every page
 * costs a trap, and 4 KB pages make 500 times as many. */
static byte *spare;
static word spare_size;

/* Whether a block of `n` bytes can be had. If so it is kept for the next large one. For whatever can also do with less:
 * Blood ends the program when it asks for memory and gets none. */
int memory_there(word n) {
    word all = (n + 8192 + 4095) & ~4095ul;
    byte *p = mmap(0, all, 3, 0x22, -1, 0);
    if (p == (void *)-1) return 0;
    if (spare) munmap(spare, spare_size);
    spare = p;
    spare_size = all;
    return 1;
}

static void *large(word n, int *fresh) {
    if (n > ~0ul >> 1) return 0;
    word all = (n + 64 + 4095) & ~4095ul;
    byte *p = spare;
    if (p && all <= spare_size) {
        all = spare_size;
        spare = 0;
    } else p = mmap(0, all, 3, 0x22, -1, 0);
    if (p == (void *)-1) {
        /* What the program has already may still do. Such a block has no pages of its own and is never given back. */
        n = (n + 15) & ~15ul;
        if ((word)(room_end - room_at) < n + 4096) memory_refused();
        struct head *h = (struct head *)(room_end -= n + 16);
        if ((byte *)h < room_used) *fresh = 0;
        h->size = n;
        h->pages = 0;
        return h + 1;
    }
    if (all >= HUGE) {
        madvise(p, all, 14);
        if (n <= ahead) many_need(p, n + 64);
    }
    struct head *h = (struct head *)(p + 48);
    h->size = all - 64;
    h->pages = p;
    return h + 1;
}

/* `fresh` says whether the block holds nothing but zeros. */
static void *take(word n, int *fresh) {
    *fresh = 1;
    if (n > LARGE) return large(n, fresh);
    word size, k = step_of(n, &size);
    if (idle[k]) {
        struct idle *b = idle[k];
        idle[k] = b->next;
        *fresh = 0;
        return b;
    }
    if ((word)(room_end - room_at) < size + 16) {
        /* Where there is little left, a smaller piece may still be had. */
        word all = 4 * ROOM;
        byte *more = mmap(0, all, 3, 0x22, -1, 0);
        while (more == (void *)-1 && all > size + 8192) more = mmap(0, all /= 2, 3, 0x22, -1, 0);
        if (more == (void *)-1 || all < size + 16) memory_refused();
        room_at = more;
        room_end = more + all;
    }
    struct head *h = (struct head *)room_at;
    /* Buffers from the far end, so that the small blocks stay together. */
    if (size < 4096) room_at += size + 16;
    else h = (struct head *)(room_end -= size + 16);
    if ((byte *)h < room_used) *fresh = 0;
    h->size = size;
    return h + 1;
}

extern char **environ;

/* An entry of the environment that this process was started with, as long as nothing has changed it. */
word start_entry(word i) { return (word)environ[i]; }

/* Whether there is a variable for a part of the locale, such as LC_TIME, with something in it. */
int start_parts(void) {
    for (char **e = environ; *e; e++) {
        const char *p = *e;
        if (p[0] != 'L' || p[1] != 'C' || p[2] != '_') continue;
        while (*p && *p != '=') p++;
        if (*p && p[1]) return 1;
    }
    return 0;
}

long read(int fd, void *to, word n);
long write(int fd, const void *from, word n);
int *__errno_location(void);

/* Reads once, at most 64 KB, and writes that to standard output. The bytes lie in the free part of the room for as
 * long: right behind the small blocks, so a small file needs a page or two less than with a block of its own. Answers how
 * many bytes there were, or the error's number below 0: for writing it is less by 4096. */
long pass_small(int fd) {
    if (room_end - room_at < 65536) return -8192;
    byte *at = room_at;
    long got;
    do got = read(fd, at, 65536); while (got < 0 && *__errno_location() == 4); /* EINTR */
    if (got < 0) return -*__errno_location();
    if (at + got > room_used) room_used = at + got;
    for (long done = 0; done < got;) {
        long n = write(1, at + done, got - done);
        if (n > 0) done += n;
        else if (!n) return -4096 - 28; /* ENOSPC, as in sys.blood */
        else if (*__errno_location() != 4) return -4096 - *__errno_location();
    }
    return got;
}

void *malloc(word n) {
    int fresh;
    return take(n, &fresh);
}

void *calloc(word count, word each) {
    word n;
    int fresh;
    if (__builtin_mul_overflow(count, each, &n)) return 0;
    void *p = take(n, &fresh);
    if (p && !fresh) memset(p, 0, n);
    return p;
}

void free(void *p) {
    if (!p) return;
    struct head *h = (struct head *)p - 1;
    if (h->size > LARGE) {
        if (h->pages) munmap(h->pages, h->size + 64);
        return;
    }
    word size, k = step_of(h->size, &size);
    ((struct idle *)p)->next = idle[k];
    idle[k] = p;
}

void *realloc(void *p, word n) {
    if (!p) return malloc(n);
    struct head *h = (struct head *)p - 1;
    if (h->size > LARGE && n > LARGE && h->pages) {
        if (n > ~0ul >> 1) return 0;
        word all = (n + 64 + 4095) & ~4095ul;
        if (all == h->size + 64) return p;
        byte *q = mremap(h->pages, h->size + 64, all, 1);
        if (q == (void *)-1) memory_refused();
        if (all >= HUGE) madvise(q, all, 14);
        h = (struct head *)(q + 48);
        h->size = all - 64;
        h->pages = q;
        return h + 1;
    }
    if (h->size <= LARGE && n <= h->size && n > h->size / 2) return p;
    void *q = malloc(n);
    if (!q) return 0;
    memcpy(q, p, n < h->size ? n : h->size);
    free(p);
    return q;
}
