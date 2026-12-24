/* Passing a file on without copying it through this program's own memory. This stops at whatever it can't do and answers
 * how many bytes went out. The file's position is then right behind those, so that the caller goes on by reading and
 * writing, and meets the error itself if there is one. */

typedef unsigned long word;

long sendfile(int to, int from, long *offset, word n);
int *__errno_location(void);

/* For an output that is done with the bytes when the call returns. A pipe or a socket is not: it would hold on to the
 * file's own pages, and its reader would see what is written to the file later. */
long pass_direct(int fd, long max) {
    long all = 0;
    while (all < max) {
        long left = max - all, n = sendfile(1, fd, 0, left < 1l << 30 ? left : 1l << 30);
        if (n < 0 && *__errno_location() == 4) continue; /* EINTR */
        if (n <= 0) break;
        all += n;
    }
    return all;
}
