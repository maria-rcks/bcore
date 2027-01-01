/* Deflate after RFC 1951, for zip and unzip: from one file to another in pieces, so that no size in an archive decides how
 * much memory is taken. All that comes in is checked, for an archive can hold anything. */
#include <errno.h>
#include <stddef.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;
typedef uint64_t u64;

enum { ROOM = 65536, WINDOW = 32768 };
/* What a call answers besides 0. Errors of the system are negative. */
enum { BAD_DATA = 1, BAD_END = 2, BAD_SIZE = 3 };

static u32 crc_of[8][256];

static u32 crc_more(u32 crc, const u8 *d, u64 n) {
    if (!crc_of[0][1]) {
        for (u32 i = 0; i < 256; i++) { u32 c = i; for (int k = 0; k < 8; k++) c = c >> 1 ^ (c & 1 ? 0xedb88320u : 0); crc_of[0][i] = c; }
        for (int t = 1; t < 8; t++) for (int i = 0; i < 256; i++) crc_of[t][i] = crc_of[t - 1][i] >> 8 ^ crc_of[0][crc_of[t - 1][i] & 255];
    }
    crc = ~crc;
    for (; n >= 8; d += 8, n -= 8) {
        u64 w; memcpy(&w, d, 8); w ^= crc;
        crc = crc_of[7][w & 255] ^ crc_of[6][w >> 8 & 255] ^ crc_of[5][w >> 16 & 255] ^ crc_of[4][w >> 24 & 255] ^ crc_of[3][w >> 32 & 255] ^ crc_of[2][w >> 40 & 255] ^ crc_of[1][w >> 48 & 255] ^ crc_of[0][w >> 56];
    }
    while (n--) crc = crc >> 8 ^ crc_of[0][(crc ^ *d++) & 255];
    return ~crc;
}

u32 zip_crc(u32 crc, const u8 *d, u64 n) { return crc_more(crc, d, n); }

/* The cipher of old: three numbers that every byte moves on. */
static void key_step(u32 *k, u8 c) {
    k[0] = ~crc_more(~k[0], &c, 1);
    k[1] = (k[1] + (k[0] & 255)) * 134775813u + 1;
    u8 h = k[1] >> 24;
    k[2] = ~crc_more(~k[2], &h, 1);
}
static u8 key_byte(const u32 *k) { u32 t = (k[2] | 2) & 0xffff; return t * (t ^ 1) >> 8; }
void zip_key(u32 *k, const u8 *word, u64 n) { k[0] = 0x12345678; k[1] = 0x23456789; k[2] = 0x34567890; while (n--) key_step(k, *word++); }
void zip_hide(u32 *k, u8 *d, u64 n, int back) {
    for (; n--; d++) { u8 b = key_byte(k); if (back) { *d ^= b; key_step(k, *d); } else { u8 c = *d; *d ^= b; key_step(k, c); } }
}

static long put_all(int fd, const u8 *d, u64 n) {
    while (n) { long w = write(fd, d, n); if (w < 0) { if (errno == EINTR) continue; return -errno; } d += w; n -= w; }
    return 0;
}

/* Unpacking. */

struct code { u16 fast[1024], count[16], sym[320]; };

struct un {
    int in, out; long fail; /* of the system, or BAD_ */
    u64 left, bits, done, most, total; int have;
    u32 crc, *key; u32 text; int held; /* text: lines are to end as here; held: a CR waits */
    u32 at, end, back; u8 buf[ROOM], win[ROOM + 8];
    struct code lit, dist;
};

static int un_fill(struct un *u) {
    if (!u->left) return 0;
    for (;;) {
        long n = read(u->in, u->buf, u->left < ROOM ? u->left : ROOM);
        if (n < 0 && errno == EINTR) continue;
        if (n < 0) { u->fail = -errno; return 0; }
        if (!n) { u->left = 0; return 0; }
        u->left -= n; u->total += n; u->at = 0; u->end = n;
        if (u->key) zip_hide(u->key, u->buf, n, 1);
        return 1;
    }
}

/* At least n bits, up to 32. At the end zeros follow, and more of them than belong to a code is an error. */
static void un_need(struct un *u, int n) {
    while (u->have < n) {
        if (u->at == u->end && !un_fill(u)) { if (!u->fail) u->fail = BAD_END; u->have += 8; continue; }
        u->bits |= (u64)u->buf[u->at++] << u->have; u->have += 8;
    }
}
static u32 un_bits(struct un *u, int n) {
    if (!n) return 0;
    un_need(u, n); if (u->have < n) return 0;
    u32 v = u->bits & ((1ull << n) - 1); u->bits >>= n; u->have -= n; return v;
}

