/* What `hostname` asks the C library's resolver: the full name and the addresses of a host, and those of this machine. The
 * structures are those of the C library on x86-64. */

typedef unsigned long word;
struct address { unsigned short family; unsigned char data[126]; };
struct found { int flags, family, type, protocol; unsigned size; struct address *at; char *name; struct found *next; };
struct card { struct card *next; char *name; unsigned flags; struct address *at; struct address *mask, *other; void *data; };
int getaddrinfo(const char *, const char *, const struct found *, struct found **);
int getnameinfo(const struct address *, unsigned, char *, unsigned, char *, unsigned, int);
int getifaddrs(struct card **);
word strlen(const char *);

static long host_add(char *out, word room, long n, const char *text, int gap) {
    const word size = strlen(text);
    if (n + size + 1 > room) return n;
    __builtin_memcpy(out + n, text, size);
    n += size;
    if (gap) out[n++] = ' ';
    return n;
}

/* The full name of a host or, with `numbers`, its addresses with blanks between them. Answers the length, or below 0 what went wrong
 * in the numbers of getaddrinfo(3). */
long host_look(const char *name, char *out, word room, int numbers) {
    const struct found want = { .flags = 2 /* AI_CANONNAME */, .type = 2 /* SOCK_DGRAM */ };
    struct found *all;
    const int code = getaddrinfo(name, 0, &want, &all);
    if (code) return code;
    if (!numbers) return host_add(out, room, 0, all->name ? all->name : name, 0);
    long n = 0;
    for (; all; all = all->next) {
        char text[128];
        const int bad = getnameinfo(all->at, all->size, text, sizeof text, 0, 0, 1 /* NI_NUMERICHOST */);
        if (bad) return bad;
        n = host_add(out, room, n, text, all->next != 0);
    }
    return n;
}

int socket(int, int, int), connect(int, const void *, unsigned), close(int), open(const char *, int, ...), inet_pton(int, const char *, void *);
long read(int, void *, word), send(int, const void *, word, int);

/* Whether any name server can be asked at all: one that no network leads to, or a port of this machine where nobody listens, says so
 * at once. */
int host_asks(void) {
    static char text[4096];
    const int fd = open("/etc/resolv.conf", 02000000);
    long n = 0;
    for (long got; fd >= 0 && n < (long)sizeof text - 1 && (got = read(fd, text + n, sizeof text - 1 - n)) > 0;) n += got;
    if (fd >= 0) close(fd);
    int some = 0;
    for (long at = 0; at <= n; at++) {
        char name[64] = "127.0.0.1";
        if (at < n) {
            const char *line = text + at;
            while (at < n && text[at] != '\n') at++;
            text[at] = 0;
            if (__builtin_memcmp(line, "nameserver", 10) || (line[10] != ' ' && line[10] != '\t')) continue;
            line += 10;
            while (*line == ' ' || *line == '\t') line++;
            word k = 0;
            while (line[k] > ' ' && k < sizeof name - 1) { name[k] = line[k]; k++; }
            name[k] = 0;
            some = 1;
        } else if (some) break;
        struct address to = {0};
        to.data[1] = 53;
        const int four = inet_pton(2, name, to.data + 2) == 1;
        to.family = four ? 2 : 10;
        /* What isn't an address in one of the usual ways is left to the library. */
        if (!four && inet_pton(10, name, to.data + 6) != 1) return 1;
        const int s = socket(to.family, 2 | 02000000, 0);
        if (s < 0) continue;
        const int there = !connect(s, &to, four ? 16 : 28);
        const int refused = there && four && to.data[2] == 127 && (send(s, "", 0, 0) < 0 || send(s, "", 0, 0) < 0);
        close(s);
        if (there && !refused) return 1;
    }
    return 0;
}

/* The addresses of this machine's network, or with `names` what they are called where they have a name, a blank behind each. */
long host_here(char *out, word room, int names) {
    struct card *all;
    if (getifaddrs(&all)) return -1;
    long n = 0;
    for (; all; all = all->next) {
        /* Neither what is down, nor the machine itself, nor what only counts on one wire. */
        if (!all->at || !(all->flags & 1) || all->flags & 8) continue;
        const int six = all->at->family == 10;
        if (!six && all->at->family != 2) continue;
        if (six && all->at->data[6] == 0xfe && (all->at->data[7] & 0xc0) == 0x80) continue;
        char text[256];
        if (!getnameinfo(all->at, six ? 28 : 16, text, sizeof text, 0, 0, names ? 8 /* NI_NAMEREQD */ : 1)) n = host_add(out, room, n, text, 1);
    }
    return n;
}
