// Deterministic physical source and target columns. Write complete populated
// numeric cells and string records to bounded ordinary segmented blobs.
#include <algorithm>
#include <bit>
#include <cstdint>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <numeric>
#include <stdexcept>
#include <string>
#include <vector>
namespace fs = std::filesystem;
using U = uint64_t;
static_assert(std::endian::native == std::endian::little);
constexpr U multiplier = 104729;
constexpr U payload_fields = 32;

template <class T> void blob(const fs::path &path, const std::vector<T> &data) {
    std::ofstream out(path, std::ios::binary | std::ios::trunc);
    out.exceptions(std::ios::badbit | std::ios::failbit);
    if (!data.empty()) out.write(reinterpret_cast<const char *>(data.data()), data.size() * sizeof(T));
}
struct Group {
    fs::path dir;
    std::ofstream catalog;
    U ordinal = 0, observed = 0, expected;
    Group(const fs::path &path, U facts) : dir(path), expected(facts) {
        if (!fs::create_directory(path)) throw std::runtime_error("Group already exists");
        catalog.open(path / "catalog.tsv");
        catalog.exceptions(std::ios::badbit | std::ios::failbit);
        catalog << "JAVELIN-COLUMNS-SEGMENTS-V1\t" << facts << '\n';
    }
    fs::path file(const char *ext) const { return dir / (std::to_string(ordinal) + "." + ext); }
    template <class T> void segment(const std::string &attr, char type, U lo, U hi, U facts,
                                   const std::vector<T> &values, const std::vector<uint8_t> &bits,
                                   const std::vector<uint8_t> &pool = {}) {
        catalog << attr << '\t' << type << '\t' << sizeof(T) << '\t' << lo << '\t' << hi << '\t' << facts << '\n';
        blob(file("v"), values); blob(file("b"), bits); blob(file("pool"), pool);
        ++ordinal;
        observed += facts;
    }
    void finish() {
        if (observed != expected) throw std::runtime_error("Fact total differs");
        catalog.close();
        std::cout << dir.filename().string() << ' ' << observed << " facts, " << ordinal << " segments" << std::endl;
    }
};
enum class Field { rank, value, clustered, shuffled, label, payload };

U fanout(U i) { return (i / 4) * 4 + (i % 2); }

void make_label(uint8_t *p, U index, char prefix) {
    p[0] = p[1] = p[2] = 0;
    p[3] = 16;
    p[4] = prefix;
    for (int j = 19; j >= 5; --j) {
        p[j] = '0' + index % 10;
        index /= 10;
    }
}

void write_field(Group &group, const std::string &attr, Field field, U n,
                 bool target, U block, U attribute = 0) {
    U first = target ? n + 1 : 1, last = first + n - 1;
    for (U lo = first; lo <= last;) {
        U hi = std::min(last, lo + block - 1), rows = hi - lo + 1, count = 0;
        std::vector<uint8_t> bitmap((rows + 7) / 8, 0);
        if (field == Field::label) {
            std::vector<uint32_t> values(rows);
            std::vector<uint8_t> pool(rows * 20);
            for (U i = 0; i < rows; ++i) {
                values[i] = i * 20;
                make_label(pool.data() + i * 20, lo+i-first, target ? 't' : 's');
                bitmap[i / 8] |= 1u << (i % 8);
            }
            group.segment(attr, 's', lo, hi, rows, values, bitmap, pool);
        } else if (field == Field::clustered || field == Field::shuffled) {
            std::vector<uint32_t> values(rows);
            for (U i = 0; i < rows; ++i) {
                U index = lo+i-first;
                if (field == Field::shuffled) index = (index * multiplier) % n;
                values[i] = n + 1 + fanout(index);
                bitmap[i / 8] |= 1u << (i % 8);
            }
            group.segment(attr, 'r', lo, hi, rows, values, bitmap);
        } else {
            std::vector<int64_t> values(rows, 0);
            for (U i = 0; i < rows; ++i) {
                U id = lo+i, index = id-first;
                if (field == Field::value && id % 17 == 0) continue;
                if (field == Field::rank) values[i] = index;
                else if (field == Field::value) values[i] = -static_cast<int64_t>(id);
                else values[i] = (index + attribute * 17) % 1024;
                bitmap[i / 8] |= 1u << (i % 8);
                ++count;
            }
            group.segment(attr, 'l', lo, hi, count, values, bitmap);
        }
        lo = hi + 1;
    }
}
int main(int argc, char **argv) {
    if (argc != 4) {
        std::cerr << "generate DIR OWNERS_PER_SIDE BASE_SEGMENT_ROWS\n";
        return 2;
    }
    try {
        fs::path out = argv[1];
        U n = std::stoull(argv[2]), block = std::stoull(argv[3]);
        if (n < 1024 || n > UINT32_MAX/2 || n % 4 || std::gcd(n,multiplier)!=1 ||
                block < 64 || block > 16000000)
            throw std::runtime_error("Invalid owners or segment size");
        if (!fs::create_directory(out)) throw std::runtime_error("Output already exists");
        auto one = [&](const char *dir,const std::string &attr,Field f,bool target,U facts,U delta) {
            Group group(out/dir,facts);
            write_field(group,attr,f,n,target,block-delta);
            group.finish();
        };
        one("source-rank","source/rank",Field::rank,false,n,0);
        one("target-rank","target/rank",Field::rank,true,n,2);
        one("source-value","source/value",Field::value,false,n-n/17,4);
        one("clustered","source/clustered",Field::clustered,false,n,6);
        one("shuffled","source/shuffled",Field::shuffled,false,n,8);
        one("source-label","source/label",Field::label,false,n,10);
        one("target-label","target/label",Field::label,true,n,12);
        for (bool target : {false,true}) {
            const std::string prefix = target ? "target" : "source";
            for (U group_id = 0; group_id < payload_fields/8; ++group_id) {
                Group group(out/(prefix+"-payload-"+std::to_string(group_id)),8*n);
                for (U j=0; j<8; ++j) {
                    U attribute=8*group_id+j;
                    write_field(group,prefix+"/p"+std::to_string(attribute),Field::payload,n,target,
                                block-(attribute%13),attribute);
                }
                group.finish();
            }
        }
    } catch (const std::exception &e) {
        std::cerr << e.what() << '\n';
        return 1;
    }
}
