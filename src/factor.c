/* The primes that make up a number of up to 128 bits. Small ones are divided out. What is left is tested as Miller and Rabin do it, and
 * split with Pollard's rho in Brent's form, with products in Montgomery's. All of these are published methods. */

typedef unsigned long word;
typedef unsigned __int128 wide;

/* The upper half of a product of two numbers of 128 bits, and the lower one. */
static wide full(wide a, wide b, wide *low) {
    const word a0 = a, a1 = a >> 64, b0 = b, b1 = b >> 64;
    const wide p = (wide)a0 * b0, q = (wide)a1 * b0, r = (wide)a0 * b1, s = (wide)a1 * b1;
    const wide mid = (p >> 64) + (word)q + (word)r;
    *low = (word)p | mid << 64;
    return s + (q >> 64) + (r >> 64) + (mid >> 64);
}

struct field { wide n, back, one; };

/* a * b / 2^128 modulo n. */
static wide times(const struct field *f, wide a, wide b) {
    if (!(f->n >> 64)) {
        /* With 64 bits the smaller form will do. */
        const word n = f->n, back = f->back;
        const wide t = (wide)(word)a * (word)b;
        const wide m = (wide)(word)((word)t * back) * n;
        const word high = t >> 64, less = m >> 64;
        return high >= less ? high - less : high - less + n;
    }
    wide low, unused;
    const wide high = full(a, b, &low);
    const wide less = full(low * f->back, f->n, &unused);
    return high >= less ? high - less : high - less + f->n;
}

static wide twice(wide a, wide n) { return a >= n - a ? a - (n - a) : a + a; }
static wide plus(wide a, wide b, wide n) { return a >= n - b ? a - (n - b) : a + b; }

static struct field field_of(wide n) {
    struct field f = { n, n, 0 };
    for (int k = 0; k < 6; k++) f.back *= 2 - n * f.back;
    wide one = 1 % n;
    for (int k = 0; k < (n >> 64 ? 128 : 64); k++) one = twice(one, n);
    f.one = one;
    return f;
}

static int prime(wide n) {
    if (n < 2) return 0;
    static const unsigned char small[] = {2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37, 41, 43, 47, 53, 59, 61, 67, 71, 73, 79, 83, 89, 97};
    for (word k = 0; k < sizeof small; k++) if (n % small[k] == 0) return n == small[k];
    const struct field f = field_of(n);
    const wide minus = n - f.one;
    wide d = n - 1;
    int twos = 0;
    while (!(d & 1)) { d >>= 1; twos++; }
    /* The first 13 decide it below 3.3e24; the others leave no doubt that matters. */
    for (word k = 0; k < sizeof small; k++) {
        wide base = 0, x = f.one;
        for (int i = 0; i < small[k]; i++) base = plus(base, f.one, n);
        for (wide e = d; e; e >>= 1) { if (e & 1) x = times(&f, x, base); base = times(&f, base, base); }
        if (x == f.one || x == minus) continue;
        int i = 1;
        for (; i < twos; i++) { x = times(&f, x, x); if (x == minus) break; }
        if (i == twos) return 0;
    }
    return 1;
}

static wide common(wide a, wide b) { while (b) { const wide r = a % b; a = b; b = r; } return a; }

/* A part of a number that is no prime. */
static wide part(wide n) {
    const struct field f = field_of(n);
    for (word c = 1;; c++) {
        wide add = 0, x = f.one, y, q = f.one, g = 1, kept = 0;
        for (word k = 0; k < c; k++) add = plus(add, f.one, n);
        y = x = plus(x, f.one, n);
        for (word r = 1; g == 1; r <<= 1) {
            x = y;
            for (word k = 0; k < r; k++) y = plus(times(&f, y, y), add, n);
            for (word k = 0; k < r && g == 1; k += 128) {
                kept = y;
                for (word i = 0; i < 128 && i < r - k; i++) {
                    y = plus(times(&f, y, y), add, n);
                    q = times(&f, q, x > y ? x - y : y - x);
                }
                g = common(q, n);
            }
        }
        if (g == n) {
            g = 1;
            while (g == 1) {
                kept = plus(times(&f, kept, kept), add, n);
                g = common(x > kept ? x - kept : kept - x, n);
            }
        }
        if (g != n) return g;
    }
}

static int split(wide n, wide *out, int count) {
    if (n == 1) return count;
    if (prime(n)) { out[count] = n; return count + 1; }
    const wide a = part(n);
    return split(n / a, out, split(a, out, count));
}

