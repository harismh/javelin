/* Low-rate, same-volume diagnostic. Stop by closing stdin or sending a byte.
 * Usage: sync-sentinel fresh-file > samples.csv
 * The file must not exist. Output is buffered until the run ends.
 */
#define _POSIX_C_SOURCE 200809L
#include <errno.h>
#include <fcntl.h>
#include <inttypes.h>
#include <poll.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

enum { PAGE = 16384, FILE_PAGES = 64, CAPACITY = 12000, PERIOD_MS = 50 };
static const uint64_t period_ns = (uint64_t)PERIOD_MS * 1000000;
struct sample {
    uint64_t scheduled, start, written, end, cpu_ns, gap, late;
};
static struct sample samples[CAPACITY];
static volatile sig_atomic_t stopped;
static void stop_signal(int sig) { (void)sig; stopped = 1; }

static uint64_t clock_ns(clockid_t clock) {
    struct timespec t;
    if (clock_gettime(clock, &t)) { perror("clock_gettime"); exit(1); }
    return (uint64_t)t.tv_sec * 1000000000 + (uint64_t)t.tv_nsec;
}
static int write_page(int fd, off_t offset, const char *page) {
    size_t n = 0;
    while (n < PAGE) {
        ssize_t r = pwrite(fd, page + n, PAGE - n, offset + (off_t)n);
        if (r < 0 && errno == EINTR) continue;
        if (r <= 0) { if (!r) errno = EIO; return -1; }
        n += (size_t)r;
    }
    return 0;
}
/* Wait for the next deadline or a stop byte/EOF. No catch-up burst. */
static int wait_until(uint64_t deadline) {
    struct pollfd p = { STDIN_FILENO, POLLIN, 0 };
    while (!stopped) {
        uint64_t now = clock_ns(CLOCK_MONOTONIC);
        if (now >= deadline) return 0;
        int ms = (int)((deadline - now + 999999) / 1000000);
        int r = poll(&p, 1, ms);
        if (r > 0) return 1;
        if (r < 0 && errno != EINTR) { perror("poll"); return -1; }
    }
    return 1;
}
int main(int argc, char **argv) {
    if (argc != 2) { fprintf(stderr, "usage: %s fresh-file\n", argv[0]); return 2; }
    struct sigaction sa;
    memset(&sa, 0, sizeof sa);
    sa.sa_handler = stop_signal;
    sigemptyset(&sa.sa_mask);
    if (sigaction(SIGINT, &sa, NULL) || sigaction(SIGTERM, &sa, NULL)) {
        perror("sigaction"); return 1;
    }
    int fd = open(argv[1], O_WRONLY | O_CREAT | O_EXCL, 0600);
    if (fd < 0) { perror("open exclusive"); return 1; }
    struct stat owned, current;
    int identified = fstat(fd, &owned) == 0, status = 1;
    size_t count = 0;
    char page[PAGE];
    memset(page, 0x5a, sizeof page);
    if (!identified) { perror("fstat"); goto done; }
    for (int i = 0; i < FILE_PAGES; ++i)
        if (write_page(fd, (off_t)i * PAGE, page)) { perror("initialize"); goto done; }
    if (fsync(fd)) { perror("initial fsync"); goto done; }
    fprintf(stderr, "ready\n");
    fflush(stderr);
    uint64_t deadline = clock_ns(CLOCK_MONOTONIC), previous = 0;
    while (!stopped && count < CAPACITY) {
        int wait = wait_until(deadline);
        if (wait < 0) goto done;
        if (wait > 0) break;
        struct sample *s = &samples[count];
        s->scheduled = deadline;
        s->start = clock_ns(CLOCK_MONOTONIC);
        s->gap = previous ? s->start - previous : 0;
        s->late = s->start - deadline;
        memset(page, (int)(count % 251 + 1), sizeof page);
        if (write_page(fd, (off_t)(count % FILE_PAGES) * PAGE, page)) {
            perror("pwrite"); goto done;
        }
        s->written = clock_ns(CLOCK_MONOTONIC);
        uint64_t cpu = clock_ns(CLOCK_THREAD_CPUTIME_ID);
        if (fsync(fd)) { perror("fsync"); goto done; }
        s->cpu_ns = clock_ns(CLOCK_THREAD_CPUTIME_ID) - cpu;
        s->end = clock_ns(CLOCK_MONOTONIC);
        previous = s->start;
        ++count;
        deadline += period_ns;
        if (deadline <= s->end) deadline = s->end + period_ns;
    }
    status = count == CAPACITY ? 2 : 0;
    if (status) fprintf(stderr, "sample capacity reached\n");
done:
    /* Never unlink a path that no longer names our open file. */
    if (identified && !lstat(argv[1], &current) &&
        current.st_dev == owned.st_dev && current.st_ino == owned.st_ino) {
        if (unlink(argv[1])) { perror("unlink"); status = 1; }
    }
    if (close(fd)) { perror("close"); status = 1; }
    puts("sample,scheduled_ns,write_start_ns,write_end_ns,sync_end_ns,write_ns,sync_ns,sync_cpu_ns,start_gap_ns,late_ns,page_bytes");
    for (size_t i = 0; i < count; ++i) {
        struct sample *s = &samples[i];
        printf("%zu,%" PRIu64 ",%" PRIu64 ",%" PRIu64 ",%" PRIu64
               ",%" PRIu64 ",%" PRIu64 ",%" PRIu64 ",%" PRIu64 ",%" PRIu64 ",%d\n",
               i, s->scheduled, s->start, s->written, s->end, s->written - s->start,
               s->end - s->written, s->cpu_ns, s->gap, s->late, PAGE);
    }
    if (fflush(stdout) || ferror(stdout)) status = 1;
    return status;
}