/* Gives the text in the window on. */
static void un_flush(struct un *u) {
    u32 n = u->back & (WINDOW - 1); if (!n && u->back) n = WINDOW;
    const u8 *d = u->win + (u->back - n); 
    if (!n || u->fail) return;
    if (u->done + n > u->most) { u->fail = BAD_SIZE; n = u->most - u->done; }
    u->crc = crc_more(u->crc, d, n); u->done += n;
    if (u->out < 0) return;
    long e = 0;
    if (!u->text) e = put_all(u->out, d, n);
    else {
        u8 t[WINDOW + 1]; u32 k = 0;
        for (u32 i = 0; i < n; i++) {
            u8 c = d[i];
            if (u->held && c != '\n') t[k++] = '\n';
            u->held = c == '\r';
            if (c != '\r' && c != 26) t[k++] = c;
            if (k >= WINDOW - 1) { if (!e) e = put_all(u->out, t, k); k = 0; }
        }
        if (k && !e) e = put_all(u->out, t, k);
    }
    if (e) u->fail = e;
}
static void un_put(struct un *u, u8 c) {
    u->win[u->back++] = c;
    if (!(u->back & (WINDOW - 1))) { un_flush(u); if (u->back == ROOM) u->back = 0; }
}

/* Codes of up to 15 bits by their lengths. 0 if they don't fit together. One code alone may leave room, as some packers do. */
static int un_code(struct code *c, const u8 *len, int n, int single) {
    u16 at[16]; int left = 1, used = 0;
    memset(c, 0, sizeof *c);
    for (int i = 0; i < n; i++) { c->count[len[i]]++; used += len[i] > 0; }
    c->count[0] = 0;
    for (int i = 1; i < 16; i++) { left = left * 2 - c->count[i]; if (left < 0) return 0; }
    if (left > 0 && !(single && used <= 1)) return 0;
    at[1] = 0; for (int i = 1; i < 15; i++) at[i + 1] = at[i] + c->count[i];
    for (int i = 0; i < n; i++) if (len[i]) c->sym[at[len[i]]++] = i;
    /* The short ones also by their bits, which come the other way round. */
    u32 code = 0; int k = 0;
    for (int l = 1; l <= 10; l++, code <<= 1) for (int i = 0; i < c->count[l]; i++, code++, k++) {
        u32 r = 0; for (int b = 0; b < l; b++) r |= (code >> b & 1) << (l - 1 - b);
        for (; r < 1024; r += 1u << l) c->fast[r] = c->sym[k] << 4 | l;
    }
    return 1;
}
static int un_symbol(struct un *u, const struct code *c) {
    if (u->have < 15) {
        /* Near the end there may be fewer bits than the longest code has. */
        while (u->have < 15 && (u->at < u->end || un_fill(u))) { u->bits |= (u64)u->buf[u->at++] << u->have; u->have += 8; }
        if (u->fail) return -1;
    }
    u16 f = c->fast[u->bits & 1023]; int l = f & 15;
    if (f) { if (l > u->have) { u->fail = BAD_END; return -1; } u->bits >>= l; u->have -= l; return f >> 4; }
    int code = 0, first = 0, index = 0;
    for (l = 1; l < 16; l++) {
        if (l > u->have) { u->fail = BAD_END; return -1; }
        code |= u->bits >> (l - 1) & 1;
        int n = c->count[l];
        if (code - n < first) { u->bits >>= l; u->have -= l; return c->sym[index + code - first]; }
        index += n; first = (first + n) << 1; code <<= 1;
    }
    u->fail = BAD_DATA; return -1;
}

