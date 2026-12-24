/* Checksums of large files: reading ahead while the last block is summed, and MD5 and SHA-512 at least as fast
 * as the original's. Written from RFC 1321 and FIPS 180-4. */

#include <immintrin.h>

typedef unsigned long word;
typedef unsigned half;
typedef unsigned char byte;
typedef half half_at __attribute__((aligned(1), may_alias));

/* Reading ahead. A second thread fills two blocks in turns. It makes its system calls itself and uses nothing of the C
 * library, whose variables are made for one thread here. */

/* The C library's `clone` refuses to make threads, so this is what it calls itself. */
int __clone(int (*run)(void *), void *stack, int flags, void *with, ...);
int sched_getaffinity(int pid, word size, void *set);

static struct {
    /* Odd while block number `turn / 2` is full, and even while it is to be filled. */
    int turn[2];
    long size[2];
    byte *at[2];
    word room;
    int fd, id;
    unsigned next;
} ahead;
static byte ahead_stack[8192] __attribute__((aligned(16)));

static long ahead_call(long number, long a, long b, long c, long d) {
    long result;
    register long fourth __asm__("r10") = d;
    __asm__ volatile("syscall" : "=a"(result) : "a"(number), "D"(a), "S"(b), "d"(c), "r"(fourth) : "rcx", "r11", "memory");
    return result;
}

static void ahead_wait(int *at, int want) {
    for (int i = 0; i < 100; i++) {
        if (__atomic_load_n(at, __ATOMIC_ACQUIRE) == want) return;
        _mm_pause();
    }
    for (int now; (now = __atomic_load_n(at, __ATOMIC_ACQUIRE)) != want;) ahead_call(202, (long)at, 128, now, 0); /* futex, wait */
}

static void ahead_tell(int *at, int now) {
    __atomic_store_n(at, now, __ATOMIC_RELEASE);
    ahead_call(202, (long)at, 129, 1, 0); /* futex, wake */
}

static int ahead_run(void *none) {
    (void)none;
    for (unsigned k = 0;; k++) {
        unsigned i = k % 2;
        ahead_wait(&ahead.turn[i], (int)(k / 2 * 2));
        long n;
        do n = ahead_call(0, ahead.fd, (long)ahead.at[i], (long)ahead.room, 0); while (n == -4); /* read, EINTR */
        ahead.size[i] = n;
        ahead_tell(&ahead.turn[i], (int)(k / 2 * 2 + 1));
        if (n <= 0) return 0;
    }
}

/* Starts reading `fd` into two blocks of `room` bytes. Answers 0 if there is no second processor or thread to be had. */
int ahead_start(int fd, byte *both, word room) {
    word set[128] = {0};
    int many = 0;
    int got = sched_getaffinity(0, sizeof set, set);
    for (int i = 0; got >= 0 && i < 128; i++) many += __builtin_popcountl(set[i]);
    if (many < 2) return 0;
    ahead.turn[0] = ahead.turn[1] = 0;
    ahead.at[0] = both;
    ahead.at[1] = both + room;
    ahead.room = room;
    ahead.fd = fd;
    ahead.next = 0;
    /* CLONE_VM, FS, FILES, SIGHAND, THREAD, SYSVSEM, PARENT_SETTID, CHILD_CLEARTID */
    return __clone(ahead_run, ahead_stack + sizeof ahead_stack, 0x100 | 0x200 | 0x400 | 0x800 | 0x10000 | 0x40000 | 0x100000 | 0x200000, 0, &ahead.id, 0, &ahead.id) > 0;
}

/* Gives back the block before and waits for the next, which is in the first and the second in turns. `both` tells
 * the compiler what changes. Answers how much it holds, 0 at the end, or the error's number below 0. */
long ahead_next(byte *both) {
    unsigned k = ahead.next++, i = k % 2;
    (void)both;
    if (k) ahead_tell(&ahead.turn[1 - i], (int)((k - 1) / 2 * 2 + 2));
    ahead_wait(&ahead.turn[i], (int)(k / 2 * 2 + 1));
    long n = ahead.size[i];
    /* The thread has ended or is about to. Its stack is needed again for the next file. */
    if (n <= 0) for (int id; (id = __atomic_load_n(&ahead.id, __ATOMIC_ACQUIRE));) ahead_call(202, (long)&ahead.id, 0, id, 0);
    return n;
}

