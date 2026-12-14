/* Test-only counts of source reads, archive writes, and PID queries. */
#define _GNU_SOURCE
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/stat.h>
#include <unistd.h>
#ifndef __APPLE__
#include <dlfcn.h>
#endif

static const char *receipt;
static struct stat input[4];
static unsigned inputs, reads, writes, pids;
static size_t bytes;

__attribute__((constructor)) static void start(void) {
    receipt = getenv("HOARD_SMALL_CREATE_COUNTS");
    for (unsigned i = 0; i < 4; ++i) {
        char name[] = "file-0";
        name[5] += (char)i;
        if (stat(name, &input[inputs]) == 0) ++inputs;
    }
}

__attribute__((destructor)) static void finish(void) {
    if (!receipt) return;
    FILE *out = fopen(receipt, "w");
    if (out) {
        fprintf(out, "%u %zu %u %u\n", reads, bytes, writes, pids);
        fclose(out);
    }
}

static int same(const struct stat *a, const struct stat *b) {
    return a->st_dev == b->st_dev && a->st_ino == b->st_ino;
}

#ifdef __APPLE__
static ssize_t counted_read(int fd, void *buf, size_t size) {
    ssize_t n = read(fd, buf, size);
#else
ssize_t read(int fd, void *buf, size_t size) {
    ssize_t (*original)(int, void *, size_t) = dlsym(RTLD_NEXT, "read");
    if (!original) _exit(125);
    ssize_t n = original(fd, buf, size);
#endif
    int saved = errno;
    struct stat opened;
    if (receipt && fstat(fd, &opened) == 0) {
        for (unsigned i = 0; i < inputs; ++i) {
            if (same(&opened, &input[i])) {
                ++reads;
                if (n > 0) bytes += (size_t)n;
                break;
            }
        }
    }
    errno = saved;
    return n;
}

#ifdef __APPLE__
static ssize_t counted_write(int fd, const void *buf, size_t size) {
    ssize_t n = write(fd, buf, size);
#else
ssize_t write(int fd, const void *buf, size_t size) {
    ssize_t (*original)(int, const void *, size_t) = dlsym(RTLD_NEXT, "write");
    if (!original) _exit(125);
    ssize_t n = original(fd, buf, size);
#endif
    int saved = errno;
    struct stat opened, archive;
    if (receipt && fstat(fd, &opened) == 0 && stat("output.tar", &archive) == 0 &&
        same(&opened, &archive)) ++writes;
    errno = saved;
    return n;
}

#ifdef __APPLE__
static pid_t counted_getpid(void) {
    ++pids;
    return getpid();
}
#else
pid_t getpid(void) {
    pid_t (*original)(void) = dlsym(RTLD_NEXT, "getpid");
    if (!original) _exit(125);
    ++pids;
    return original();
}
#endif

#ifdef __APPLE__
__attribute__((used, section("__DATA,__interpose")))
static const struct { const void *replacement, *original; } hooks[] = {
    {counted_read, read}, {counted_write, write}, {counted_getpid, getpid},
};
#endif