static const u16 len_base[29] = {3, 4, 5, 6, 7, 8, 9, 10, 11, 13, 15, 17, 19, 23, 27, 31, 35, 43, 51, 59, 67, 83, 99, 115, 131, 163, 195, 227, 258};
static const u8 len_more[29] = {0, 0, 0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 2, 2, 2, 2, 3, 3, 3, 3, 4, 4, 4, 4, 5, 5, 5, 5, 0};
static const u16 dist_base[30] = {1, 2, 3, 4, 5, 7, 9, 13, 17, 25, 33, 49, 65, 97, 129, 193, 257, 385, 513, 769, 1025, 1537, 2049, 3073, 4097, 6145, 8193, 12289, 16385, 24577};
static const u8 dist_more[30] = {0, 0, 0, 0, 1, 1, 2, 2, 3, 3, 4, 4, 5, 5, 6, 6, 7, 7, 8, 8, 9, 9, 10, 10, 11, 11, 12, 12, 13, 13};
static const u8 order[19] = {16, 17, 18, 0, 8, 7, 9, 6, 10, 5, 11, 4, 12, 3, 13, 2, 14, 1, 15};

static void un_block(struct un *u) {
    while (!u->fail) {
        int s = un_symbol(u, &u->lit);
        if (s < 0 || s == 256) return;
        if (s < 256) { un_put(u, s); continue; }
        if ((s -= 257) > 28) { u->fail = BAD_DATA; return; }
        u32 n = len_base[s] + un_bits(u, len_more[s]); int t = un_symbol(u, &u->dist);
        if (t < 0) return;
        if (t > 29) { u->fail = BAD_DATA; return; }
        u32 far = dist_base[t] + un_bits(u, dist_more[t]);
        if (u->fail) return;
        /* Nothing lies before the beginning. */
        if (far > u->done + ((u->back & (WINDOW - 1)))) { u->fail = BAD_DATA; return; }
        u32 from = (u->back - far) & (ROOM - 1);
        if (n <= far && from + n < ROOM && (u->back & (WINDOW - 1)) + n < WINDOW) { 
            if (far >= 8) for (u32 i = 0; i < n; i += 8) memcpy(u->win + u->back + i, u->win + from + i, 8); else for (u32 i = 0; i < n; i++) u->win[u->back + i] = u->win[from + i];
            u->back += n; continue;
        }
        while (n-- && !u->fail) { un_put(u, u->win[from]); from = (from + 1) & (ROOM - 1); }
    }
}

static void un_all(struct un *u) {
    static const u8 none[1];
    for (int last = 0; !last && !u->fail;) {
        last = un_bits(u, 1); u32 kind = un_bits(u, 2);
        if (u->fail) return;
        if (kind == 0) {
            u->bits >>= u->have & 7; u->have &= ~7;
            u32 n = un_bits(u, 16), m = un_bits(u, 16);
            if (!u->fail && (n ^ m) != 0xffff) u->fail = BAD_DATA;
            while (n-- && !u->fail) un_put(u, un_bits(u, 8));
        } else if (kind == 1) {
            u8 len[320]; memset(len, 8, 144); memset(len + 144, 9, 112); memset(len + 256, 7, 24); memset(len + 280, 8, 8);
            un_code(&u->lit, len, 288, 0); memset(len, 5, 32); un_code(&u->dist, len, 32, 0); un_block(u);
        } else if (kind == 2) {
            u8 len[320] = {0}; int nl = un_bits(u, 5) + 257, nd = un_bits(u, 5) + 1, nc = un_bits(u, 4) + 4, i = 0;
            for (int k = 0; k < nc; k++) len[order[k]] = un_bits(u, 3);
            if (u->fail) return;
            if (nl > 286 || nd > 30 || !un_code(&u->lit, len, 19, 0)) { u->fail = BAD_DATA; return; }
            memset(len, 0, sizeof len);
            while (i < nl + nd) {
                int s = un_symbol(u, &u->lit), n; u8 v = 0;
                if (s < 0) return;
                if (s < 16) { len[i++] = s; continue; }
                if (s == 16) { if (!i) { u->fail = BAD_DATA; return; } v = len[i - 1]; n = 3 + un_bits(u, 2); } else n = s == 17 ? 3 + un_bits(u, 3) : 11 + un_bits(u, 7);
                if (i + n > nl + nd || u->fail) { if (!u->fail) u->fail = BAD_DATA; return; }
                while (n--) len[i++] = v;
            }
            if (!len[256] || !un_code(&u->dist, len + nl, nd, 1)) { u->fail = BAD_DATA; return; }
            if (!un_code(&u->lit, len, nl, 1)) { u->fail = BAD_DATA; return; }
            un_block(u);
        } else u->fail = BAD_DATA;
    }
}

/* Takes `size` bytes of what `in` gives next, deflated or as they are, to `out`, or nowhere if that is -1. told: the checksum,
 * how much came out, how much was read, and how much of that was too much. `most` is where it stops. told has
 * 7 places; the last three have the bytes behind it. key is the cipher's, if its fourth number isn't 0. */
