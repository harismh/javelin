#include <cstdint>
#include <cstdio>
#include <random>
#include <sys/mman.h>
#include <unistd.h>

// Include the exact native codec and mask definitions above this file.
namespace codec = javelin_integer_codec;
namespace mask = javelin_mask_simd;

struct guarded {
    char *mapping, *data;
    size_t mapped;
    explicit guarded(size_t bytes) {
        size_t page = size_t(sysconf(_SC_PAGESIZE));
        size_t accessible = std::max(page, ((bytes + page - 1) / page) * page);
        mapped = accessible + page;
        mapping = static_cast<char *>(mmap(nullptr, mapped, PROT_READ | PROT_WRITE,
                                            MAP_PRIVATE | MAP_ANON, -1, 0));
        if (mapping == MAP_FAILED || mprotect(mapping + accessible, page, PROT_NONE) != 0)
            throw std::runtime_error("guarded allocation failed");
        data = mapping + accessible - bytes;
    }
    ~guarded() { munmap(mapping, mapped); }
    guarded(const guarded &) = delete;
};

int main() {
    std::mt19937_64 random(285797);
    size_t checked = 0;
    for (unsigned bits = 0; bits <= 64; ++bits) {
        const uint64_t max_code = bits == 64 ? UINT64_MAX : (uint64_t(1) << bits) - 1;
        const int64_t near_max = codec::signed_bits(uint64_t(INT64_MAX) - max_code);
        for (int64_t base : {INT64_MIN, int64_t(-17), near_max}) {
            if (max_code > uint64_t(INT64_MAX) - uint64_t(base)) continue;
            for (size_t rows : {1ul, 7ul, 16ul, 17ul, 31ul, 32ul, 33ul, 127ul, 258ul, 1025ul}) {
                const size_t bytes = (rows * bits + 7) / 8;
                guarded packed(bytes);
                if (bytes) memset(packed.data, 0, bytes);
                std::vector<int64_t> values(rows);
                for (size_t i = 0; i < rows; ++i) {
                    uint64_t code = i == 0 ? 0 : i == rows - 1 ? max_code : random() & max_code;
                    codec::write_bits(packed.data, i, bits, code);
                    values[i] = codec::signed_bits(uint64_t(base) + code);
                }
                codec::view view{packed.data, nullptr, uint64_t(base), bits, 1, 8, 0, bytes};
                for (size_t first : {0ul, 1ul, 7ul, 15ul, 16ul, 17ul, rows - 1}) {
                    if (first >= rows) continue;
                    for (size_t count : {rows - first, std::min(rows - first, 19ul)}) {
                        guarded candidates(count);
                        for (bool invert : {false, true}) {
                            for (auto bounds : {std::pair{INT64_MIN, INT64_MAX}, std::pair{INT64_MAX, INT64_MAX},
                                                std::pair{INT64_MIN, int64_t(-1)}, std::pair{int64_t(1), int64_t(0)},
                                                std::pair{values[rows / 3], values[rows / 2]}}) {
                                for (unsigned density = 0; density < 4; ++density) {
                                    std::vector<char> expected(count);
                                    for (size_t i = 0; i < count; ++i) {
                                        bool active = density == 0 || (density == 1 && i % 73 == 0) ||
                                                      (density == 2 && (random() & 1));
                                        candidates.data[i] = char(active);
                                        const auto value = values[first + i];
                                        expected[i] = char(active && ((value >= bounds.first && value <= bounds.second) != invert));
                                    }
                                    if (!mask::frame_filter(view, candidates.data, first, count, bounds.first, bounds.second, invert) ||
                                        memcmp(candidates.data, expected.data(), count) != 0)
                                        throw std::runtime_error("frame predicate differs from signed row oracle");
                                    checked += count;
                                }
                            }
                        }
                    }
                }
                // A truncated active interval must fail before reading its tail.
                if (bytes) {
                    auto truncated = view;
                    --truncated.payload_bytes;
                    guarded candidates(rows);
                    memset(candidates.data, 1, rows);
                    bool failed = false;
                    try { mask::frame_filter(truncated, candidates.data, 0, rows, INT64_MIN, INT64_MAX, false); }
                    catch (const std::runtime_error &) { failed = true; }
                    if (!failed) throw std::runtime_error("truncated frame accepted");
                }
            }
        }
    }
    char active = 1;
    codec::view dictionary{nullptr, nullptr, 0, 2, 2, 8, 4, 0};
    codec::view unsafe_frame{nullptr, nullptr, uint64_t(INT64_MAX), 1, 1, 8, 0, 0};
    if (mask::frame_filter(dictionary, &active, 0, 1, 0, 1, false) || active != 1 ||
        mask::frame_filter(unsafe_frame, &active, 0, 1, 0, 1, false) || active != 1)
        throw std::runtime_error("specialized reader accepted an unsupported descriptor");
    printf("checked %zu signed frame predicate cells across widths 0..64, clipped and guarded tails\n", checked);
}
