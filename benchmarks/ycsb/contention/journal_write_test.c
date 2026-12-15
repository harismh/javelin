/* Deterministic test for the trace wrapper's transparent syscall results.
 * cc -DTRACE_STALLS -Dwrite=mock_write journal_write.c journal_write_test.c -o test-journal-write
 */
#include "write_trace.h"
#include <assert.h>
#include <errno.h>
#include <stdint.h>
#include <sys/types.h>

static unsigned attempts;
static unsigned samples;
static const ssize_t results[] = {-1, 2, 3};
static const int errors[] = {EINTR, 0, 0};
static const size_t requests[] = {5, 5, 3};
static const char payload[] = "hello";

ssize_t mock_write(int fd, const void *src, size_t size) {
    assert(attempts < 3 && fd == 7 && requests[attempts] == size);
    assert(src == payload + (attempts == 2 ? 2 : 0));
    errno = errors[attempts];
    return results[attempts++];
}

void m0_journal_sample(uint64_t start, uint64_t wall, uint64_t cpu,
                       size_t requested, ssize_t result, int error) {
    (void)wall;
    (void)cpu;
    assert(samples < 3 && start && requested == requests[samples]);
    assert(result == results[samples] && error == errors[samples]);
    ++samples;
    errno = EINVAL;
}

int main(void) {
    assert(m0_journal_write(7, payload, 5) == -1 && errno == EINTR);
    assert(m0_journal_write(7, payload, 5) == 2 && errno == 0);
    assert(m0_journal_write(7, payload + 2, 3) == 3 && errno == 0);
    assert(attempts == 3 && samples == 3);
}