long zip_unpack(int in, u64 size, int out, int packed, u64 most, int text, u32 *key, u64 *told) {
    /* Kept for the next file, as an archive can have very many small ones. */
    static struct un *u;
    if (!u) u = malloc(sizeof *u);
    if (!u) return -ENOMEM;
    if (key && !key[3]) key = 0;
    memset(u, 0, offsetof(struct un, buf));
    u->in = in; u->out = out; u->left = size; u->most = most; u->key = key; u->text = text;
    if (packed) un_all(u);
    else while (!u->fail && (u->at < u->end || un_fill(u))) {
        u32 n = u->end - u->at, space = WINDOW - (u->back & (WINDOW - 1)); if (n > space) n = space;
        memcpy(u->win + u->back, u->buf + u->at, n); u->at += n; u->back += n;
        if (!(u->back & (WINDOW - 1))) { un_flush(u); if (u->back == ROOM) u->back = 0; }
    }
    /* What came out before an error is worth having. */
    long fail = u->fail; if (fail != BAD_SIZE && fail >= 0) { u->fail = 0; if (u->back & (WINDOW - 1)) un_flush(u); if (!fail || u->fail < 0) fail = u->fail; }
    if (!fail && !packed && u->left == 0 && u->total < size) fail = BAD_END;
    if (u->held && u->out >= 0 && fail >= 0) { long e = put_all(u->out, (const u8 *)"\n", 1); if (e) fail = e; }
    told[0] = u->crc; told[1] = u->done; told[2] = u->total; told[3] = u->end - u->at + u->have / 8;
    /* The first bytes behind it, which a pipe won't give twice. */
    u8 after[24] = {0}; for (u32 i = 0; i < 24 && i < told[3]; i++) after[i] = i < (u32)u->have / 8 ? u->bits >> (u->have & 7) >> 8 * i : u->buf[u->at + i - u->have / 8];
    memcpy(told + 4, after, 24);
    return fail;
}

/* A gzip file from behind its first bytes `had`, which were read to see what it is, with all its members. told: the bytes that came
 * out. 0, or BAD_ as above; what follows the last member and isn't one is BAD_SIZE. */
long gzip_unpack(int in, const u8 *had, u64 n, int out, u64 *told) {
    static struct un *u;
    if (!u) u = malloc(sizeof *u);
    if (!u) return -ENOMEM;
    memset(u, 0, offsetof(struct un, buf));
    u->in = in; u->out = out; u->left = u->most = ~0ull; memcpy(u->buf, had, n); u->end = n; told[0] = 0;
    for (int first = 1;; first = 0) {
        /* Zeros may fill up the end, as on a tape. */
        if (!first) for (;;) { if (u->at == u->end && !un_fill(u)) return u->fail; if (u->buf[u->at]) break; u->at++; }
        u32 a = un_bits(u, 16); if (a != 0x8b1f && !u->fail) return first ? BAD_DATA : BAD_SIZE;
        u32 m = un_bits(u, 8), f = un_bits(u, 8); un_bits(u, 32); un_bits(u, 16);
        if (!u->fail && (m != 8 || f & 0xe0)) return BAD_DATA;
        if (f & 4) for (u32 k = un_bits(u, 16); k-- && !u->fail;) un_bits(u, 8);
        for (int k = 8; k < 32; k *= 2) if (f & k) while (!u->fail && un_bits(u, 8)) { }
        if (f & 2) un_bits(u, 16);
        u->crc = 0; u->done = 0; u->back = 0;
        if (!u->fail) un_all(u);
        long fail = u->fail; if (fail > 0) u->fail = 0;
        if (u->back & (WINDOW - 1)) un_flush(u);
        told[0] += u->done; if (fail) return fail; if (u->fail) return u->fail;
        u->bits >>= u->have & 7; u->have &= ~7;
        u32 crc = un_bits(u, 32), size = un_bits(u, 32);
        if (u->fail) return u->fail;
        if (crc != u->crc || size != (u32)u->done) return BAD_DATA;
    }
}

/* Packing. */

