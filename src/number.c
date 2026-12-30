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
long number_hex(char *out, const char *text, long digits, long point, long *told) {
    union { long double v; struct { word low; unsigned short high; } bits; } n;
    n.v = number_read(text, told);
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
