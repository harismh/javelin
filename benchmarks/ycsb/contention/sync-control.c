#define _POSIX_C_SOURCE 200809L
#include <errno.h>
#include <fcntl.h>
#include <inttypes.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

/* Disposable fsync control. The caller supplies a nonexistent file path. */
enum { PAGE = 16384, FILE_PAGES = 1024, DEFAULT_CYCLES = 12 };
static uint64_t now_ns(void) {
  struct timespec t;
  if (clock_gettime(CLOCK_MONOTONIC, &t)) { perror("clock_gettime"); exit(1); }
  return (uint64_t)t.tv_sec * 1000000000u + (uint64_t)t.tv_nsec;
}
static int write_page(int fd, off_t offset, const char *data) {
  size_t done = 0;
  while (done < PAGE) {
    ssize_t n = pwrite(fd, data + done, PAGE - done, offset + (off_t)done);
    if (n < 0 && errno == EINTR) continue;
    if (n <= 0) { if (!n) errno = EIO; return -1; }
    done += (size_t)n;
  }
  return 0;
}
int main(int argc, char **argv) {
  if (argc < 2 || argc > 3) {
    fprintf(stderr, "usage: %s fresh-file [cycles]\n", argv[0]); return 2;
  }
  long cycles = DEFAULT_CYCLES;
  if (argc == 3) {
    char *end;
    errno = 0;
    cycles = strtol(argv[2], &end, 10);
    if (errno || *end || cycles < 1 || cycles > 10000) {
      fprintf(stderr, "cycles must be 1..10000\n"); return 2;
    }
  }
  int fd = open(argv[1], O_WRONLY | O_CREAT | O_EXCL, 0600);
  if (fd < 0) { perror("open exclusive"); return 1; }
  struct stat owned, current;
  int have_stat = fstat(fd, &owned) == 0;
  int status = 1;
  char page[PAGE];
  memset(page, 0x5a, sizeof page);
  if (!have_stat || ftruncate(fd, (off_t)PAGE * FILE_PAGES)) { perror("size file"); goto done; }
  /* Allocate the file before timing, then synchronize the initial contents. */
  for (int i = 0; i < FILE_PAGES; ++i)
    if (write_page(fd, (off_t)i * PAGE, page)) { perror("initialize"); goto done; }
  if (fsync(fd)) { perror("initial fsync"); goto done; }
  const int orders[6][3] = {{1,9,16},{9,16,1},{16,1,9},
                             {16,9,1},{9,1,16},{1,16,9}};
  puts("cycle,position,page_bytes,pages,write_start_ns,sync_start_ns,sync_end_ns,sync_ns");
  uint64_t trial = 0;
  for (long cycle = 0; cycle < cycles; ++cycle) {
    for (int pos = 0; pos < 3; ++pos, ++trial) {
      int pages = orders[cycle % 6][pos];
      memset(page, (int)(trial % 251 + 1), sizeof page);
      uint64_t start = now_ns();
      for (int i = 0; i < pages; ++i) {
        off_t slot = (off_t)((trial * 37 + (uint64_t)i * 31) % FILE_PAGES);
        if (write_page(fd, slot * PAGE, page)) { perror("pwrite"); goto done; }
      }
      uint64_t sync_start = now_ns();
      if (fsync(fd)) { perror("fsync"); goto done; }
      uint64_t finish = now_ns();
      printf("%ld,%d,%d,%d,%" PRIu64 ",%" PRIu64 ",%" PRIu64 ",%" PRIu64 "\n",
             cycle, pos, PAGE, pages, start, sync_start, finish, finish - sync_start);
      fflush(stdout);
    }
  }
  status = 0;
done:
  /* Do not unlink a path that has been replaced by another process. */
  if (have_stat && !lstat(argv[1], &current) &&
      current.st_dev == owned.st_dev && current.st_ino == owned.st_ino) {
    if (unlink(argv[1])) { perror("unlink"); status = 1; }
  }
  if (close(fd)) { perror("close"); status = 1; }
  return status;
}