/* Writes the primes of a number in order, two words for each, the lower first. Answers how many. */
long factor_parts(word low, word high, word *out) {
    wide n = (wide)high << 64 | low, all[128];
    int count = 0;
    if (n < 2) return 0;
    while (!(n & 1)) { all[count++] = 2; n >>= 1; }
    for (word p = 3; p < 5000; p += 2) {
        if (!(n >> 64)) {
            word m = n;
            if (p * p > m) break;
            while (m % p == 0) { all[count++] = p; m /= p; }
            n = m;
        } else while (n % p == 0) { all[count++] = p; n /= p; }
    }
    const int from = count;
    if (n > 1) { if (!(n >> 64) && (word)n < 25000000) all[count++] = n; else count = split(n, all, count); }
    for (int i = from + 1; i < count; i++) for (int k = i; k > from && all[k] < all[k - 1]; k--) { const wide t = all[k]; all[k] = all[k - 1]; all[k - 1] = t; }
    for (int i = 0; i < count; i++) { out[2 * i] = all[i]; out[2 * i + 1] = all[i] >> 64; }
    return count;
}

/* The same for a number of any length, in `m` words, the lowest first. */
static int large_order(const word *a, const word *b, long m) { while (m-- > 0) if (a[m] != b[m]) return a[m] < b[m] ? -1 : 1; return 0; }
static int large_is(const word *a, word v, long m) { for (long i = 1; i < m; i++) if (a[i]) return 0; return a[0] == v; }
static void large_copy(word *to, const word *a, long m) { for (long i = 0; i < m; i++) to[i] = a[i]; }
static word large_less(word *r, const word *a, const word *b, long m) {
    word owed = 0;
    for (long i = 0; i < m; i++) { const wide v = (wide)a[i] - b[i] - owed; r[i] = v; owed = (v >> 64) & 1; }
    return owed;
}
/* r = a + b modulo n */
static void large_plus(word *r, const word *a, const word *b, const word *n, long m) {
    word over = 0;
    for (long i = 0; i < m; i++) { const wide v = (wide)a[i] + b[i] + over; r[i] = v; over = v >> 64; }
    if (over || large_order(r, n, m) >= 0) large_less(r, r, n, m);
}
/* r = a * b / 2^(64 m) modulo n */
static void large_times(word *r, const word *a, const word *b, const word *n, word back, long m) {
    word t[m + 2];
    for (long i = 0; i < m + 2; i++) t[i] = 0;
    for (long i = 0; i < m; i++) {
        wide v = 0;
        for (long k = 0; k < m; k++) { v = (wide)a[i] * b[k] + t[k] + (word)(v >> 64); t[k] = v; }
        v = (wide)t[m] + (word)(v >> 64); t[m] = v; t[m + 1] = v >> 64;
        const word f = t[0] * back;
        v = (wide)f * n[0] + t[0];
        for (long k = 1; k < m; k++) { v = (wide)f * n[k] + t[k] + (word)(v >> 64); t[k - 1] = v; }
        v = (wide)t[m] + (word)(v >> 64); t[m - 1] = v; t[m] = t[m + 1] + (word)(v >> 64);
    }
    if (t[m] || large_order(t, n, m) >= 0) large_less(r, t, n, m); else large_copy(r, t, m);
}
static word large_over(word *a, word by, long m) { word rest = 0; while (m-- > 0) { const wide v = (wide)rest << 64 | a[m]; a[m] = v / by; rest = v % by; } return rest; }
static void large_half(word *a, long m) { for (long i = 0; i < m; i++) a[i] = a[i] >> 1 | (i + 1 < m ? a[i + 1] << 63 : 0); }
/* g = what a and the odd n have in common */
static void large_common(word *g, const word *from, const word *n, long m) {
    word a[m];
    large_copy(a, from, m); large_copy(g, n, m);
    while (!large_is(a, 0, m)) {
        while (!(a[0] & 1)) large_half(a, m);
        if (large_order(a, g, m) < 0) { word t[m]; large_copy(t, a, m); large_copy(a, g, m); large_copy(g, t, m); }
        large_less(a, a, g, m);
    }
}
/* n / by, which leaves nothing */
static void large_part(word *q, const word *n, const word *by, long m) {
    word r[m];
    for (long i = 0; i < m; i++) r[i] = q[i] = 0;
    for (long i = m * 64 - 1; i >= 0; i--) {
        const word over = r[m - 1] >> 63;
        for (long k = m - 1; k > 0; k--) r[k] = r[k] << 1 | r[k - 1] >> 63;
        r[0] = r[0] << 1 | (n[i / 64] >> (i % 64) & 1);
        if (over || large_order(r, by, m) >= 0) { large_less(r, r, by, m); q[i / 64] |= 1UL << (i % 64); }
    }
}
static word large_back(const word *n) { word back = n[0]; for (int k = 0; k < 6; k++) back *= 2 - n[0] * back; return -back; }
/* 2^(64 m) modulo n */
static void large_one(word *r, const word *n, long m) { for (long i = 0; i < m; i++) r[i] = 0; r[0] = 1; for (long i = 0; i < m * 64; i++) large_plus(r, r, r, n, m); }
static int large_prime(const word *n, long m) {
    static const unsigned char small[] = {2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37, 41, 43, 47, 53, 59, 61, 67, 71, 73, 79, 83, 89, 97};
    const word back = large_back(n);
    word one[m], minus[m], d[m], x[m], base[m], e[m];
    large_one(one, n, m); large_less(minus, n, one, m); large_copy(d, n, m); d[0]--;
    long twos = 0;
    while (!(d[0] & 1)) { large_half(d, m); twos++; }
    for (word k = 0; k < sizeof small; k++) {
        for (long i = 0; i < m; i++) base[i] = 0;
        for (int i = 0; i < small[k]; i++) large_plus(base, base, one, n, m);
        large_copy(x, one, m);
        for (large_copy(e, d, m); !large_is(e, 0, m); large_half(e, m)) { if (e[0] & 1) large_times(x, x, base, n, back, m); large_times(base, base, base, n, back, m); }
        if (!large_order(x, one, m) || !large_order(x, minus, m)) continue;
        long i = 1;
        for (; i < twos; i++) { large_times(x, x, x, n, back, m); if (!large_order(x, minus, m)) break; }
        if (i == twos) return 0;
    }
    return 1;
}
static void large_apart(word *r, const word *a, const word *b, long m) { if (large_order(a, b, m) >= 0) large_less(r, a, b, m); else large_less(r, b, a, m); }
static void large_split(word *g, const word *n, long m) {
    const word back = large_back(n);
    word one[m], add[m], x[m], y[m], q[m], kept[m], t[m];
    large_one(one, n, m);
    for (long i = 0; i < m; i++) add[i] = 0;
    for (;;) {
        large_plus(add, add, one, n, m);
        large_plus(y, one, one, n, m); large_copy(q, one, m);
        for (long i = 0; i < m; i++) g[i] = !i;
        for (word r = 1; large_is(g, 1, m); r <<= 1) {
            large_copy(x, y, m);
            for (word k = 0; k < r; k++) { large_times(y, y, y, n, back, m); large_plus(y, y, add, n, m); }
            for (word k = 0; k < r && large_is(g, 1, m); k += 128) {
                large_copy(kept, y, m);
                for (word i = 0; i < 128 && i < r - k; i++) { large_times(y, y, y, n, back, m); large_plus(y, y, add, n, m); large_apart(t, x, y, m); large_times(q, q, t, n, back, m); }
                large_common(g, q, n, m);
            }
        }
        if (!large_order(g, n, m)) do { large_times(kept, kept, kept, n, back, m); large_plus(kept, kept, add, n, m); large_apart(t, x, kept, m); large_common(g, t, n, m); } while (large_is(g, 1, m));
        if (large_order(g, n, m)) return;
    }
}
static long large_show(char *out, const word *a, long m) {
    word v[m]; char d[m * 20 + 1]; long n = 0;
    large_copy(v, a, m);
    do d[n++] = '0' + large_over(v, 10, m); while (!large_is(v, 0, m));
    for (long i = 0; i < n; i++) out[i] = d[n - 1 - i];
    return n;
}
/* Takes the number as its digits and writes its primes in order, each behind a blank. `m` words have to hold it, `work` has room for
 * 4 m + 4 numbers, and `out` for 128 letters a word and 64 more. Answers the length. */