/* MD5. The second function, (b & d) | (c & ~d), has no bit in both halves, so they can be added one after the other,
 * and only one of them has to wait for `b`. */

#define ROL(x, n) ((x) << (n) | (x) >> (32 - (n)))
#define M(k) (((const half_at *)p)[k])
/* Keeps the compiler from regrouping a sum. What was worked out last has to be added last, or every step waits for it
 * longer. */
#define STAY(x) __asm__("" : "+r"(x))
#define F(a, b, c, d, k, s, t) { half u = c ^ d; a += M(k) + t; STAY(a); u &= b; u ^= d; a += u; a = ROL(a, s); a += b; }
#define G(a, b, c, d, k, s, t) { half u = d & b; a += M(k) + t; STAY(a); a += ~d & c; STAY(a); a += u; a = ROL(a, s); a += b; }
#define H(a, b, c, d, k, s, t) { half u = c ^ d; a += M(k) + t; STAY(a); STAY(u); a += u ^ b; a = ROL(a, s); a += b; }
#define I(a, b, c, d, k, s, t) { half u = ~d; a += M(k) + t; STAY(a); STAY(u); a += (u | b) ^ c; a = ROL(a, s); a += b; }
#define FOUR(X, k0, k1, k2, k3, s0, s1, s2, s3, t0, t1, t2, t3) \
    X(a, b, c, d, k0, s0, t0) X(d, a, b, c, k1, s1, t1) X(c, d, a, b, k2, s2, t2) X(b, c, d, a, k3, s3, t3)

#define MD5_STEPS \
    FOUR(F, 0, 1, 2, 3, 7, 12, 17, 22, 0xd76aa478, 0xe8c7b756, 0x242070db, 0xc1bdceee) \
    FOUR(F, 4, 5, 6, 7, 7, 12, 17, 22, 0xf57c0faf, 0x4787c62a, 0xa8304613, 0xfd469501) \
    FOUR(F, 8, 9, 10, 11, 7, 12, 17, 22, 0x698098d8, 0x8b44f7af, 0xffff5bb1, 0x895cd7be) \
    FOUR(F, 12, 13, 14, 15, 7, 12, 17, 22, 0x6b901122, 0xfd987193, 0xa679438e, 0x49b40821) \
    FOUR(G, 1, 6, 11, 0, 5, 9, 14, 20, 0xf61e2562, 0xc040b340, 0x265e5a51, 0xe9b6c7aa) \
    FOUR(G, 5, 10, 15, 4, 5, 9, 14, 20, 0xd62f105d, 0x02441453, 0xd8a1e681, 0xe7d3fbc8) \
    FOUR(G, 9, 14, 3, 8, 5, 9, 14, 20, 0x21e1cde6, 0xc33707d6, 0xf4d50d87, 0x455a14ed) \
    FOUR(G, 13, 2, 7, 12, 5, 9, 14, 20, 0xa9e3e905, 0xfcefa3f8, 0x676f02d9, 0x8d2a4c8a) \
    FOUR(H, 5, 8, 11, 14, 4, 11, 16, 23, 0xfffa3942, 0x8771f681, 0x6d9d6122, 0xfde5380c) \
    FOUR(H, 1, 4, 7, 10, 4, 11, 16, 23, 0xa4beea44, 0x4bdecfa9, 0xf6bb4b60, 0xbebfbc70) \
    FOUR(H, 13, 0, 3, 6, 4, 11, 16, 23, 0x289b7ec6, 0xeaa127fa, 0xd4ef3085, 0x04881d05) \
    FOUR(H, 9, 12, 15, 2, 4, 11, 16, 23, 0xd9d4d039, 0xe6db99e5, 0x1fa27cf8, 0xc4ac5665) \
    FOUR(I, 0, 7, 14, 5, 6, 10, 15, 21, 0xf4292244, 0x432aff97, 0xab9423a7, 0xfc93a039) \
    FOUR(I, 12, 3, 10, 1, 6, 10, 15, 21, 0x655b59c3, 0x8f0ccc92, 0xffeff47d, 0x85845dd1) \
    FOUR(I, 8, 15, 6, 13, 6, 10, 15, 21, 0x6fa87e4f, 0xfe2ce6e0, 0xa3014314, 0x4e0811a1) \
    FOUR(I, 4, 11, 2, 9, 6, 10, 15, 21, 0xf7537e82, 0xbd3af235, 0x2ad7d2bb, 0xeb86d391)

