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
