/* Diagnostic interposition only. Never used by conformance comparisons.
 * Log libc pipe/fork/exec/read/write ordering, requested byte counts, pipe
 * capacity, returned counts and errno. No delays, signals or fd-map changes.
 * Logging uses raw syscalls so it cannot recurse through these wrappers.
 */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <spawn.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/syscall.h>
#include <sys/types.h>
#include <time.h>
#include <unistd.h>

static void event(const char *op, int fd, long n, long result, int error,
                  const char *detail) {
    int saved = errno;
    const char *path = getenv("HOARD_TRACE_LOG");
    if (path && *path) {
        struct timespec t;
        clock_gettime(CLOCK_MONOTONIC, &t);
        char line[768];
        int length = snprintf(line, sizeof line,
            "%lld.%09ld pid=%ld ppid=%ld op=%s fd=%d n=%ld result=%ld errno=%d %s\n",
            (long long)t.tv_sec, t.tv_nsec, (long)getpid(), (long)getppid(),
            op, fd, n, result, error, detail ? detail : "");
        if (length > 0 && (size_t)length < sizeof line) {
            int log = (int)syscall(SYS_openat, AT_FDCWD, path,
                                  O_WRONLY | O_CREAT | O_APPEND | O_CLOEXEC, 0600);
            if (log >= 0) {
                (void)syscall(SYS_write, log, line, (size_t)length);
                (void)syscall(SYS_close, log);
            }
        }
    }
    errno = saved;
}

int pipe(int p[2]) {
    int (*real)(int[2]) = dlsym(RTLD_NEXT, "pipe");
    int result = real(p), error = errno;
    char text[160];
    snprintf(text, sizeof text, "read=%d write=%d capacity=%d", result ? -1 : p[0],
             result ? -1 : p[1], result ? -1 : fcntl(p[1], F_GETPIPE_SZ));
    event("pipe", -1, 0, result, result < 0 ? error : 0, text);
    errno = error;
    return result;
}

int pipe2(int p[2], int flags) {
    int (*real)(int[2], int) = dlsym(RTLD_NEXT, "pipe2");
    int result = real(p, flags), error = errno;
    char text[160];
    snprintf(text, sizeof text, "read=%d write=%d capacity=%d flags=%d", result ? -1 : p[0],
             result ? -1 : p[1], result ? -1 : fcntl(p[1], F_GETPIPE_SZ), flags);
    event("pipe2", -1, 0, result, result < 0 ? error : 0, text);
    errno = error;
    return result;
}

pid_t fork(void) {
    pid_t (*real)(void) = dlsym(RTLD_NEXT, "fork");
    event("fork-before", -1, 0, 0, 0, "");
    pid_t result = real();
    int error = errno;
    event("fork-after", -1, 0, result, result < 0 ? error : 0, "");
    errno = error;
    return result;
}

int execve(const char *path, char *const argv[], char *const envp[]) {
    int (*real)(const char *, char *const[], char *const[]) = dlsym(RTLD_NEXT, "execve");
    event("execve-before", -1, 0, 0, 0, path);
    int result = real(path, argv, envp), error = errno;
    event("execve-failed", -1, 0, result, error, path);
    errno = error;
    return result;
}

int posix_spawn(pid_t *pid, const char *path, const posix_spawn_file_actions_t *actions,
                const posix_spawnattr_t *attrs, char *const argv[], char *const envp[]) {
    int (*real)(pid_t *, const char *, const posix_spawn_file_actions_t *,
                const posix_spawnattr_t *, char *const[], char *const[]) = dlsym(RTLD_NEXT, "posix_spawn");
    event("spawn-before", -1, 0, 0, 0, path);
    int result = real(pid, path, actions, attrs, argv, envp), error = errno;
    event("spawn-after", -1, 0, result ? -1 : *pid, result, path);
    errno = error;
    return result;
}

ssize_t write(int fd, const void *buffer, size_t n) {
    ssize_t (*real)(int, const void *, size_t) = dlsym(RTLD_NEXT, "write");
    char text[80];
    int saved = errno;
    snprintf(text, sizeof text, "capacity=%d", fcntl(fd, F_GETPIPE_SZ));
    errno = saved;
    event("write-before", fd, (long)n, 0, 0, text);
    ssize_t result = real(fd, buffer, n);
    int error = errno;
    event("write-after", fd, (long)n, result, result < 0 ? error : 0, "");
    errno = error;
    return result;
}

ssize_t read(int fd, void *buffer, size_t n) {
    ssize_t (*real)(int, void *, size_t) = dlsym(RTLD_NEXT, "read");
    event("read-before", fd, (long)n, 0, 0, "");
    ssize_t result = real(fd, buffer, n);
    int error = errno;
    event("read-after", fd, (long)n, result, result < 0 ? error : 0, "");
    errno = error;
    return result;
}

int close(int fd) {
    int (*real)(int) = dlsym(RTLD_NEXT, "close");
    int result = real(fd), error = errno;
    event("close", fd, 0, result, result < 0 ? error : 0, "");
    errno = error;
    return result;
}
