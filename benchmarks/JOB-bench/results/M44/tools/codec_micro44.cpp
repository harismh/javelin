namespace codec_micro {
struct checksum { uint64_t sum; uint64_t count; };
inline bool equal(checksum a, checksum b) { return a.sum==b.sum && a.count==b.count; }
inline uint64_t mixed(uint64_t x) {
  x += 0x9e3779b97f4a7c15ULL;
  x = (x ^ (x >> 30)) * 0xbf58476d1ce4e5b9ULL;
  x = (x ^ (x >> 27)) * 0x94d049bb133111ebULL;
  return x ^ (x >> 31);
}
inline uint64_t nanos(clockid_t clock) {
  timespec t{};
  if (clock_gettime(clock,&t)) throw std::runtime_error("Clock failure");
  return uint64_t(t.tv_sec)*1000000000ULL+uint64_t(t.tv_nsec);
}
struct baseline {
  using view = javelin_integer_codec_baseline::view;
  static view open(const char *p, bool encoded) { return javelin_integer_codec_baseline::open(p,8,encoded); }
  static int64_t get(view v,size_t i) { return javelin_integer_codec_baseline::get(v,i); }
};
struct candidate {
  using view = javelin_integer_codec_candidate::view;
  static view open(const char *p, bool encoded) { return javelin_integer_codec_candidate::open(p,8,encoded); }
  static int64_t get(view v,size_t i) { return javelin_integer_codec_candidate::get(v,i); }
};
template <typename Reader>
__attribute__((noinline)) checksum scan(typename Reader::view v,size_t rows,int64_t cutoff) {
  checksum result{0,0};
  for (size_t i=0;i<rows;++i) {
    int64_t value=Reader::get(v,i);
    result.sum+=uint64_t(value);
    result.count+=(value<cutoff);
  }
  return result;
}
template <typename Reader>
void observe(const char *shape,const char *arm,unsigned round,const char *buffer,bool encoded,
             unsigned bits,size_t rows,int64_t cutoff,checksum expected,unsigned repeats) {
  auto view=Reader::open(buffer,encoded);
  uint64_t wall=nanos(CLOCK_MONOTONIC), cpu=nanos(CLOCK_PROCESS_CPUTIME_ID);
  for (unsigned i=0;i<repeats;++i) {
    asm volatile("" ::: "memory");
    checksum actual=scan<Reader>(view,rows,cutoff);
    if (!equal(expected,actual)) throw std::runtime_error("Decoder checksum mismatch");
  }
  uint64_t cpu_elapsed=nanos(CLOCK_PROCESS_CPUTIME_ID)-cpu;
  uint64_t wall_elapsed=nanos(CLOCK_MONOTONIC)-wall;
  printf("%s,%s,%u,%zu,%u,%u,%llu,%llu,%llu,%llu\n",shape,arm,round,rows,bits,repeats,
         (unsigned long long)wall_elapsed,(unsigned long long)cpu_elapsed,
         (unsigned long long)expected.sum,(unsigned long long)expected.count);
  fflush(stdout);
}
inline void fixture(const char *shape,unsigned expected_bits,size_t rows,unsigned repeats) {
  std::vector<int64_t> raw(rows);
  std::vector<char> bitmap((rows+7)/8,char(255));
  int64_t base=-(1LL<<50), cutoff=0;
  for (size_t i=0;i<rows;++i) {
    if (expected_bits==64) raw[i]=std::bit_cast<int64_t>(mixed(i));
    else if (expected_bits==3) {
      constexpr int64_t values[]={INT64_MIN,INT64_MAX,-(1LL<<55),0,1LL<<55};
      raw[i]=values[i%5];
    } else if (expected_bits==0) raw[i]=base;
    else raw[i]=base+int64_t((i*(expected_bits==23?2:37))&((1ULL<<expected_bits)-1));
  }
  if (expected_bits!=64 && expected_bits!=3) cutoff=base+int64_t((1ULL<<expected_bits)/2);
  checksum expected{0,0};
  for (int64_t v:raw) { expected.sum+=uint64_t(v); expected.count+=(v<cutoff); }
  auto *encoded=javelin_integer_codec_baseline::encode(reinterpret_cast<const char*>(raw.data()),bitmap.data(),rows);
  if ((encoded!=nullptr)!=(expected_bits!=64)) throw std::runtime_error("Unexpected encoder choice");
  const char *buffer=encoded?encoded->bytes.data():reinterpret_cast<const char*>(raw.data());
  if (encoded && (!javelin_integer_codec_baseline::valid(buffer,encoded->bytes.size(),rows) ||
                  javelin_integer_codec_baseline::bits(buffer)!=expected_bits))
    throw std::runtime_error("Wrong encoded fixture");
  if (!equal(expected,scan<baseline>(baseline::open(buffer,encoded!=nullptr),rows,cutoff)) ||
      !equal(expected,scan<candidate>(candidate::open(buffer,encoded!=nullptr),rows,cutoff)))
    throw std::runtime_error("Warm-up checksum mismatch");
  for (unsigned round=0;round<3;++round) {
    if (round%2==0) {
      observe<baseline>(shape,"baseline",round,buffer,encoded!=nullptr,expected_bits,rows,cutoff,expected,repeats);
      observe<candidate>(shape,"candidate",round,buffer,encoded!=nullptr,expected_bits,rows,cutoff,expected,repeats);
    } else {
      observe<candidate>(shape,"candidate",round,buffer,encoded!=nullptr,expected_bits,rows,cutoff,expected,repeats);
      observe<baseline>(shape,"baseline",round,buffer,encoded!=nullptr,expected_bits,rows,cutoff,expected,repeats);
    }
  }
  if (encoded) javelin_integer_codec_baseline::free_result(encoded);
}
inline void run(size_t rows,unsigned repeats) {
  if (rows<3000000 || rows>8388608 || !repeats) throw std::runtime_error("Unexpected microbenchmark geometry");
  printf("shape,arm,round,rows,bits,repeats,wall_ns,cpu_ns,sum,count\n");
  fixture("frame10",10,rows,repeats);
  fixture("frame12",12,rows,repeats);
  fixture("frame23",23,rows,repeats);
  fixture("dictionary3",3,rows,repeats);
  fixture("constant",0,rows,repeats);
  fixture("raw",64,rows,repeats);
}
}
