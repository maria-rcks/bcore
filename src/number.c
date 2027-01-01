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
    long double v = strtold(text, &end);
    /* musl forgets the sign of what is no number. */
    if (v != v) {
        const char *at = text;
        while (*at == ' ' || (*at >= 9 && *at <= 13)) at++;
        if (*at == '-') v = __builtin_copysignl(v, -1.0L);
    }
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

/* The fewest digits from 18 on that read back as `v`, as `%Lg` writes them. The library gives 36 digits once, and whether fewer do
 * is told by exact numbers: half the distance to the next one is v / 2m, with m the 64 bits of v. 0 where that leaves a doubt. */
static long brief(char *out, word room, long double v) {
    union { long double v; struct { word low; unsigned short high; } bits; } n;
    n.v = v;
    const word m = n.bits.low;
    const int power = n.bits.high & 0x7fff;
    if (!power || power == 0x7fff || m <= (word)1 << 63) return 0;
    char t[64];
    const int minus = n.bits.high >> 15;
    if (snprintf(t, sizeof t, "%.35Le", minus ? -v : v) > 50) return 0;
    unsigned __int128 all = t[0] - '0', unit = 1;
    for (int k = 2; k < 37; k++) all = all * 10 + (t[k] - '0');
    int ten = 0;
    for (const char *e = t + 39; *e; e++) ten = ten * 10 + (*e - '0');
    if (t[38] == '-') ten = -ten;
    /* What the last of 18 digits counts. */
    for (int k = 0; k < 18; k++) unit *= 10;
    for (int p = 18; p <= 21; p++, unit /= 10) {
        const unsigned __int128 rest = all % unit;
        /* So near to the middle, the digits that were left out decide. */
        if (rest + 1 >= unit / 2 && rest <= unit / 2 + 1) return 0;
        const int up = rest > unit / 2;
        const unsigned __int128 off = up ? unit - rest : rest;
        const unsigned __int128 far = off * m * 2, doubt = (unsigned __int128)m * 4;
        if (p < 21) { if (far > all + doubt) continue; if (far + doubt > all) return 0; }
        unsigned __int128 d = all / unit + up;
        char digits[24]; int count = p;
        for (int k = p - 1; k >= 0; k--) { digits[k] = '0' + (int)(d % 10); d /= 10; }
        if (d) { for (int k = p - 1; k > 0; k--) digits[k] = digits[k - 1]; digits[0] = '1'; ten++; }
        while (count > 1 && digits[count - 1] == '0') count--;
        long at = 0;
        if (minus) out[at++] = '-';
        if (ten < -4 || ten >= p) {
            out[at++] = digits[0];
            if (count > 1) { out[at++] = '.'; for (int k = 1; k < count; k++) out[at++] = digits[k]; }
            out[at++] = 'e'; out[at++] = ten < 0 ? '-' : '+';
            const int e = ten < 0 ? -ten : ten;
            for (int by = e >= 1000 ? 1000 : e >= 100 ? 100 : 10; by; by /= 10) out[at++] = '0' + e / by % 10;
        } else if (ten < 0) {
            out[at++] = '0'; out[at++] = '.';
            for (int k = -1; k > ten; k--) out[at++] = '0';
            for (int k = 0; k < count; k++) out[at++] = digits[k];
        } else {
            for (int k = 0; k <= ten || k < count; k++) { if (k == ten + 1) out[at++] = '.'; out[at++] = k < count ? digits[k] : '0'; }
        }
        out[at] = 0;
        return at;
    }
    return 0;
}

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
        if (!(size = brief(out, room, v))) for (int p = a < 0x1p-16382L ? 1 : 18; ; p++) { size = snprintf(out, room, "%.*Lg", p, v); if (p >= 21 || strtold(out, 0) == v) break; }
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

/* Orders numbers as `sort -g` does. `out` gets two words that compare as the numbers do, 0 and 0 for a text that isn't one, and how
 * many bytes belong to the number, blanks in front of it included. */
void *malloc(word);
void free(void *);
void number_order(const char *text, word n, word *out) {
    static const long double tens[28] = {1e0L, 1e1L, 1e2L, 1e3L, 1e4L, 1e5L, 1e6L, 1e7L, 1e8L, 1e9L, 1e10L, 1e11L, 1e12L, 1e13L, 1e14L,
        1e15L, 1e16L, 1e17L, 1e18L, 1e19L, 1e20L, 1e21L, 1e22L, 1e23L, 1e24L, 1e25L, 1e26L, 1e27L};
    union { long double v; struct { word low; unsigned short high; } bits; } x;
    word i = 0, m = 0, digits = 0, behind = 0;
    int minus = 0, point = 0;
    out[0] = out[1] = out[2] = 0;
    while (i < n && (text[i] == ' ' || (text[i] >= 9 && text[i] <= 13))) i++;
    const word start = i;
    if (i < n && (text[i] == '-' || text[i] == '+')) minus = text[i++] == '-';
    /* Most are short decimals. Those are exact, but for the one division, which rounds as reading them would. */
    const int hex = i + 1 < n && text[i] == '0' && (text[i + 1] | 32) == 'x';
    for (; i < n && digits < 19; i++) {
        if (text[i] >= '0' && text[i] <= '9') { m = m * 10 + (text[i] - '0'); digits++; behind += point; }
        else if (text[i] == '.' && !point) point = 1;
        else break;
    }
    if (digits && !hex && (i == n || (digits < 19 && (text[i] | 32) != 'e'))) {
        x.v = (long double)m;
        if (behind) x.v /= tens[behind];
        if (minus) x.v = -x.v;
        out[2] = i;
    } else {
        char room[256], *copy = room, *end;
        word k = start;
        /* `nan(abc)` is the longest way to write a number that has other signs in it. */
        while (k < n && ((text[k] >= '0' && text[k] <= '9') || ((text[k] | 32) >= 'a' && (text[k] | 32) <= 'z') || text[k] == '.' || text[k] == '+' || text[k] == '-' || text[k] == '(' || text[k] == ')' || text[k] == '_')) k++;
        const word size = k - start;
        if (!size) return;
        if (size >= sizeof room) copy = malloc(size + 1);
        for (k = 0; k < size; k++) copy[k] = text[start + k];
        copy[size] = 0;
        x.v = strtold(copy, &end);
        const word used = end - copy;
        if (copy != room) free(copy);
        if (!used) return;
        out[2] = start + used;
    }
    if (x.v != x.v) { out[0] = 1; out[1] = text[start] != '-'; return; }
    if (x.v == 0) { out[0] = 1ul << 63; return; }
    /* The sign, 15 bits of exponent and the upper 47 of the digits, then the rest. */
    const word high = (word)(x.bits.high & 0x7fff) << 47 | x.bits.low >> 17, low = x.bits.low & 0x1ffff;
    if (x.bits.high >> 15) { out[0] = (1ul << 63) - high; out[1] = 0x1ffff - low; }
    else { out[0] = (1ul << 63) + high; out[1] = low; }
}
