/* Owned known-state fixture. No sleep, signal change, synthetic write, or tar source. */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <unistd.h>

int main(int argc, char **argv) {
    if (argc != 3) return 64;
    const char *mode = argv[2];
    if (strcmp(mode, "zero") && strcmp(mode, "partial") && strcmp(mode, "complete-partial")) return 64;
#if defined(__linux__) && defined(F_GETPIPE_SZ)
    long page = sysconf(_SC_PAGESIZE);
    int p[2];
    if (page <= 0 || page > 65536 || page % 2048 || pipe(p)) goto fail;
    int capacity = fcntl(p[1], F_GETPIPE_SZ);
    if (capacity < 2 * page) goto fail;
    if (fcntl(p[1], F_SETFL, fcntl(p[1], F_GETFL) | O_NONBLOCK) < 0 ||
        fcntl(p[0], F_SETFL, fcntl(p[0], F_GETFL) | O_NONBLOCK) < 0) goto fail;
    unsigned char *buffer = malloc((size_t)page);
    if (!buffer) goto fail;
    memset(buffer, 0x55, (size_t)page);
    long filled = 0;
    for (;;) {
        ssize_t n = write(p[1], buffer, (size_t)page);
        if (n > 0) { filled += n; if (filled > capacity) goto fail; continue; }
        if (n < 0 && errno == EINTR) continue;
        if (n < 0 && errno == EAGAIN) break;
        goto fail;
    }
    if (filled != capacity) goto fail;
    long drain = strcmp(mode, "zero") ? 2 * page : 0;
    long drained = 0;
    while (drained < drain) {
        ssize_t n = read(p[0], buffer, (size_t)page);
        if (n < 0 && errno == EINTR) continue;
        if (n <= 0) goto fail;
        for (ssize_t i = 0; i < n; ++i) if (buffer[i] != 0x55) goto fail;
        drained += n;
    }
    int queued = 0;
    if (drained != drain || ioctl(p[0], FIONREAD, &queued) || queued != capacity - drain ||
        fcntl(p[1], F_GETPIPE_SZ) != capacity) goto fail;
    long record = !strcmp(mode, "complete-partial") ? 5 * page / 4 : 5 * page / 2;
    int reader = fcntl(p[0], F_DUPFD_CLOEXEC, 10);
    int writer = fcntl(p[1], F_DUPFD_CLOEXEC, 10);
    if (reader < 0 || writer < 0) goto fail;
    close(p[0]); close(p[1]);
    if (dup2(writer, 3) != 3 || dup2(reader, 4) != 4) goto fail;
    close(reader); close(writer);
    char d[32], r[32], c[32], q[32];
    snprintf(d, sizeof d, "%ld", drain); snprintf(r, sizeof r, "%ld", record);
    snprintf(c, sizeof c, "%d", capacity); snprintf(q, sizeof q, "%ld", page);
    dprintf(1, "STATE page=%ld capacity=%d filled=%ld drained=%ld queued=%d record=%ld request=%ld\n",
            page, capacity, filled, drain, queued, record, 3 * record);
    char *args[] = {argv[1], d, r, c, q, argv[2], NULL};
    execv(argv[1], args);
fail:
    dprintf(2, "FAIL cz-filter-progress-%s: cannot establish Linux pipe state (errno=%d)\n", mode, errno);
    return 1;
#else
    printf("SKIP cz-filter-progress-%s: host has no fixed Linux F_GETPIPE_SZ state; pipes may grow dynamically\n", mode);
    return 77;
#endif
}
