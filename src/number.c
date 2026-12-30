/* Numbers with a fraction, as `printf` and `seq` read and show them: in the 80 bits that x86-64 calls `long double`.
 * Reading and showing them exactly is the C library's work. Only `%a` is done here, because the libraries differ in how
 * they place its first digit: the ones on Linux desktops put four bits in front of the point. */

typedef unsigned long word;
long double strtold(const char *, char **);
int snprintf(char *, word, const char *, ...);
int *__errno_location(void);

/* Reads the number at the start of `text`. `told` gets how many bytes it took and the error. */
static long double number_read(const char *text, long *told) {
    char *end;
    *__errno_location() = 0;
    const long double v = strtold(text, &end);
    told[0] = end - text;
    told[1] = *__errno_location();
    return v;
}

/* Shows the number in `text` as `form` says, which has one conversion with an `L`. Answers how long it is, though it
 * may not have fit into `room`. */
long number_show(char *out, word room, const char *form, const char *text, long *told) {
    return snprintf(out, room, form, number_read(text, told));
}

/* `0xc.ccdp-7` without sign, with `digits` behind the point or, below 0, as many as it takes. Answers the length, or 0
 * for what isn't finite. `told[2]` says whether the number is below 0. */
static long hex(char *out, long double v, long digits, long point, long *told) {
    union { long double v; struct { word low; unsigned short high; } bits; } n;
    n.v = v;
    told[2] = n.bits.high >> 15;
    long power = n.bits.high & 0x7fff;
    word m = n.bits.low;
    if (power == 0x7fff) return 0;
    if (m) { if (!power) power = 1; while (!(m >> 63)) { m <<= 1; power--; } power -= 16383 + 3; } else power = 0;
    long shown = digits < 0 || digits > 15 ? 15 : digits;
    word carry = 0;
    if (shown < 15) {
        const long drop = 60 - 4 * shown;
        const word rest = m & (((word)1 << drop) - 1), half = (word)1 << (drop - 1);
        m >>= drop;
        if (rest > half || (rest == half && (m & 1))) m++;
        carry = shown < 15 && (m >> (4 * shown)) >> 4;
        if (carry) { m >>= 4; power += 4; }
        m <<= drop;
    }
    if (digits < 0) while (shown && !(m >> (60 - 4 * shown) & 15)) shown--;
    char *at = out;
    *at++ = '0';
    *at++ = 'x';
    *at++ = "0123456789abcdef"[m >> 60];
    if (shown || digits > 0 || point) *at++ = '.';
    for (long k = 1; k <= shown; k++) *at++ = "0123456789abcdef"[m >> (60 - 4 * k) & 15];
    told[3] = digits > 15 ? digits - 15 : 0; /* zeros to put here */
    told[4] = at - out;
    return at - out + snprintf(at, 16, "p%+ld", power);
}

long number_hex(char *out, const char *text, long digits, long point, long *told) { return hex(out, number_read(text, told), digits, point, told); }

/* What a text is: 0 for no number, 1 for one, 2 for `nan`, 3 for one without end and 4 for 0. */
long number_kind(const char *text) {
    long told[2];
    const long double v = number_read(text, told);
    if (!told[0] || text[told[0]] || (told[1] && (v > 1 || v < -1))) return 0;
    return v != v ? 2 : v - v != 0 ? 3 : v == 0 ? 4 : 1;
}

/* Fills `out` with numbers for `seq`: `first` and on by `step`, from the one at `told[0]` on, each as `form` says and behind `gap`,
 * but the very first. Answers how much there is; `told[1]` is 1 after the last one. Rounding may leave what should be `last` just past
 * it; it counts as long as it looks the same. */
long number_row(char *out, word room, const char *first, const char *step, const char *last, const char *form, const char *gap, word wide, long *told) {
    const long double a = strtold(first, 0), by = strtold(step, 0), to = strtold(last, 0);
    long at = 0;
    for (;; told[0]++) {
        const long double x = told[0] ? a + told[0] * by : a;
        const int past = by < 0 ? x < to : to < x;
        char *const from = out + at + (told[0] ? wide : 0);
        long n;
        if (from >= out + room) break;
        n = snprintf(from, out + room - from, form, x);
        if (from + n >= out + room) { if (!at) told[1] = 2; break; } /* no room for a single one */
        if (past) {
            /* `told[2]` is where the number begins. */
            char was[512];
            word m = 0;
            snprintf(was, sizeof was, form, a + (told[0] - 1) * by);
            while (was[m] && was[m] == from[m]) m++;
            told[1] = 1;
            if (!told[0] || (!was[m] && !from[m]) || strtold(from + told[2], 0) != to) break;
        }
        if (told[0]) for (word k = 0; k < wide; k++) out[at + k] = gap[k];
        at = from + n - out;
        if (past) break;
    }
    return at;
}

float strtof(const char *, char **);
double strtod(const char *, char **);

/* The shortest decimals that are read back as the same number, from the bytes of a `float` (4), a `double` (8), a `long
 * double` (16), or of half a `float` in two ways: as IEEE has it (2) or as its upper half (3). */
long number_short(char *out, word room, const unsigned char *bytes, long kind) {
    union { unsigned char b[16]; unsigned u; float f; double d; long double l; } n = {{0}};
    for (long k = 0; k < (kind < 4 ? 2 : kind); k++) n.b[k] = bytes[k];
    if (kind == 3) n.u <<= 16;
    if (kind == 2) {
        const unsigned half = n.u, sign = half >> 15 << 31, power = half >> 10 & 31, rest = half & 1023;
        if (power == 31) n.u = sign | 0x7f800000 | rest << 13;
        else if (power) n.u = sign | (power + 112) << 23 | rest << 13;
        else { n.f = rest * 0x1p-24f; n.u |= sign; }
    }
    long size = 0;
    if (kind < 8) {
        const float v = n.f, a = v < 0 ? -v : v;
        for (int p = a < 0x1p-126f ? 1 : 6; ; p++) { size = snprintf(out, room, "%.*g", p, (double)v); if (p >= 9 || strtof(out, 0) == v) break; }
    } else if (kind == 8) {
        const double v = n.d, a = v < 0 ? -v : v;
        for (int p = a < 0x1p-1022 ? 1 : 15; ; p++) { size = snprintf(out, room, "%.*g", p, v); if (p >= 17 || strtod(out, 0) == v) break; }
    } else {
        const long double v = n.l, a = v < 0 ? -v : v;
        for (int p = a < 0x1p-16382L ? 1 : 18; ; p++) { size = snprintf(out, room, "%.*Lg", p, v); if (p >= 21 || strtold(out, 0) == v) break; }
    }
    return size;
}

/* The number as billionths, rounded up, or all ones for more than fit. */
word number_nanos(const char *text) {
    const long double v = strtold(text, 0) * 1e9L;
    if (v >= 0x1p63L) return ~(word)0;
    const word n = (word)v;
    return n < v ? n + 1 : n;
}
