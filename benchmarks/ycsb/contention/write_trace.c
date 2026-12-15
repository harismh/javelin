/* One instrumented A/B replay per process, including warmup. Each caller
 * owns its record. Only the batch leader sets the links and phase times.
 * The driver writes the file after joining every worker. */
#include "write_trace.h"
#include <stdatomic.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <time.h>

enum { limit = 500000, events = 17 };
struct request {
    long batch;
    uint64_t enter, exit, stamps[events];
};
static struct request *rows;
static _Atomic long count;
static _Thread_local long current;
static long origin;

static uint64_t now(void) {
    struct timespec t;
    if (clock_gettime(CLOCK_MONOTONIC, &t)) abort();
    return (uint64_t)t.tv_sec * 1000000000 + t.tv_nsec;
}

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

void m0_mark(int event) {
    if (!current) return;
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
          "wal0,wal1,commit0,pages0,sync0,meta0,meta1,commit1,publish0,publish1\n", out);
    for (long i = 1; i <= count; ++i) {
        const struct request *r = rows + i;
        fprintf(out, "%ld,%ld,%ld,%llu,%llu", i, r->batch, origin,
                (unsigned long long)r->enter, (unsigned long long)r->exit);
        for (int j = 0; j < events; ++j)
            fprintf(out, ",%llu", (unsigned long long)rows[r->batch].stamps[j]);
        fputc('\n', out);
    }
    if (ferror(out) || fclose(out)) abort();
    free(rows);
    rows = NULL;
}