static void md5_blocks(half *h, const byte *p, word n) {
    half a = h[0], b = h[1], c = h[2], d = h[3];
    for (; n; n--, p += 64) {
        const half a0 = a, b0 = b, c0 = c, d0 = d;
        MD5_STEPS
        a += a0; b += b0; c += c0; d += d0;
    }
    h[0] = a; h[1] = b; h[2] = c; h[3] = d;
}

/* A sum in progress, and what didn't fill a block yet. Blood keeps it as 11 words. */
struct md5 { half h[4]; word size; byte rest[64]; };

void *memcpy(void *restrict to, const void *restrict from, word n);

void md5_start(struct md5 *m) {
    *m = (struct md5){{0x67452301, 0xefcdab89, 0x98badcfe, 0x10325476}, 0, {0}};
}

void md5_more(struct md5 *m, const byte *p, word n) {
    word had = m->size % 64;
    m->size += n;
    if (had) {
        word take = n < 64 - had ? n : 64 - had;
        memcpy(m->rest + had, p, take);
        if (had + take < 64) return;
        md5_blocks(m->h, m->rest, 1);
        p += take;
        n -= take;
    }
    md5_blocks(m->h, p, n / 64);
    memcpy(m->rest, p + n / 64 * 64, n % 64);
}

void md5_finish(struct md5 *m, byte *sum) {
    static const byte pad[64] = {0x80};
    word bits = m->size * 8, had = m->size % 64;
    md5_more(m, pad, (had < 56 ? 56 : 120) - had);
    md5_more(m, (const byte *)&bits, 8);
    memcpy(sum, m->h, 16);
}

/* SHA-512, and SHA-384 with other first values, for a processor with AVX-512. */

#define WIDE __attribute__((target("avx512f,avx512vl")))
#define STAYV(x) __asm__("" : "+v"(x))
#define ROR(x, n) ((x) >> (n) | (x) << (64 - (n)))

/* The bits after the point in the cube roots of the first 80 primes. */
static const word sha_keys[80] = {
    0x428a2f98d728ae22, 0x7137449123ef65cd, 0xb5c0fbcfec4d3b2f, 0xe9b5dba58189dbbc, 0x3956c25bf348b538, 0x59f111f1b605d019, 0x923f82a4af194f9b, 0xab1c5ed5da6d8118,
    0xd807aa98a3030242, 0x12835b0145706fbe, 0x243185be4ee4b28c, 0x550c7dc3d5ffb4e2, 0x72be5d74f27b896f, 0x80deb1fe3b1696b1, 0x9bdc06a725c71235, 0xc19bf174cf692694,
    0xe49b69c19ef14ad2, 0xefbe4786384f25e3, 0x0fc19dc68b8cd5b5, 0x240ca1cc77ac9c65, 0x2de92c6f592b0275, 0x4a7484aa6ea6e483, 0x5cb0a9dcbd41fbd4, 0x76f988da831153b5,
    0x983e5152ee66dfab, 0xa831c66d2db43210, 0xb00327c898fb213f, 0xbf597fc7beef0ee4, 0xc6e00bf33da88fc2, 0xd5a79147930aa725, 0x06ca6351e003826f, 0x142929670a0e6e70,
    0x27b70a8546d22ffc, 0x2e1b21385c26c926, 0x4d2c6dfc5ac42aed, 0x53380d139d95b3df, 0x650a73548baf63de, 0x766a0abb3c77b2a8, 0x81c2c92e47edaee6, 0x92722c851482353b,
    0xa2bfe8a14cf10364, 0xa81a664bbc423001, 0xc24b8b70d0f89791, 0xc76c51a30654be30, 0xd192e819d6ef5218, 0xd69906245565a910, 0xf40e35855771202a, 0x106aa07032bbd1b8,
    0x19a4c116b8d2d0c8, 0x1e376c085141ab53, 0x2748774cdf8eeb99, 0x34b0bcb5e19b48a8, 0x391c0cb3c5c95a63, 0x4ed8aa4ae3418acb, 0x5b9cca4f7763e373, 0x682e6ff3d6b2b8a3,
    0x748f82ee5defb2fc, 0x78a5636f43172f60, 0x84c87814a1f0ab72, 0x8cc702081a6439ec, 0x90befffa23631e28, 0xa4506cebde82bde9, 0xbef9a3f7b2c67915, 0xc67178f2e372532b,
    0xca273eceea26619c, 0xd186b8c721c0c207, 0xeada7dd6cde0eb1e, 0xf57d4f7fee6ed178, 0x06f067aa72176fba, 0x0a637dc5a2c898a6, 0x113f9804bef90dae, 0x1b710b35131c471b,
    0x28db77f523047d84, 0x32caab7b40c72493, 0x3c9ebe0a15c9bebc, 0x431d67c49c100d4c, 0x4cc5d4becb3e42b6, 0x597f299cfc657e2a, 0x5fcb6fab3ad6faec, 0x6c44198c4a475817,
};

