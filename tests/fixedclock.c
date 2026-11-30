/* Test shim: a frozen wall clock for a dynamically linked
 * process. Every CLOCK_REALTIME reading (clock_gettime, timespec_get,
 * gettimeofday, time) answers FIXED_CLOCK seconds and FIXED_CLOCK_NS
 * nanoseconds; other clocks pass through. Our own code, preloaded with
 * LD_PRELOAD; it changes no file timestamps. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <stdlib.h>
#include <sys/time.h>
#include <time.h>

static void fixed(struct timespec *ts)
{
    const char *s = getenv("FIXED_CLOCK");
    const char *n = getenv("FIXED_CLOCK_NS");
    ts->tv_sec = s ? (time_t) atoll(s) : 0;
    ts->tv_nsec = n ? atol(n) : 0;
}

int clock_gettime(clockid_t id, struct timespec *ts)
{
    static int (*real)(clockid_t, struct timespec *);
    if (id == CLOCK_REALTIME || id == CLOCK_REALTIME_COARSE) {
        fixed(ts);
        return 0;
    }
    if (!real)
        real = (int (*)(clockid_t, struct timespec *)) dlsym(RTLD_NEXT, "clock_gettime");
    return real(id, ts);
}

int timespec_get(struct timespec *ts, int base)
{
    if (base != TIME_UTC)
        return 0;
    fixed(ts);
    return base;
}

int gettimeofday(struct timeval *tv, void *tz)
{
    (void) tz;
    if (tv) {
        struct timespec ts;
        fixed(&ts);
        tv->tv_sec = ts.tv_sec;
        tv->tv_usec = ts.tv_nsec / 1000;
    }
    return 0;
}

time_t time(time_t *t)
{
    struct timespec ts;
    fixed(&ts);
    if (t)
        *t = ts.tv_sec;
    return ts.tv_sec;
}
