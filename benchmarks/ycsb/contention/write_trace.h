/* Linked only into the diagnostic copy of DLMDB. */
#pragma once
#ifdef __cplusplus
extern "C" {
#endif
void m0_start(void);
long m0_enter(void);
void m0_member(long request);
void m0_mark(int event);
void m0_exit(void);
void m0_save(void);
#ifdef __cplusplus
}
#endif