/* Whether the processor and the system have AVX-512 with its short registers. */
int sum_wide(void) {
    half a = 7, b, c = 0, d, low, high;
    __asm__ volatile("cpuid" : "+a"(a), "=b"(b), "+c"(c), "=d"(d));
    __asm__ volatile("xgetbv" : "=a"(low), "=d"(high) : "c"(0));
    return (b >> 16 & 1) && b >> 31 && (low & 0xe6) == 0xe6;
}

/* Two words of the schedule for each of two blocks, from the 16 words before. */
WIDE static inline __attribute__((always_inline)) __m256i sha_next(const __m256i *w, int k) {
    __m256i w0 = w[k & 7], w1 = w[(k + 1) & 7], w4 = w[(k + 4) & 7], w5 = w[(k + 5) & 7], w7 = w[(k + 7) & 7];
    __m256i x = _mm256_alignr_epi8(w1, w0, 8), y = _mm256_alignr_epi8(w5, w4, 8);
    __m256i s0 = _mm256_ternarylogic_epi64(_mm256_ror_epi64(x, 1), _mm256_ror_epi64(x, 8), _mm256_srli_epi64(x, 7), 0x96);
    __m256i s1 = _mm256_ternarylogic_epi64(_mm256_ror_epi64(w7, 19), _mm256_ror_epi64(w7, 61), _mm256_srli_epi64(w7, 6), 0x96);
    return _mm256_add_epi64(_mm256_add_epi64(w0, y), _mm256_add_epi64(s0, s1));
}

/* The schedules of two blocks with the keys added, two words of one block and two of the other in turns. */
WIDE static void sha_plan(const byte *p, const byte *q, word *x) {
    const __m256i swap = _mm256_setr_epi8(7, 6, 5, 4, 3, 2, 1, 0, 15, 14, 13, 12, 11, 10, 9, 8, 7, 6, 5, 4, 3, 2, 1, 0, 15, 14, 13, 12, 11, 10, 9, 8);
    __m256i w[8];
#pragma clang loop unroll(full)
    for (int k = 0; k < 40; k++) {
        __m256i v = k < 8 ? _mm256_shuffle_epi8(_mm256_inserti128_si256(_mm256_castsi128_si256(_mm_loadu_si128((const __m128i *)(p + k * 16))), _mm_loadu_si128((const __m128i *)(q + k * 16)), 1), swap) : sha_next(w, k);
        w[k & 7] = v;
        _mm256_store_si256((__m256i *)(x + 4 * k), _mm256_add_epi64(v, _mm256_broadcastsi128_si256(_mm_loadu_si128((const __m128i *)(sha_keys + 2 * k)))));
    }
}

/* A round has 22 steps for the integer units, of which many processors have only four. So only the half that makes the
 * new `e` runs there, and the half that makes the new `a` runs in the vector units. They need each other's values only
 * four rounds later. `h` becomes the new `e`, and `d` the new `a`, which is e - d + the majority + the turned a. */
