/* One instrumented A/B replay per process, including warmup. Each caller
 * owns its record. Only the batch leader sets the links and phase times.
 * The driver writes the file after joining every worker. */
#include "write_trace.h"
#include <errno.h>
#include <stdatomic.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <time.h>
#include <unistd.h>

enum { limit = 500000, events = 17 };
#ifdef TRACE_SYNC
enum { bytes, pages, calls, runs, spill_bytes, spill_pages, spill_calls, spill_runs,
       skipped, sync_calls, sync_ns, sync_start,
#ifdef TRACE_STALLS
       sync_cpu, journal_calls, journal_bytes, journal_short, journal_eintr,
       journal_ns, journal_cpu, journal_longest_start, journal_longest_ns,
#endif
       io_fields };
#endif
struct request {
    long batch;
    uint64_t enter, exit, stamps[events];
#ifdef TRACE_SYNC
    uint64_t io[io_fields];
#endif
#ifdef TRACE_APPLICATION
    uint64_t last, setup, change, snapshot, index, row, header;
    unsigned writes, next;
#endif
};
static struct request *rows;
static _Atomic long count;
static _Thread_local long current;
static long origin;

static uint64_t clock_ns(clockid_t clock) {
    struct timespec t;
    if (clock_gettime(clock, &t)) abort();
    return (uint64_t)t.tv_sec * 1000000000 + t.tv_nsec;
}

static uint64_t now(void) { return clock_ns(CLOCK_MONOTONIC); }

#ifdef TRACE_STALLS
void m0_journal_sample(uint64_t start, uint64_t wall, uint64_t cpu,
                       size_t requested, ssize_t result, int error) {
    if (!current) return;
    struct request *r = rows + current;
    /* Only the final commit frame is timed by append0..append1. */
    if (!r->stamps[5] || r->stamps[6]) return;
    uint64_t *io = r->io;
    ++io[journal_calls];
    if (result > 0) {
        io[journal_bytes] += (uint64_t)result;
        if ((size_t)result < requested) ++io[journal_short];
    } else if (result < 0 && error == EINTR) {
        ++io[journal_eintr];
    }
    io[journal_ns] += wall;
    io[journal_cpu] += cpu;
    if (!io[journal_longest_start] || wall > io[journal_longest_ns]) {
        io[journal_longest_start] = start;
        io[journal_longest_ns] = wall;
    }
}
#endif

#ifdef TRACE_SYNC
void m0_data_skip(void) {
    if (current) ++rows[current].io[skipped];
}

void m0_data_run(int spill) {
    if (!current) return;
    ++rows[current].io[runs];
    if (spill) ++rows[current].io[spill_runs];
}

ssize_t m0_data_write(ssize_t result, size_t pagesize, int spill) {
    if (current) {
        uint64_t *io = rows[current].io;
        ++io[calls];
        if (spill) ++io[spill_calls];
        if (result > 0) {
            io[bytes] += result;
            io[pages] += (uint64_t)result / pagesize;
            if (spill) {
                io[spill_bytes] += result;
                io[spill_pages] += (uint64_t)result / pagesize;
            }
        }
    }
    return result;
}

int m0_data_fsync(int fd) {
    if (!current) return fsync(fd);
#ifdef TRACE_STALLS
    uint64_t cpu = clock_ns(CLOCK_THREAD_CPUTIME_ID);
#endif
    uint64_t start = now();
    int rc = fsync(fd);
    int saved_errno = errno;
    uint64_t elapsed = now() - start;
#ifdef TRACE_STALLS
    rows[current].io[sync_cpu] += clock_ns(CLOCK_THREAD_CPUTIME_ID) - cpu;
#endif
    if (!rows[current].io[sync_calls]++) rows[current].io[sync_start] = start;
    rows[current].io[sync_ns] += elapsed;
    errno = saved_errno;
    return rc;
}
#endif

void m0_start(void) {
    rows = calloc(limit + 1, sizeof *rows);
    if (!rows) abort();
    count = 0;
    origin = 0;
}

void m0_origin(long start) { origin = start; }

