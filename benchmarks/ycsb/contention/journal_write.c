/* Only linked into a private write-trace build. */
#include "write_trace.h"
#include <errno.h>
#include <stdint.h>
#include <stdlib.h>
#include <time.h>
#include <unistd.h>

static uint64_t ns(clockid_t id) {
    struct timespec ts;
    if (clock_gettime(id, &ts) != 0) abort();
    return (uint64_t)ts.tv_sec * 1000000000 + (uint64_t)ts.tv_nsec;
}

ssize_t m0_journal_write(int fd, const void *src, size_t size) {
    uint64_t cpu_start = ns(CLOCK_THREAD_CPUTIME_ID);
    uint64_t start = ns(CLOCK_MONOTONIC);
    ssize_t written = write(fd, src, size);
    int saved_errno = errno;
    uint64_t end = ns(CLOCK_MONOTONIC);
    uint64_t cpu_end = ns(CLOCK_THREAD_CPUTIME_ID);
    m0_journal_sample(start, end - start, cpu_end - cpu_start,
                      size, written, written < 0 ? saved_errno : 0);
    errno = saved_errno;
    return written;
}