#define SPLIT(a, b, c, d, e, f, g, h, at) { \
    h += (word)_mm_cvtsi128_si64(_mm_add_epi64(d, _mm_loadu_si128((const __m128i *)(at)))); STAY(h); h += ~e & g; STAY(h); h += e & f; STAY(h); \
    word u = ROR(e, 14) ^ ROR(e, 18); STAY(u); h += u ^ ROR(e, 41); STAY(h); \
    d = _mm_sub_epi64(_mm_cvtsi64_si128((long long)h), d); STAYV(d); d = _mm_add_epi64(d, _mm_ternarylogic_epi64(a, b, c, 0xe8)); STAYV(d); \
    d = _mm_add_epi64(d, _mm_ternarylogic_epi64(_mm_ror_epi64(a, 28), _mm_ror_epi64(a, 34), _mm_ror_epi64(a, 39), 0x96)); STAYV(d); }

WIDE static __attribute__((noinline)) void sha_rounds(word *s, const word *x) {
    __m128i a = _mm_cvtsi64_si128((long long)s[0]), b = _mm_cvtsi64_si128((long long)s[1]), c = _mm_cvtsi64_si128((long long)s[2]), d = _mm_cvtsi64_si128((long long)s[3]);
    word e = s[4], f = s[5], g = s[6], h = s[7];
    for (const word *end = x + 160; x != end; x += 16) {
        SPLIT(a, b, c, d, e, f, g, h, x) SPLIT(d, a, b, c, h, e, f, g, x + 1)
        SPLIT(c, d, a, b, g, h, e, f, x + 4) SPLIT(b, c, d, a, f, g, h, e, x + 5)
        SPLIT(a, b, c, d, e, f, g, h, x + 8) SPLIT(d, a, b, c, h, e, f, g, x + 9)
        SPLIT(c, d, a, b, g, h, e, f, x + 12) SPLIT(b, c, d, a, f, g, h, e, x + 13)
    }
    s[0] += (word)_mm_cvtsi128_si64(a); s[1] += (word)_mm_cvtsi128_si64(b); s[2] += (word)_mm_cvtsi128_si64(c); s[3] += (word)_mm_cvtsi128_si64(d);
    s[4] += e; s[5] += f; s[6] += g; s[7] += h;
}

WIDE static void sha_blocks(word *s, const byte *p, word n) {
    /* The last word is read together with the one behind it. */
    word x[164] __attribute__((aligned(32)));
    for (; n; n -= 2, p += 256) {
        sha_plan(p, n > 1 ? p + 128 : p, x);
        sha_rounds(s, x);
        if (n == 1) return;
        sha_rounds(s, x + 2);
    }
}

/* A sum in progress. Blood keeps it as 25 words. */
struct sha { word h[8], size; byte rest[128]; };

void sha512_start(struct sha *m, int short_one) {
    static const word first[2][8] = {
        {0x6a09e667f3bcc908, 0xbb67ae8584caa73b, 0x3c6ef372fe94f82b, 0xa54ff53a5f1d36f1, 0x510e527fade682d1, 0x9b05688c2b3e6c1f, 0x1f83d9abfb41bd6b, 0x5be0cd19137e2179},
        {0xcbbb9d5dc1059ed8, 0x629a292a367cd507, 0x9159015a3070dd17, 0x152fecd8f70e5939, 0x67332667ffc00b31, 0x8eb44a8768581511, 0xdb0c2e0d64f98fa7, 0x47b5481dbefa4fa4}};
    memcpy(m->h, first[short_one], 64);
    m->size = 0;
}

void sha512_more(struct sha *m, const byte *p, word n) {
    word had = m->size % 128;
    m->size += n;
    if (had) {
        word take = n < 128 - had ? n : 128 - had;
        memcpy(m->rest + had, p, take);
        if (had + take < 128) return;
        sha_blocks(m->h, m->rest, 1);
        p += take;
        n -= take;
    }
    sha_blocks(m->h, p, n / 128);
    memcpy(m->rest, p + n / 128 * 128, n % 128);
}

void sha512_finish(struct sha *m, byte *sum, word n) {
    static const byte pad[128] = {0x80};
    /* No file has 2^61 bytes, so the upper half of the length is 0. */
    word bits[2] = {0, __builtin_bswap64(m->size * 8)}, had = m->size % 128;
    sha512_more(m, pad, (had < 112 ? 112 : 240) - had);
    sha512_more(m, (const byte *)bits, 16);
    for (int i = 0; i < 8; i++) m->h[i] = __builtin_bswap64(m->h[i]);
    memcpy(sum, m->h, n);
}
