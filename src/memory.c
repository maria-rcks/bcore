/* Copying, and memory for large blocks. Both stand in for the C library's: its copy is made for size and slow to
 * start, which shows when a text goes out line by line. */

#include <immintrin.h>

typedef unsigned long word;
typedef unsigned char byte;

typedef word word_at __attribute__((aligned(1), may_alias));
typedef unsigned half_at __attribute__((aligned(1), may_alias));
typedef unsigned short pair_at __attribute__((aligned(1), may_alias));

#define LOAD(p) _mm256_loadu_si256((const __m256i *)(p))
#define STORE(p, v) _mm256_storeu_si256((__m256i *)(p), v)

/* Up to 128 bytes. Everything is read before anything is written, so the two may overlap. The first and the last
 * piece meet or overlap in the middle, which leaves only a few cases. */
static inline __attribute__((always_inline)) void copy_short(byte *to, const byte *from, word n) {
    if (n > 64) {
        __m256i a = LOAD(from), b = LOAD(from + 32), c = LOAD(from + n - 64), d = LOAD(from + n - 32);
        STORE(to, a);
        STORE(to + 32, b);
        STORE(to + n - 64, c);
        STORE(to + n - 32, d);
    } else if (n > 32) {
        __m256i a = LOAD(from), b = LOAD(from + n - 32);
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
    __m256i a = LOAD(from + n - 128), b = LOAD(from + n - 96), c = LOAD(from + n - 64), d = LOAD(from + n - 32);
    byte *end = to + n;
    for (; n > 128; n -= 128, to += 128, from += 128) {
        __m256i e = LOAD(from), f = LOAD(from + 32), g = LOAD(from + 64), h = LOAD(from + 96);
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
    __m256i a = LOAD(from), b = LOAD(from + 32), c = LOAD(from + 64), d = LOAD(from + 96);
    for (; n > 128; n -= 128) {
        __m256i e = LOAD(from + n - 128), f = LOAD(from + n - 96), g = LOAD(from + n - 64), h = LOAD(from + n - 32);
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

/* Large blocks in pages of 2 MB, where the system leaves that to the program: the first use of every page costs a
 * trap, and 4 KB pages make 500 times as many. The linker sends the C library's own calls here. */

#define LARGE (4ul << 20)
#define ANONYMOUS 0x20
#define ADVISE_HUGE 14

void *__real___mmap(void *at, word n, int may, int kind, int fd, long offset);
int madvise(void *at, word n, int advice);

void *__wrap___mmap(void *at, word n, int may, int kind, int fd, long offset) {
    void *got = __real___mmap(at, n, may, kind, fd, offset);
    if (n >= LARGE && (kind & ANONYMOUS) && got != (void *)-1) madvise(got, n, ADVISE_HUGE);
    return got;
}
