/* The numbers of `numfmt`: read, scaled, rounded and shown in the 80 bits that x86-64 calls `long double`. */

typedef unsigned long word;
int snprintf(char *, word, const char *, ...);

/* `from` and `to`: 0 none, 1 auto, 2 si, 3 iec, 4 iec-i. `round`: 0 up, 1 down, 2 from-zero, 3 towards-zero, 4 nearest. `digits` is
 * how many decimals to show, -1 if nobody said. `behind` is set to those the input had. */
struct scale { long from, to, round, digits, from_unit, to_unit, behind, used, many; };

static long double power_of(long double base, long times) { long double v = 1; while (times-- > 0) v *= base; return v; }
static long letter(char c) {
    static const char all[] = "KMGTPEZYRQ";
    if (c == 'k') return 1;
    for (long k = 0; all[k]; k++) if (all[k] == c) return k + 1;
    return 0;
}

/* Reads a number and its suffix. Answers 0, or what is wrong: 1 no number, 2 too large, 3 a suffix that means nothing, 4 one that isn't
 * wanted, 5 a missing `i`. `used` says how much was read. */
static long read_number(struct scale *s, const char *t, long double *out) {
    long at = 0, digits = 0, behind = 0, minus = 0;
    long double v = 0;
    if (t[at] == '-') { minus = 1; at++; }
    const long start = at;
    for (; t[at] >= '0' && t[at] <= '9'; at++) { v = v * 10 + (t[at] - '0'); if (v != 0 && ++digits > 33) return 2; }
    const long whole = at - start;
    if (t[at] == '.') {
        long double part = 0;
        const long from = ++at;
        for (digits = 0; t[at] >= '0' && t[at] <= '9'; at++) { part = part * 10 + (t[at] - '0'); if (part != 0 && ++digits > 33) return 2; }
        behind = at - from;
        if (!behind && t[at] != '.') return 1;
        v += part / power_of(10, behind);
    } else if (!whole) return 1;
    s->used = at;
    s->behind = behind;
    s->many = whole > 18 || digits > 18;
    if (t[at]) {
        while (t[at] == ' ' || t[at] == '\t') at++;
        const long power = letter(t[at]);
        if (!power && t[at]) return 3;
        if (!s->from) return 4;
        if (!power) { s->behind = 0; if (s->from == 4) return 5; *out = minus ? -v : v; return 0; }
        long double base = s->from == 3 || s->from == 4 ? 1024 : 1000;
        at++;
        if (s->from == 1 && t[at] == 'i') { base = 1024; at++; }
        if (s->from == 4) { if (t[at] != 'i') { s->used = at; return 5; } at++; }
        s->used = at;
        s->behind = 0;
        v *= power_of(base, power);
        while (t[at] == ' ' || t[at] == '\t') at++;
        if (t[at]) return 6;
    }
    *out = minus ? -v : v;
    return 0;
}

static long double cut(long double v) {
    if (v >= 0x1p63L || v <= -0x1p63L) return v;
    return (long double)(long)v;
}
static long double whole_up(long double v) { const long double w = cut(v); return w < v ? w + 1 : w; }
static long double whole_down(long double v) { const long double w = cut(v); return w > v ? w - 1 : w; }

static long double rounded(long double v, long how) {
    if (v >= 0x1p63L || v <= -0x1p63L) return v;
    switch (how) {
        case 0: return whole_up(v);
        case 1: return whole_down(v);
        case 2: return v < 0 ? whole_down(v) : whole_up(v);
        case 3: return cut(v);
        default: return v < 0 ? cut(v - 0.5L) : cut(v + 0.5L);
    }
}

/* Converts `text`. Answers the length of what it wrote, or below 0 what is wrong, as above; -7 is for a number that can't be shown
 * without a scale, and then `out` has what the message says of it. */
long scale_number(struct scale *s, const char *text, char *out, word room) {
    long double v;
    const long bad = read_number(s, text, &v);
    if (bad) return -bad;
    if (s->from_unit != 1 || s->to_unit != 1) v = v * s->from_unit / s->to_unit;
    long digits = s->digits >= 0 ? s->digits : s->behind;
    if (!s->to) {
        long double a = v < 0 ? -v : v;
        long power = 0;
        while (a >= 10) { a /= 10; power++; }
        if (power + digits > 18) {
            if (digits) snprintf(out, room, "value/precision too large to be printed: '%Lg/%ld'", v, digits);
            else snprintf(out, room, "value too large to be printed: '%Lg'", v);
            return -7;
        }
        const long double tens = power_of(10, digits);
        v = rounded(v * tens, s->round) / tens;
        return snprintf(out, room, "%.*Lf", (int)digits, v);
    }
    const long double base = s->to == 3 || s->to == 4 ? 1024 : 1000;
    long power = 0;
    if (v >= 1e33L || v <= -1e33L) { snprintf(out, room, "value too large to be printed: '%Lg' (cannot handle values > 999Q)", v); return -8; }
    while ((v < 0 ? -v : v) >= base) { v /= base; power++; }
    long show = 0;
    if (s->digits >= 0) {
        const long most = power * 3 < s->digits ? power * 3 : s->digits;
        const long double tens = power_of(10, most);
        v = rounded(v * tens, s->round) / tens;
        if ((v < 0 ? -v : v) >= base) { v /= base; power++; }
        show = s->digits;
    } else {
        if ((v < 0 ? -v : v) < 10) v = rounded(v * 10, s->round) / 10; else v = rounded(v, s->round);
        if ((v < 0 ? -v : v) >= base) { v /= base; power++; }
        const long double a = v < 0 ? -v : v;
        show = v != 0 && a < 10 && power > 0;
    }
    long n = snprintf(out, room, "%.*Lf", (int)show, v);
    if (power > 0) {
        // Rounding can lead past the last letter.
        if (power > 10) n += snprintf(out + n, room - n, "(error)");
        else out[n++] = power == 1 && s->to != 3 && s->to != 4 ? 'k' : "KMGTPEZYRQ"[power - 1];
        if (s->to == 4) out[n++] = 'i';
    }
    return n;
}
