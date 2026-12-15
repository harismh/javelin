/* macOS whole-device counters. Stop when the controlling pipe closes. */
#include <CoreFoundation/CoreFoundation.h>
#include <IOKit/IOBSD.h>
#include <IOKit/IOKitLib.h>
#include <inttypes.h>
#include <poll.h>
#include <stdio.h>
#include <time.h>
#include <unistd.h>

static int sample(io_registry_entry_t driver) {
    CFDictionaryRef stats = IORegistryEntryCreateCFProperty(
        driver, CFSTR("Statistics"), kCFAllocatorDefault, 0);
    struct timespec t;
    if (!stats || CFGetTypeID(stats) != CFDictionaryGetTypeID()) return 1;
    if (clock_gettime(CLOCK_MONOTONIC, &t)) return 1;
    CFStringRef keys[] = {CFSTR("Bytes (Write)"), CFSTR("Operations (Write)"),
                          CFSTR("Bytes (Read)"), CFSTR("Operations (Read)")};
    int64_t counters[4];
    for (int i = 0; i < 4; ++i) {
        CFNumberRef n = CFDictionaryGetValue(stats, keys[i]);
        if (!n || CFGetTypeID(n) != CFNumberGetTypeID() ||
            !CFNumberGetValue(n, kCFNumberSInt64Type, &counters[i])) return 1;
    }
    CFRelease(stats);
    printf("%" PRId64 ",%" PRId64 ",%" PRId64 ",%" PRId64 ",%" PRId64 "\n",
           (int64_t)t.tv_sec * 1000000000 + t.tv_nsec,
           counters[0], counters[1], counters[2], counters[3]);
    return fflush(stdout) != 0;
}

int main(int argc, char **argv) {
    if (argc != 2) {
        fprintf(stderr, "usage: %s disk0\n", argv[0]);
        return 2;
    }
    io_service_t media = IOServiceGetMatchingService(kIOMainPortDefault,
        IOBSDNameMatching(kIOMainPortDefault, 0, argv[1]));
    io_registry_entry_t driver;
    if (!media || IORegistryEntryGetParentEntry(media, kIOServicePlane, &driver) ||
        !IOObjectConformsTo(driver, "IOBlockStorageDriver")) {
        fprintf(stderr, "Expected a physical whole disk such as disk0\n");
        return 1;
    }
    IOObjectRelease(media);
    puts("stamp_ns,write_bytes,write_ops,read_bytes,read_ops");
    struct pollfd pipe = { .fd = STDIN_FILENO, .events = POLLIN };
    int ready;
    do {
        if (sample(driver)) return 1;
        ready = poll(&pipe, 1, 100);
    } while (!ready);
    int failed = ready < 0 || sample(driver);
    IOObjectRelease(driver);
    return failed;
}
