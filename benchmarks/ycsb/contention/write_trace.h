/* Linked only into the diagnostic copy of DLMDB. */
#pragma once
#if defined(TRACE_SYNC) || defined(TRACE_STALLS)
#include <stddef.h>
#include <stdint.h>
#include <sys/types.h>
#endif
#ifdef __cplusplus
extern "C" {
#endif
void m0_start(void);
void m0_origin(long start);
long m0_enter(void);
void m0_member(long request);
void m0_mark(int event);
void m0_exit(void);
void m0_save(void);
#ifdef TRACE_SYNC
void m0_data_skip(void);
void m0_data_run(int spill);
ssize_t m0_data_write(ssize_t result, size_t pagesize, int spill);
int m0_data_fsync(int fd);
#endif
#ifdef TRACE_STALLS
ssize_t m0_journal_write(int fd, const void *src, size_t size);
void m0_journal_sample(uint64_t start_ns, uint64_t wall_ns, uint64_t cpu_ns,
                       size_t requested, ssize_t result, int write_errno);
#endif
#ifdef __cplusplus
}
#endif
