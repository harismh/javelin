#include <algorithm>
#include <bit>
#include <cassert>
#include <cstdint>
#include <cstddef>
#include <cstring>
#include <limits>
#include <random>
#include <stdexcept>
#include <unordered_map>
#include <vector>
#include <cstdio>
#include <sys/mman.h>
#include <unistd.h>
#include "baseline.hpp"
#include "candidate.hpp"

int main() {
  std::mt19937_64 random(8675309);
  size_t checks=0;
  const size_t page=size_t(sysconf(_SC_PAGESIZE));
  for (unsigned bits=0;bits<=64;++bits) {
    for (size_t rows: {size_t(1),size_t(2),size_t(3),size_t(7),size_t(8),size_t(9),
                       size_t(31),size_t(64),size_t(65),size_t(1025),size_t(8193)}) {
      size_t bytes=(rows*bits+7)/8;
      size_t accessible=std::max(page, ((bytes+page-1)/page)*page);
      auto *region=static_cast<char *>(mmap(nullptr,accessible+page,PROT_READ|PROT_WRITE,
                                            MAP_PRIVATE|MAP_ANON,-1,0));
      assert(region!=MAP_FAILED);
      assert(mprotect(region+accessible,page,PROT_NONE)==0);
      char *payload=region+accessible-bytes;
      if (bytes) memset(payload,0,bytes);
      std::vector<uint64_t> expected(rows);
      for (size_t row=0;row<rows;++row) {
        uint64_t x=random();
        if (bits<64) x &= bits ? (uint64_t(1)<<bits)-1 : 0;
        expected[row]=x;
        for (unsigned b=0;b<bits;++b)
          if ((x>>b)&1) payload[(row*bits+b)/8] |= char(1u<<((row*bits+b)%8));
      }
      for (size_t row=0;row<rows;++row) {
        uint64_t a=javelin_integer_codec_candidate::read_bits(payload,row,bits,bytes);
        uint64_t b=javelin_integer_codec_baseline::read_bits(payload,row,bits);
        if (a!=expected[row] || b!=expected[row]) {
          fprintf(stderr,"bits=%u row=%zu got=%llu baseline=%llu expected=%llu\n",bits,row,
                  (unsigned long long)a,(unsigned long long)b,(unsigned long long)expected[row]);
          return 1;
        }
        ++checks;
      }
      assert(munmap(region,accessible+page)==0);
    }
  }
  for (bool dict: {false,true}) {
    const size_t rows=1031;
    unsigned bits=dict?3:13, entries=dict?5:0;
    std::vector<char> frame(32+entries*8+(rows*bits+7)/8);
    javelin_integer_codec_candidate::put64(frame.data(),javelin_integer_codec_candidate::magic);
    javelin_integer_codec_candidate::put64(frame.data()+8,rows);
    javelin_integer_codec_candidate::put64(frame.data()+16,uint64_t(INT64_MIN));
    javelin_integer_codec_candidate::put32(frame.data()+24,entries);
    frame[28]=dict?2:1; frame[29]=char(bits);
    for (unsigned j=0;j<entries;++j)
      javelin_integer_codec_candidate::put64(frame.data()+32+8*j,uint64_t(j==4?INT64_MAX:INT64_MIN+int64_t(j)));
    char *payload=frame.data()+32+entries*8;
    std::vector<int64_t> expected(rows);
    for (size_t row=0;row<rows;++row) {
      uint64_t code=dict ? random()%entries : random()%(uint64_t(1)<<bits);
      javelin_integer_codec_candidate::write_bits(payload,row,bits,code);
      expected[row]=dict && code==4 ? INT64_MAX : INT64_MIN+int64_t(code);
    }
    assert(javelin_integer_codec_candidate::valid(frame.data(),frame.size(),rows));
    auto a=javelin_integer_codec_candidate::open(frame.data(),8,true);
    auto b=javelin_integer_codec_baseline::open(frame.data(),8,true);
    for (size_t row=0;row<rows;++row) {
      assert(javelin_integer_codec_candidate::get(a,row)==expected[row]);
      assert(javelin_integer_codec_baseline::get(b,row)==expected[row]);
      ++checks;
    }
  }
  printf("reader candidate passed %zu comparisons with guarded tails\n",checks);
}
