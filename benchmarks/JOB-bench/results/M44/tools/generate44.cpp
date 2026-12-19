// Raw segmented columns for held-out integer compression distributions.
#include <algorithm>
#include <bit>
#include <cstdint>
#include <filesystem>
#include <fstream>
#include <limits>
#include <stdexcept>
#include <string>
#include <vector>

namespace fs = std::filesystem;
static_assert(std::endian::native == std::endian::little);
using U = uint64_t;
using I = int64_t;
constexpr I min_long = std::numeric_limits<I>::min();
constexpr I max_long = std::numeric_limits<I>::max();

static U mixed(U x) {
    x += 0x9e3779b97f4a7c15ULL;
    x = (x ^ (x >> 30)) * 0xbf58476d1ce4e5b9ULL;
    x = (x ^ (x >> 27)) * 0x94d049bb133111ebULL;
    return x ^ (x >> 31);
}

static I value(const std::string& name, U i, U segment) {
    if (name == "constant") return -749;
    if (name == "signed") return I((i * 131) % 4096) - 2048;
    if (name == "offset") return min_long + 8192 + I((i * 37) % 2048);
    if (name == "dictionary") {
        constexpr I values[] = {min_long, max_long, -(1LL << 55), 0, 1LL << 55};
        return values[mixed(i) % 5];
    }
    if (name == "ascending") return I(i);
    if (name == "random") return std::bit_cast<I>(mixed(i + 8272637));
    if (name == "sparse") return -I(i);
    if (name == "drift") return (segment % 2 ? -1LL : 1LL) * (1LL << 60) + I((i * 19) % 256);
    throw std::runtime_error("Unknown attribute");
}

template <typename T>
static void blob(const fs::path& path, const std::vector<T>& values) {
    std::ofstream raw(path, std::ios::binary);
    raw.exceptions(std::ios::failbit | std::ios::badbit);
    if (!values.empty()) raw.write(reinterpret_cast<const char*>(values.data()), values.size() * sizeof(T));
}

static void group(const fs::path& root, const std::string& name, U n, U rows_per_piece) {
    auto dir = root / name;
    if (!fs::create_directory(dir)) throw std::runtime_error("Group already exists");
    std::ofstream catalog(dir / "catalog.tsv");
    catalog.exceptions(std::ios::failbit | std::ios::badbit);
    U total = name == "sparse" ? n / 17 : n;
    catalog << "JAVELIN-COLUMNS-SEGMENTS-V1\t" << total << '\n';
    U observed = 0;
    for (U lo = 1, ordinal = 0; lo <= n; ++ordinal) {
        U hi = std::min(n, lo + rows_per_piece - 1), rows = hi - lo + 1, facts = 0;
        std::vector<I> values(rows, 0);
        std::vector<uint8_t> bits((rows + 7) / 8, 0);
        for (U i = 0; i < rows; ++i) {
            U owner = lo + i;
            if (name == "sparse" && owner % 17 != 0) continue;
            values[i] = value(name, owner - 1, ordinal);
            bits[i / 8] |= 1 << (i % 8);
            ++facts;
        }
        catalog << "heldout/" << name << "\tl\t8\t" << lo << '\t' << hi << '\t' << facts << '\n';
        auto prefix = dir / std::to_string(ordinal);
        blob(prefix.string() + ".v", values);
        blob(prefix.string() + ".b", bits);
        blob(prefix.string() + ".pool", std::vector<uint8_t>{});
        observed += facts;
        lo = hi + 1;
    }
    if (observed != total) throw std::runtime_error("Unexpected fact total");
}

int main(int argc, char** argv) {
    if (argc != 4) return 2;
    fs::path root(argv[1]);
    U n = std::stoull(argv[2]), piece = std::stoull(argv[3]);
    if (n < 1024 || piece < 1024 || !fs::create_directory(root)) return 2;
    for (const auto* name : {"constant", "signed", "offset", "dictionary", "ascending", "random", "sparse", "drift"})
        group(root, name, n, piece);
}
