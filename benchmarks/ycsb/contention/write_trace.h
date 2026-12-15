/* Linked only into the diagnostic copy of DLMDB. */
#pragma once
#ifdef TRACE_SYNC
#include <stddef.h>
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
#ifdef __cplusplus
}
#endif