enum { HASH = 32768, SYMBOLS = 16384, NEAR = 258 };
struct pk {
    int out; long fail; u64 written; u32 *key;
    u64 bits; int have; u32 n; u8 buf[ROOM + 16];
    /* The last place of each four bytes by their hash, and how far before a place the one before it lies, 0 for none. Of three bytes
     * only the last place, for a copy so short has to be near. */
    u32 head[HASH], three[HASH]; u16 back[WINDOW]; u8 win[2 * WINDOW + NEAR + 8 + WINDOW];
    u32 lits[SYMBOLS]; u32 count; u32 lf[286], df[30];
};

static void pk_flush(struct pk *p) {
    if (p->key) zip_hide(p->key, p->buf, p->n, 0);
    if (!p->fail) p->fail = put_all(p->out, p->buf, p->n);
    p->written += p->n; p->n = 0;
}
/* Fewer than 8 bits are left from the call before, so up to 56 have room. */
static inline void pk_bits(struct pk *p, u64 v, int n) {
    p->bits |= v << p->have; p->have += n;
    memcpy(p->buf + p->n, &p->bits, 8); p->n += p->have >> 3; p->bits >>= p->have & ~7; p->have &= 7;
    if (p->n >= ROOM) pk_flush(p);
}

/* Lengths of codes for how often each symbol comes, none longer than `most`. */
static void pk_lengths(const u32 *freq, int n, int most, u8 *len) {
    u32 w[2 * 286]; u16 up[2 * 286], list[286]; int used = 0;
    memset(len, 0, n);
    for (int i = 0; i < n; i++) if (freq[i]) list[used++] = i;
    if (!used) return;
    if (used == 1) { len[list[0]] = 1; return; }
    for (int gap = used / 2; gap; gap /= 2) for (int i = gap; i < used; i++) {
        u16 x = list[i]; int j = i; for (; j >= gap && (freq[list[j - gap]] > freq[x] || (freq[list[j - gap]] == freq[x] && list[j - gap] > x)); j -= gap) list[j] = list[j - gap];
        list[j] = x;
    }
    for (int i = 0; i < used; i++) w[i] = freq[list[i]];
    /* Two queues: the symbols in order, and the sums, which come in order too. */
    int a = 0, b = used, e = used;
    while (e < 2 * used - 1) {
        int x = a < used && (b == e || w[a] <= w[b]) ? a++ : b++, y = a < used && (b == e || w[a] <= w[b]) ? a++ : b++;
        w[e] = w[x] + w[y]; up[x] = up[y] = e++;
    }
    u8 deep[2 * 286]; int count[64] = {0};
    deep[e - 1] = 0;
    for (int i = e - 2; i >= 0; i--) { deep[i] = deep[up[i]] + 1; if (i < used) count[deep[i] > most ? most : deep[i]]++; }
    /* Those that were cut short took too much room. Others get longer until it fits. */
    long room = 0; for (int l = 1; l <= most; l++) room += (long)count[l] << (most - l);
    while (room > 1l << most) { int l = most - 1; while (!count[l]) l--; count[l]--; count[l + 1]++; room -= 1l << (most - l - 1); }
    while (room < 1l << most) { int l = most; while (!count[l] || room + (1l << (most - l)) > 1l << most) l--; count[l]--; count[l - 1]++; room += 1l << (most - l); }
    int i = 0; for (int l = most; l; l--) for (int k = count[l]; k; k--) len[list[i++]] = l;
}
static void pk_codes(const u8 *len, int n, u16 *code) {
    u16 next[17] = {0}, count[17] = {0};
    for (int i = 0; i < n; i++) count[len[i]]++;
    count[0] = 0; for (int l = 1; l < 16; l++) next[l + 1] = (next[l] + count[l]) << 1;
    for (int i = 0; i < n; i++) { u16 c = len[i] ? next[len[i]]++ : 0, r = 0; for (int b = 0; b < len[i]; b++) r |= (c >> b & 1) << (len[i] - 1 - b); code[i] = r; }
}
/* The code of each length, and of each distance: up to 256 by itself, above that by its 128s. */
static u8 len_code[NEAR + 1], dist_code[512];
static int dist_of(u32 d) { return d <= 256 ? dist_code[d - 1] : dist_code[256 + ((d - 1) >> 7)]; }
static void pk_tables(void) {
    for (int c = 0; c < 29; c++) for (u32 n = len_base[c]; n <= NEAR && n < len_base[c] + (1u << len_more[c]); n++) len_code[n] = c;
    for (int c = 0; c < 30; c++) for (u32 d = dist_base[c]; d < dist_base[c] + (1u << dist_more[c]); d++) if (d <= 256) dist_code[d - 1] = c; else dist_code[256 + ((d - 1) >> 7)] = c;
}