long factor_large(const char *text, long m, word *work, char *out) {
    word n[m]; long size = 0, count = 0, open = 0;
    for (long i = 0; i < m; i++) n[i] = 0;
    for (; *text; text++) { word over = *text - '0'; for (long i = 0; i < m; i++) { const wide v = (wide)n[i] * 10 + over; n[i] = v; over = v >> 64; } }
    for (word p = 2; p < 1 << 17; p += p == 2 ? 1 : p % 6 == 1 ? 4 : 2) {
        for (;;) { word t[m]; large_copy(t, n, m); if (large_over(t, p, m)) break; large_copy(n, t, m); out[size++] = ' '; word one[1] = { p }; size += large_show(out + size, one, 1); }
    }
    if (large_is(n, 1, m)) return size;
    /* Those before `count` are primes, in order, and those behind may be split. */
    large_copy(work, n, m); open = 1;
    while (open > count) {
        word *const a = work + (open - 1) * m;
        /* A shorter number needs less work. */
        long s = m; while (s > 1 && !a[s - 1]) s--;
        if ((s == 1 && a[0] < 1UL << 34) || large_prime(a, s)) {
            word t[m]; large_copy(t, a, m); open--;
            for (long k = open; k > count; k--) large_copy(work + k * m, work + (k - 1) * m, m);
            long at = count++; open++;
            for (; at > 0 && large_order(work + (at - 1) * m, t, m) > 0; at--) large_copy(work + at * m, work + (at - 1) * m, m);
            large_copy(work + at * m, t, m);
            continue;
        }
        word g[m], q[m];
        for (long i = s; i < m; i++) g[i] = q[i] = 0;
        large_split(g, a, s); large_part(q, a, g, s);
        large_copy(a, g, m); large_copy(a + m, q, m); open++;
    }
    for (long k = 0; k < count; k++) { out[size++] = ' '; size += large_show(out + size, work + k * m, m); }
    return size;
}
