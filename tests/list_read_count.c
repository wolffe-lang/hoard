/* Test only: count bytes returned by libc read on the named archive or pipe.
 * Do not alter any read, descriptor position, or errno. */
#define _GNU_SOURCE
#include <errno.h>
#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/stat.h>
#include <unistd.h>
#ifndef __APPLE__
#include <dlfcn.h>
#endif

static const char *result;
static struct stat input;
static uintmax_t bytes;
static int ready;

__attribute__((constructor)) static void start(void) {
    const char *path = getenv("HOARD_COUNT_INPUT");
    result = getenv("HOARD_COUNT_RESULT");
    if (path && result) ready = (*path ? stat(path, &input) : fstat(0, &input)) == 0;
}

__attribute__((destructor)) static void finish(void) {
    if (!ready) return;
    FILE *out = fopen(result, "w");
    if (out) {
        fprintf(out, "%" PRIuMAX "\n", bytes);
        fclose(out);
    }
}

#ifdef __APPLE__
static ssize_t counted_read(int fd, void *buf, size_t size) {
    ssize_t count = read(fd, buf, size);
#else
ssize_t read(int fd, void *buf, size_t size) {
    ssize_t (*original)(int, void *, size_t) = dlsym(RTLD_NEXT, "read");
    if (!original) _exit(125);
    ssize_t count = original(fd, buf, size);
#endif
    int saved = errno;
    if (ready && count > 0) {
        struct stat st;
        if (fstat(fd, &st) == 0 && st.st_dev == input.st_dev && st.st_ino == input.st_ino)
            bytes += (uintmax_t)count;
    }
    errno = saved;
    return count;
}

#ifdef __APPLE__
__attribute__((used, section("__DATA,__interpose")))
static const struct { const void *replacement, *original; } hook = {counted_read, read};
#endif