static void pk_block(struct pk *p, const u8 *from, u64 size, int last) {
    u8 ll[288], dl[32], cl[19], run[320], fl[288], fd[30]; u16 lc[288], dc[32], cc[19], seq[320]; u8 more[320]; u32 cf[19] = {0};
    p->lf[256]++;
    pk_lengths(p->lf, 286, 15, ll); pk_lengths(p->df, 30, 15, dl);
    int nl = 286, nd = 30, all, k = 0; while (nl > 257 && !ll[nl - 1]) nl--; while (nd > 1 && !dl[nd - 1]) nd--;
    memcpy(run, ll, nl); memcpy(run + nl, dl, nd); all = nl + nd;
    for (int i = 0; i < all;) {
        int j = i + 1; while (j < all && run[j] == run[i]) j++;
        int n = j - i;
        if (!run[i] && n >= 3) { if (n > 138) n = 138; seq[k] = n > 10 ? 18 : 17; more[k++] = n - (n > 10 ? 11 : 3); }
        else if (n >= 4) { seq[k] = run[i]; more[k++] = 0; if (--n > 6) n = 6; seq[k] = 16; more[k++] = n - 3; n++; }
        else { n = 1; seq[k] = run[i]; more[k++] = 0; }
        i += n;
    }
    for (int i = 0; i < k; i++) cf[seq[i]]++;
    pk_lengths(cf, 19, 7, cl);
    int nc = 19; while (nc > 4 && !cl[order[nc - 1]]) nc--;
    memset(fl, 8, 144); memset(fl + 144, 9, 112); memset(fl + 256, 7, 24); memset(fl + 280, 8, 8); memset(fd, 5, 30);
    u64 own = 14 + 3 * nc, fixed = 0, extra = 0;
    for (int i = 0; i < 19; i++) own += (u64)cf[i] * cl[i];
    own += 2 * cf[16] + 3 * cf[17] + 7 * cf[18];
    for (int i = 0; i < 286; i++) { own += (u64)p->lf[i] * ll[i]; fixed += (u64)p->lf[i] * fl[i]; if (i > 256) extra += (u64)p->lf[i] * len_more[i - 257]; }
    for (int i = 0; i < 30; i++) { own += (u64)p->df[i] * dl[i]; fixed += p->df[i] * 5ull; extra += (u64)p->df[i] * dist_more[i]; }
    own += extra; fixed += extra;
    u64 plain = size * 8 + (size / 65535 + 1) * 40;
    if (from && plain <= own && plain <= fixed) {
        do {
            u32 n = size > 65535 ? 65535 : size; size -= n;
            pk_bits(p, last && !size, 1); pk_bits(p, 0, 2); if (p->have) pk_bits(p, 0, 8 - p->have);
            pk_bits(p, n, 16); pk_bits(p, n ^ 0xffff, 16);
            while (n) { u32 m = ROOM - p->n; if (m > n) m = n; memcpy(p->buf + p->n, from, m); p->n += m; from += m; n -= m; if (p->n == ROOM) pk_flush(p); }
        } while (size);
    } else {
        int mine = own < fixed;
        pk_bits(p, last, 1); pk_bits(p, mine ? 2 : 1, 2);
        if (mine) {
            pk_codes(cl, 19, cc); pk_bits(p, nl - 257, 5); pk_bits(p, nd - 1, 5); pk_bits(p, nc - 4, 4);
            for (int i = 0; i < nc; i++) pk_bits(p, cl[order[i]], 3);
            for (int i = 0; i < k; i++) { pk_bits(p, cc[seq[i]], cl[seq[i]]); if (seq[i] > 15) pk_bits(p, more[i], seq[i] == 16 ? 2 : seq[i] == 17 ? 3 : 7); }
        } else { memcpy(ll, fl, 288); memcpy(dl, fd, 30); }
        pk_codes(ll, mine ? 286 : 288, lc); pk_codes(dl, 30, dc);
        for (u32 i = 0; i < p->count; i++) {
            u32 v = p->lits[i], d = v >> 9, n = v & 511;
            if (!d) { pk_bits(p, lc[n], ll[n]); continue; }
            int s = len_code[n], t = dist_of(d), a = ll[257 + s], b = a + len_more[s], c = b + dl[t];
            pk_bits(p, lc[257 + s] | (u64)(n - len_base[s]) << a | (u64)dc[t] << b | (u64)(d - dist_base[t]) << c, c + dist_more[t]);
        }
        pk_bits(p, lc[256], ll[256]);
    }
    p->count = 0; memset(p->lf, 0, sizeof p->lf); memset(p->df, 0, sizeof p->df);
}

