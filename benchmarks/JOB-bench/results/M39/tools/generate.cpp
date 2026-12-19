// Generate physical scalar segments for standard Javelin column admission.
// The 12-byte labels are unique. No sparse files or logical row replication.
#include <algorithm>
#include <array>
#include <bit>
#include <cstdint>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <stdexcept>
#include <string>
#include <vector>

namespace fs = std::filesystem;
static_assert(std::endian::native == std::endian::little);
using U = uint64_t;

template <class T>
void blob(const fs::path &file, const std::vector<T> &data) {
    std::ofstream out(file, std::ios::binary | std::ios::trunc);
    out.exceptions(std::ios::badbit | std::ios::failbit);
    out.write(reinterpret_cast<const char *>(data.data()), data.size() * sizeof(T));
}

struct Group {
    fs::path dir;
    std::ofstream catalog;
    U ordinal = 0;

    Group(const fs::path &path, U facts) : dir(path) {
        if (!fs::create_directory(path)) throw std::runtime_error("Group already exists");
        catalog.open(path / "catalog.tsv");
        catalog.exceptions(std::ios::badbit | std::ios::failbit);
        catalog << "JAVELIN-COLUMNS-SEGMENTS-V1\t" << facts << '\n';
    }

    fs::path file(const char *extension) const {
        return dir / (std::to_string(ordinal) + "." + extension);
    }

    template <class T>
    void segment(const char *attr, char type, U lo, U hi, U facts,
                 const std::vector<T> &values, const std::vector<uint8_t> &bitmap,
                 const std::vector<uint8_t> &pool = {}) {
        catalog << attr << '\t' << type << '\t' << sizeof(T) << '\t'
                << lo << '\t' << hi << '\t' << facts << '\n';
        blob(file("v"), values);
        blob(file("b"), bitmap);
        blob(file("pool"), pool);
        ++ordinal;
    }
};

enum class Field { rank, name, reference, value, bucket, label };
const char *attr(Field field) {
    switch (field) {
        case Field::rank: return "root/rank";
        case Field::name: return "root/name";
        case Field::reference: return "root/ref";
        case Field::value: return "root/value";
        case Field::bucket: return "dim/bucket";
        case Field::label: return "dim/label";
    }
    throw std::logic_error("field");
}

void label(uint8_t *p, U id, uint8_t prefix) {
    // Existing pooled strings have a big-endian 32-bit length.
    p[0] = p[1] = p[2] = 0;
    p[3] = 12;
    p[4] = prefix;
    p[5] = 'd';
    for (int i = 15; i >= 6; --i) {
        p[i] = '0' + id % 10;
        id /= 10;
    }
}

void generate(Group &group, Field field, U first, U last, U roots, U segment_rows) {
    for (U lo = first; lo <= last;) {
        U hi = std::min(last, lo + segment_rows - 1);
        U rows = hi - lo + 1, count = 0;
        std::vector<uint8_t> bitmap((rows + 7) / 8, 0);
        if (field == Field::name || field == Field::label) {
            std::vector<uint32_t> offsets(rows);
            std::vector<uint8_t> pool(rows * 16);
            for (U i = 0; i < rows; ++i) {
                offsets[i] = i * 16;
                label(pool.data() + i * 16, lo + i, field == Field::name ? 'r' : 'g');
                bitmap[i / 8] |= 1u << (i % 8);
            }
            group.segment(attr(field), 's', lo, hi, rows, offsets, bitmap, pool);
        } else if (field == Field::reference) {
            std::vector<uint32_t> values(rows);
            for (U i = 0; i < rows; ++i) {
                values[i] = roots + 1 + (lo + i - 1) % 1024;
                bitmap[i / 8] |= 1u << (i % 8);
            }
            group.segment(attr(field), 'r', lo, hi, rows, values, bitmap);
        } else {
            std::vector<int64_t> values(rows, 0);
            for (U i = 0; i < rows; ++i) {
                U id = lo + i;
                if (field == Field::value && id % 17 == 0) continue;
                values[i] = field == Field::rank ? static_cast<int64_t>(id)
                          : field == Field::value ? -static_cast<int64_t>(id)
                          : static_cast<int64_t>(id - roots - 1);
                bitmap[i / 8] |= 1u << (i % 8);
                ++count;
            }
            group.segment(attr(field), 'l', lo, hi, count, values, bitmap);
        }
        lo = hi + 1;
    }
}

int main(int argc, char **argv) {
    if (argc != 4) {
        std::cerr << "generate DIR ROOTS BASE_SEGMENT_ROWS\n";
        return 2;
    }
    try {
        fs::path out = argv[1];
        U n = std::stoull(argv[2]), block = std::stoull(argv[3]);
        if (n < 1024 || n > UINT32_MAX - 1024 || block < 11 || block > 16000000)
            throw std::runtime_error("Invalid roots or segment size");
        if (!fs::create_directory(out)) throw std::runtime_error("Output already exists");
        auto write = [&](const char *directory, U facts, Field field, U segment_rows) {
            Group group(out / directory, facts);
            generate(group, field, 1, n, n, segment_rows);
            std::cout << directory << ' ' << facts << " facts, " << group.ordinal << " segments" << std::endl;
        };
        write("rank", n, Field::rank, block);
        write("name", n, Field::name, block - 2);
        write("reference", n, Field::reference, block - 7);
        write("value", n - n / 17, Field::value, block - 4);
        Group dimension(out / "dimension", 2048);
        generate(dimension, Field::bucket, n + 1, n + 1024, n, block - 8);
        generate(dimension, Field::label, n + 1, n + 1024, n, block - 10);
        std::cout << "dimension 2048 facts, " << dimension.ordinal << " segments" << std::endl;
    } catch (const std::exception &e) {
        std::cerr << e.what() << '\n';
        return 1;
    }
}