long m0_enter(void) {
    if (!rows) return 0;
    current = atomic_fetch_add_explicit(&count, 1, memory_order_relaxed) + 1;
    if (current > limit) abort();
    rows[current].batch = current;
    rows[current].enter = now();
    return current;
}

void m0_member(long request) {
    if (current) rows[request].batch = current;
}

#ifdef TRACE_APPLICATION
/* Changes repeat for each logical transaction. Setup and header writes
 * happen once per physical batch. Only the leader owns these counters. */
static void application(struct request *r, unsigned step) {
    uint64_t t = now();
    if (r->next != step && !(step == 5 && !r->next && r->writes)) abort();
    switch (step) {
        case 0: /* enter changes */
            if (!r->writes++) r->setup = t - r->stamps[1];
            break;
        case 1: r->change += t - r->last; break;
        case 2: r->snapshot += t - r->last; break;
        case 3: r->index += t - r->last; break;
        case 4: r->row += t - r->last; break;
        case 5: break; /* enter persist-header! */
        case 6: r->header = t - r->last; break;
        default: abort();
    }
    r->last = t;
    r->next = step == 4 ? 0 : step + 1;
}
#endif

void m0_mark(int event) {
    if (!current) return;
#ifdef TRACE_APPLICATION
    if (event >= events) {
        application(rows + current, event - events);
        return;
    }
    if (event == 2 && rows[current].next != 7) abort();
#endif
    if (event < 0 || event >= events) abort();
    uint64_t *stamp = &rows[current].stamps[event];
    /* A retry or a fallback with multiple commits would mix intervals. */
    if (*stamp) abort();
    *stamp = now();
}

void m0_exit(void) {
    if (current) rows[current].exit = now();
    current = 0;
}

void m0_save(void) {
    const char *path = getenv("JAVELIN_WRITE_TRACE");
    FILE *out = path ? fopen(path, "wx") : NULL;
    if (!out || !origin) abort();
    fputs("request,batch,origin,enter,exit,lead,apply0,apply1,encode0,encode1,append0,append1,"
          "wal0,wal1,commit0,pages0,sync0,meta0,meta1,commit1,publish0,publish1", out);
#ifdef TRACE_APPLICATION
    fputs(",writes,setup_ns,change_ns,snapshot_ns,index_ns,row_ns,header_ns", out);
#endif
#ifdef TRACE_SYNC
    fputs(",data_write_bytes,data_write_pages,data_write_calls,data_write_runs,"
          "spill_write_bytes,spill_write_pages,spill_write_calls,spill_write_runs,"
          "skipped_flush_entries,data_fsync_calls,data_fsync_ns,data_fsync_start_ns", out);
#ifdef TRACE_STALLS
    fputs(",data_fsync_cpu_ns,journal_write_calls,journal_write_bytes,journal_write_short,"
          "journal_write_eintr,journal_write_ns,journal_write_cpu_ns,"
          "journal_longest_start_ns,journal_longest_ns", out);
#endif
#endif
    fputc('\n', out);
    for (long i = 1; i <= count; ++i) {
        const struct request *r = rows + i;
        fprintf(out, "%ld,%ld,%ld,%llu,%llu", i, r->batch, origin,
                (unsigned long long)r->enter, (unsigned long long)r->exit);
        for (int j = 0; j < events; ++j)
            fprintf(out, ",%llu", (unsigned long long)rows[r->batch].stamps[j]);
#ifdef TRACE_APPLICATION
        fprintf(out, ",%u,%llu,%llu,%llu,%llu,%llu,%llu", r->writes,
                (unsigned long long)r->setup, (unsigned long long)r->change,
                (unsigned long long)r->snapshot, (unsigned long long)r->index,
                (unsigned long long)r->row, (unsigned long long)r->header);
#endif
#ifdef TRACE_SYNC
        for (int j = 0; j < io_fields; ++j)
            fprintf(out, ",%llu", (unsigned long long)(r->batch == i ? r->io[j] : 0));
#endif
        fputc('\n', out);
    }
    if (ferror(out) || fclose(out)) abort();
    free(rows);
    rows = NULL;
}