static inline u32 four(const u8 *d) { u32 v; memcpy(&v, d, 4); return v; }
/* Takes the place `here` with this text into the tables. Answers the ones before. */
struct before { u32 four, three; };
static inline struct before pk_enter(struct pk *p, u32 here, u32 v) {
    u32 h = v * 0x9e3779b1u >> 17, k = (v & 0xffffff) * 0x9e3779b1u >> 17; struct before c = {p->head[h], p->three[k]};
    u32 far = here - c.four; p->back[here & (WINDOW - 1)] = far < WINDOW ? far : 0; p->head[h] = here; p->three[k] = here;
    return c;
}
/* How many bytes are the same, up to `most`. */
static inline u32 pk_same(const u8 *a, const u8 *b, u32 most) {
    u32 n = 0;
    while (n + 8 <= most) { u64 x, y; memcpy(&x, a + n, 8); memcpy(&y, b + n, 8); if (x != y) return n + (__builtin_ctzll(x ^ y) >> 3); n += 8; }
    while (n < most && a[n] == b[n]) n++;
    return n;
}
static inline void pk_lit(struct pk *p, u8 c) { p->lits[p->count++] = c; p->lf[c]++; }
static inline void pk_copy(struct pk *p, u32 n, u32 far) { p->lits[p->count++] = far << 9 | n; p->lf[257 + len_code[n]]++; p->df[dist_of(far)]++; }

/* How many places are looked at, from which length on it is long enough, up to which one the next place is tried as well, and from which
 * one on with a quarter of the tries. */
static const struct { u16 tries, good, lazy, less; } pace[10] = {{0, 0, 0, 0}, {4, 32, 0, 0}, {6, 32, 0, 0}, {10, 64, 0, 0}, {10, 64, 8, 8}, {24, 64, 24, 16}, {96, 128, 32, 16}, {192, 128, 48, 24}, {1024, 258, 128, 258}, {4096, 258, 258, 258}};

/* Packs what `in` gives up to its end at a level from 0 to 9. told: the checksum, how much was read and how much written, and
 * whether it looks like text. 0 or an error of the system; told[4] says whether it came from `in`. */
