/* Fork from this small executable, not from the Python fixture process. */
#define _GNU_SOURCE
#include <errno.h>
#include <inttypes.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/prctl.h>
#include <sys/resource.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

static int64_t ns(struct timespec t) {
    return (int64_t)t.tv_sec * 1000000000 + t.tv_nsec;
}

static int64_t us(struct timeval t) {
    return (int64_t)t.tv_sec * 1000000 + t.tv_usec;
}

int main(int argc, char **argv) {
    if (argc < 4) {
        fputs("usage: linux-contract-parent RESULT EXE ARG0 [ARG ...]\n", stderr);
        return 125;
    }
    pid_t parent = getpid();
    struct timespec start, end;
    if (clock_gettime(CLOCK_MONOTONIC, &start) < 0) {
        perror("start clock");
        return 125;
    }
    pid_t child = fork();
    if (child < 0) {
        perror("fork");
        return 125;
    }
    if (child == 0) {
        /* If a timed-out sample loses its launcher, do not orphan its tar. */
        const struct rlimit cap = {512UL << 20, 512UL << 20};
        if (prctl(PR_SET_PDEATHSIG, SIGKILL) < 0 || getppid() != parent ||
            setrlimit(RLIMIT_AS, &cap) < 0) {
            perror("child bounds");
            _exit(125);
        }
        execv(argv[2], argv + 3);
        perror("execv");
        _exit(126);
    }
    struct rusage usage;
    int status;
    while (wait4(child, &status, 0, &usage) < 0) {
        if (errno == EINTR)
            continue;
        perror("wait4");
        return 125;
    }
    if (clock_gettime(CLOCK_MONOTONIC, &end) < 0) {
        perror("end clock");
        return 125;
    }
    int code = WIFEXITED(status) ? WEXITSTATUS(status) : 128 + WTERMSIG(status);
    FILE *out = fopen(argv[1], "w");
    if (out == NULL) {
        perror("sample file");
        return 125;
    }
    int written = fprintf(out, "%d %" PRId64 " %" PRId64 " %" PRId64 " %ld\n",
                          code, us(usage.ru_utime), us(usage.ru_stime),
                          ns(end) - ns(start), usage.ru_maxrss);
    int closed = fclose(out);
    if (written < 0 || closed != 0) {
        perror("sample write");
        return 125;
    }
    return code;
}
