/* Passing a file on without copying it through this program's own memory twice. Both ways stop at whatever they can't
 * do and answer how many bytes went out. The file's position is then right behind those, so that the caller goes on by
 * reading and writing, and meets the error itself if there is one. */

typedef unsigned long word;

long read(int fd, void *to, word n);
long lseek(int fd, long offset, int from);
int open(const char *path, int flags, ...);
int close(int fd);
int fcntl(int fd, int op, ...);
long sendfile(int to, int from, long *offset, word n);
long vmsplice(int fd, const void *parts, word n, unsigned flags);
void *mmap(void *at, word n, int may, int kind, int fd, long offset);
int munmap(void *at, word n);
int madvise(void *at, word n, int advice);
int *__errno_location(void);

#define PART (256l << 10)
#define HUGE (2l << 20)
#define PIPE (1 << 20)

static int again(long n) { return n < 0 && *__errno_location() == 4; /* EINTR */ }

/* For an output that is done with the bytes when the call returns. A pipe or a socket is not: it would hold on to the
 * file's own pages, and its reader would see what is written to the file later. */
long pass_direct(int fd, long max) {
    long all = 0;
    while (all < max) {
        long left = max - all, n = sendfile(1, fd, 0, left < 1l << 30 ? left : 1l << 30);
        if (again(n)) continue;
        if (n <= 0) break;
        all += n;
    }
    return all;
}

/* Whether a program that asks for pages of 2 MB may get them. With small ones, new memory costs more than a copy. */
static int pass_huge(void) {
    char text[64];
    int fd = open("/sys/kernel/mm/transparent_hugepage/enabled", 0x80000); /* O_CLOEXEC */
    if (fd < 0) return 0;
    long n = read(fd, text, sizeof text);
    close(fd);
    for (long i = 0; i + 3 < n; i++) if (text[i] == '[') return text[i + 1] != 'n';
    return 0;
}

/* Into a pipe. The file is copied once, into new memory, and the pipe takes those pages as they are. Nobody knows when
 * the last reader is done with a page, for it may have gone on into another pipe. So none is ever used again. */
long pass_pipe(int fd, long max) {
    long all = 0;
    /* `vmsplice` would wait for a pipe that must not be waited for, where `write` fails. F_GETFL, O_NONBLOCK */
    int how = fcntl(1, 3);
    if (how < 0 || how & 0x800) return 0;
    /* A reader that has more to take sleeps and wakes less often. */
    if (fcntl(1, 1032) < PIPE) fcntl(1, 1031, PIPE); /* F_GETPIPE_SZ, F_SETPIPE_SZ */
    if (!pass_huge()) return 0;
    char *map = mmap(0, 2 * HUGE, 3, 0x22, -1, 0);
    if (map == (char *)-1) return 0;
    char *at = (char *)(((word)map + HUGE - 1) & ~(HUGE - 1));
    madvise(at, HUGE, 14); /* MADV_HUGEPAGE */
    for (long used = 0; all < max;) {
        if (used == HUGE) {
            if (madvise(at, HUGE, 4)) break; /* MADV_DONTNEED */
            used = 0;
        }
        long left = max - all, got = read(fd, at + used, left < PART ? left : PART);
        if (again(got)) continue;
        if (got <= 0) break;
        struct { char *at; word size; } part = {at + used, got};
        while (part.size) {
            long n = vmsplice(1, &part, 1, 0);
            if (again(n)) continue;
            if (n <= 0) break;
            part.at += n;
            part.size -= n;
        }
        all += got - (long)part.size;
        if (part.size) {
            lseek(fd, -(long)part.size, 1);
            break;
        }
        used += PART;
    }
    munmap(map, 2 * HUGE);
    return all;
}
