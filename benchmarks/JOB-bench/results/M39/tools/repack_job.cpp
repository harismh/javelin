// Physical repack of the archived JOB scalar groups into independent segments.
// Decode only populated string offsets; all other cell bytes are copied.
#include <algorithm>
#include <bit>
#include <cstdint>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>
#include <fcntl.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <unistd.h>
namespace fs = std::filesystem;
using U = uint64_t;
static_assert(std::endian::native == std::endian::little);

struct Mapping {
    const uint8_t *ptr = nullptr;
    size_t size = 0;
    explicit Mapping(const fs::path &path) {
        int fd = open(path.c_str(), O_RDONLY);
        if (fd < 0) throw std::runtime_error("open " + path.string());
        struct stat info{};
        if (fstat(fd, &info)) { close(fd); throw std::runtime_error("stat"); }
        size = info.st_size;
        if (size) ptr = static_cast<const uint8_t *>(mmap(nullptr, size, PROT_READ, MAP_PRIVATE, fd, 0));
        close(fd);
        if (size && ptr == MAP_FAILED) throw std::runtime_error("mmap");
    }
    ~Mapping() { if (size) munmap(const_cast<uint8_t *>(ptr), size); }
    Mapping(const Mapping &) = delete;
    Mapping &operator=(const Mapping &) = delete;
};

void blob(const fs::path &file, const uint8_t *ptr, U size) {
    std::ofstream out(file, std::ios::binary | std::ios::trunc);
    out.exceptions(std::ios::badbit | std::ios::failbit);
    if (size) out.write(reinterpret_cast<const char *>(ptr), size);
}

U read_le(const uint8_t *p, U width) {
    U value = 0;
    memcpy(&value, p, width);
    return value;
}

void repack(const fs::path &input, const fs::path &out, U block) {
    if (!fs::create_directory(out)) throw std::runtime_error("Output exists");
    std::ifstream catalog(input / "catalog.tsv");
    catalog.exceptions(std::ios::badbit);
    std::ofstream manifest(out / "catalog.tsv");
    manifest.exceptions(std::ios::failbit | std::ios::badbit);
    std::string version, line;
    U facts, observed = 0, ordinal = 0, physical = 0;
    if (!(catalog >> version >> facts) || version != "JAVELIN-COLUMNS-LE-V1")
        throw std::runtime_error("Unexpected JOB catalog");
    manifest << "JAVELIN-COLUMNS-SEGMENTS-V1\t" << facts << '\n';
    std::getline(catalog, line);
    Mapping pool(input / "strings.bin");
    while (std::getline(catalog, line)) {
        if (line.empty()) continue;
        std::istringstream row(line);
        std::string attr, type, extra;
        U width, lo, hi, count;
        if (!(row >> attr >> type >> width >> lo >> hi >> count) || row >> extra)
            throw std::runtime_error("Expected scalar JOB catalog");
        if (width != 4 && width != 8) throw std::runtime_error("Width");
        const std::string id = std::to_string(ordinal++);
        Mapping cells(input / (id + ".v"));
        Mapping bitmap(input / (id + ".b"));
        U total = 0, rows = count ? hi - lo + 1 : 0;
        if (cells.size != rows * width || bitmap.size != (rows + 7) / 8)
            throw std::runtime_error("Blob length");
        auto write_segment = [&](U start, U end, U present, const std::vector<uint8_t> &values,
                                 const std::vector<uint8_t> &bits, const std::vector<uint8_t> &strings) {
            manifest << attr << '\t' << type << '\t' << width << '\t' << start << '\t'
                     << end << '\t' << present << '\n';
            auto stem = std::to_string(physical++);
            blob(out / (stem + ".v"), values.data(), values.size());
            blob(out / (stem + ".b"), bits.data(), bits.size());
            blob(out / (stem + ".pool"), strings.data(), strings.size());
        };
        if (!count) {
            write_segment(0, 0, 0, {}, {}, {});
            continue;
        }
        for (U start = 0; start < rows; start += block) {
            U length = std::min(block, rows - start), present = 0;
            std::vector<uint8_t> values(length * width, 0);
            std::vector<uint8_t> bits((length + 7) / 8, 0), strings;
            for (U i = 0; i < length; ++i) {
                U slot = start + i;
                if (!(bitmap.ptr[slot / 8] & (1u << (slot % 8)))) continue;
                ++present;
                bits[i / 8] |= 1u << (i % 8);
                const uint8_t *source = cells.ptr + slot * width;
                uint8_t *target = values.data() + i * width;
                if (type == "s" || type == "t") {
                    U offset = read_le(source, width), length;
                    if (type == "s") {
                        if (offset > pool.size || pool.size - offset < 4) throw std::runtime_error("String offset");
                        const uint8_t *p = pool.ptr + offset;
                        length = 4 + ((U(p[0]) << 24) | (U(p[1]) << 16) | (U(p[2]) << 8) | p[3]);
                    } else length = 16;
                    if (offset > pool.size || length > pool.size - offset)
                        throw std::runtime_error("Pool bounds");
                    U local = strings.size();
                    if (length > UINT32_MAX - local) throw std::runtime_error("Segment pool limit");
                    memcpy(target, &local, width);
                    strings.insert(strings.end(), pool.ptr + offset, pool.ptr + offset + length);
                } else {
                    memcpy(target, source, width);
                }
            }
            if (present) {
                write_segment(lo + start, lo + start + length - 1, present, values, bits, strings);
                total += present;
            }
        }
        if (total != count) throw std::runtime_error("Occupancy differs");
        observed += total;
    }
    if (observed != facts) throw std::runtime_error("Fact total differs");
    std::cout << out.filename().string() << ' ' << observed << " facts, " << physical << " segments\n";
}
int main(int argc, char **argv) {
    if (argc != 4) return 2;
    try {
        fs::path input = argv[1], output = argv[2];
        U block = std::stoull(argv[3]);
        if (!block || block > 1048576 || !fs::create_directory(output))
            throw std::runtime_error("Invalid block or output");
        fs::copy_file(input / "schema.edn", output / "schema.edn");
        for (U i = 1; i <= 21; ++i) {
            std::string id = std::to_string(i);
            repack(input / id, output / id, block);
        }
    } catch (const std::exception &e) {
        std::cerr << e.what() << '\n';
        return 1;
    }
}
