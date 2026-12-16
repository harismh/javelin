/* Diagnostic-only commit timing for the private benchmark library. */
#ifndef JAVELIN_DLMDB_COMMIT_TRACE_H
#define JAVELIN_DLMDB_COMMIT_TRACE_H

#include <errno.h>
#include <inttypes.h>
#include <pthread.h>
#include <stdatomic.h>
#include <stdio.h>
#include <stdlib.h>
#include <time.h>

enum trace_stage {
    TRACE_FLUSH, TRACE_SYNC, TRACE_META, TRACE_FSYNC, TRACE_META_PWRITE,
    TRACE_STAGES
};

struct trace_time { uint64_t wall, cpu; };
struct trace_sample {
    uint64_t start, thread, txnid;
    uint32_t flags;
    int rc;
    struct trace_time total, stage[TRACE_STAGES];
    unsigned calls[TRACE_STAGES];
};

enum { TRACE_CAPACITY = 262144 };
static struct trace_sample *trace_rows;
static _Atomic size_t trace_count;
static FILE *trace_output;
static _Thread_local struct trace_sample *trace_active;

static uint64_t trace_ns(clockid_t id) {
    struct timespec t;
    if (clock_gettime(id, &t) != 0) abort();
    return (uint64_t)t.tv_sec * UINT64_C(1000000000) + t.tv_nsec;
}

static struct trace_time trace_clock(void) {
    int saved = errno;
    struct trace_time t;
    t.wall = trace_ns(CLOCK_MONOTONIC);
    t.cpu = trace_ns(CLOCK_THREAD_CPUTIME_ID);
    errno = saved;
    return t;
}

static struct trace_time trace_elapsed(struct trace_time since) {
    struct trace_time now = trace_clock();
    return (struct trace_time){now.wall - since.wall, now.cpu - since.cpu};
}

static void trace_dump(void) {
    size_t count = atomic_load_explicit(&trace_count, memory_order_relaxed);
    if (count > TRACE_CAPACITY) abort();
    fputs("start_ns,thread,txnid,flags,rc,total_wall_ns,total_cpu_ns", trace_output);
    const char *stages[] = {"flush", "sync", "meta", "fsync", "meta_pwrite"};
    for (unsigned i = 0; i < TRACE_STAGES; i++)
        fprintf(trace_output, ",%s_wall_ns,%s_cpu_ns,%s_calls", stages[i], stages[i], stages[i]);
    fputc('\n', trace_output);
    for (size_t i = 0; i < count; i++) {
        const struct trace_sample *row = &trace_rows[i];
        fprintf(trace_output, "%" PRIu64 ",%" PRIu64 ",%" PRIu64 ",%u,%d,%" PRIu64 ",%" PRIu64,
                row->start, row->thread, row->txnid, row->flags, row->rc,
                row->total.wall, row->total.cpu);
        for (unsigned j = 0; j < TRACE_STAGES; j++)
            fprintf(trace_output, ",%" PRIu64 ",%" PRIu64 ",%u",
                    row->stage[j].wall, row->stage[j].cpu, row->calls[j]);
        fputc('\n', trace_output);
    }
    if (ferror(trace_output) || fclose(trace_output)) abort();
    free(trace_rows);
}

__attribute__((constructor)) static void trace_init(void) {
    const char *path = getenv("JAVELIN_NATIVE_COMMIT_TRACE");
    if (!path || !*path) return;
    trace_rows = calloc(TRACE_CAPACITY, sizeof(*trace_rows));
    if (!trace_rows || !(trace_output = fopen(path, "wx")) || atexit(trace_dump)) {
        perror("open DLMDB commit trace");
        abort();
    }
}

static void trace_record(const struct trace_sample *sample) {
    size_t index = atomic_fetch_add_explicit(&trace_count, 1, memory_order_relaxed);
    if (index >= TRACE_CAPACITY) abort();
    trace_rows[index] = *sample;
}

/* Preserve errno for DLMDB's error handling. Clock reads are the only
 * added work inside the measured stage. Nesting allows syscall timing
 * inside the encompassing sync and metadata stages. */
#define TRACE_CALL(stage_idx, expr) __extension__ ({ \
    __typeof__(expr) result; \
    if (trace_active) { \
        struct trace_time start = trace_clock(); \
        result = (expr); \
        struct trace_time elapsed = trace_elapsed(start); \
        trace_active->stage[stage_idx].wall += elapsed.wall; \
        trace_active->stage[stage_idx].cpu += elapsed.cpu; \
        trace_active->calls[stage_idx]++; \
    } else { \
        result = (expr); \
    } \
    result; \
})

#endif