long zip_pack(int in, int out, int level, u32 *key, u64 *told) {
    static struct pk *p; static u32 last;
    if (!p) { p = malloc(sizeof *p); if (!p) return -ENOMEM; memset(p->head, 0, sizeof p->head); memset(p->three, 0, sizeof p->three); pk_tables(); }
    if (key && !key[3]) key = 0;
    p->fail = 0; p->written = 0; p->bits = 0; p->have = 0; p->n = 0; p->count = 0; memset(p->lf, 0, sizeof p->lf); memset(p->df, 0, sizeof p->df);
    p->out = out; p->key = key;
    u64 total = 0, size = 0; u32 crc = 0, at = 0, end = 0, start = 0; int over = 0, odd = 0, gone = 0; u8 *w = p->win; told[4] = 0;
    const int worth = level < 8 ? 7 : 8, most = pace[level].tries, good = pace[level].good, lazy = pace[level].lazy, less = pace[level].less;
    /* Places count from 1, so that 0 means none. base is the place of w[0]. */
    if (last > 0xe0000000u) { memset(p->head, 0, sizeof p->head); memset(p->three, 0, sizeof p->three); last = 0; }
    /* What the file before left in the tables lies before this, so nobody looks at it. */
    u32 base = last + 1; u32 had = 0, hadd = 0, dry = 0; int waits = 0;
    for (;;) {
        while (!over && end - at < WINDOW) {
            if (end > 2 * WINDOW + NEAR) {
                /* The text of a block is needed only if it is to be stored. One that gets much smaller won't be. */
                if (start < at - WINDOW && level) {
                    u32 to = at - waits;
                    if (p->count > (to - start) / 4) { pk_block(p, gone ? 0 : w + start, size + (to - start), 0); gone = 0; size = 0; }
                    else { gone = 1; size += to - start; }
                    start = to;
                }
                u32 cut = at > WINDOW ? at - WINDOW : 0; if (cut > start) cut = start;
                if (!cut) break;
                memmove(w, w + cut, end - cut); at -= cut; end -= cut; start -= cut; base += cut;
            }
            long n = read(in, w + end, 3 * WINDOW - end);
            if (n < 0 && errno == EINTR) continue;
            if (n < 0) { p->fail = -errno; told[4] = 1; over = 1; break; }
            if (!n) { over = 1; break; }
            if (!odd) for (long i = 0; i < n; i++) { u8 c = w[end + i]; if (c < 7 || (c > 13 && c < 32 && c != 27 && c != 26)) { odd = 1; break; } }
            crc = crc_more(crc, w + end, n); total += n; end += n;
        }
        if (p->fail) break;
        if (!level) {
            if (key) zip_hide(key, w + at, end - at, 0);
            p->fail = put_all(out, w + at, end - at); p->written += end - at; at = end = start = 0; if (over) break; continue;
        }
        if (at == end) break;
        u32 stop = over ? end : end - NEAR - 4;
        while (at < stop) {
            u32 best = 0, far = 0, left = end - at; if (left > NEAR) left = NEAR;
            const u8 *a = w + at;
            if (left >= 4) {
                u32 v = four(a), here = base + at; struct before c = pk_enter(p, here, v);
                if (had <= (u32)lazy) {
                    int tries = had >= (u32)less ? most / 4 + 1 : most;
                    u32 gap = here - c.three; best = had > 3 ? had : 3;
                    if (had < 3 && c.three >= base && gap <= 4096 && !((four(a - gap) ^ v) & 0xffffff)) { best = pk_same(a, a - gap, left); far = gap; }
                    gap = here - c.four;
                    if (c.four >= base && gap < WINDOW && best < (u32)good && best < left) for (u32 tail = four(a + best - 3);;) {
                        const u8 *b = a - gap;
                        if (four(b + best - 3) == tail && four(b) == v) {
                            u32 n = pk_same(a, b, left);
                            /* One byte more isn't worth a much larger distance. */
                            if (n > best && !(n == best + 1 && gap >> worth > (far ? far : had >= 3 ? hadd : gap))) { best = n; far = gap; if (n >= (u32)good || n >= left) break; tail = four(a + best - 3); }
                        }
                        u32 more = p->back[(here - gap) & (WINDOW - 1)]; gap += more;
                        if (!more || gap >= WINDOW || here - gap < base || !--tries) break;
                    }
                    if (!far) best = 0;
                }
            }
            u32 done = 1, skip = 0;
            if (had >= 3 && had >= best) {
                /* The one before was better. */
                pk_copy(p, had, hadd); done = had - 1; waits = 0; had = 0; dry = 0;
            } else {
                if (waits) { pk_lit(p, w[at - 1]); waits = 0; had = 0; }
                if (!lazy && best >= 3) { pk_copy(p, best, far); done = best; dry = 0; }
                else if (!best && ++dry > 2048) {
                    /* What is packed already won't get smaller, so not every place is looked at. */
                    skip = dry / 2048 < 8 ? dry / 2048 : 7; if (skip > stop - at - 1) skip = stop - at - 1;
                    done = skip + 1; for (u32 i = 0; i < done; i++) pk_lit(p, a[i]);
                } else if (!lazy) pk_lit(p, *a);
                else { waits = 1; had = best; hadd = far; }
            }
            u32 to = at + done, enter = end < to + 3 ? (end > 3 ? end - 3 : 0) : to;
            if (!skip) for (u32 i = at + 1; i < enter; i++) pk_enter(p, base + i, four(w + i));
            at = to;
            if (p->count >= SYMBOLS - 10) { to = at - waits; pk_block(p, gone ? 0 : w + start, size + (to - start), 0); start = to; gone = 0; size = 0; }
        }
        /* Long before the places come to their end, all begins anew. */
        if (base > 0xf0000000u) { memset(p->head, 0, sizeof p->head); memset(p->three, 0, sizeof p->three); base = 1; }
        if (p->fail) break;
    }
    if (level && !p->fail) {
        if (waits) pk_lit(p, w[at - 1]);
        pk_block(p, gone ? 0 : w + start, size + (at - start), 1);
        if (p->have) pk_bits(p, 0, 8 - p->have);
        pk_flush(p);
    }
    told[0] = crc; told[1] = total; told[2] = p->written; told[3] = total && !odd;
    last = base + end; return p->fail;
}
