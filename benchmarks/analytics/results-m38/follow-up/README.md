# Separate M38 timing confirmation

Two fresh 5,000-film trials per Javelin arm repeat the unchanged nineteen-shape driver, with twelve sealed observations and the original matched edit per process. Arm order starts with M38 and reverses on the second pair. The four processes ran serially after the primary comparison. All 988 timed results passed the original oracle. This sample checks the main post-edit text-document-incoming timing spike and the matched write medians. The primary scored results remain the twelve matched M37/M38/Datalevin processes.

Reproduce with the verified benchmark executables identified in the parent archive.

```sh
root=$PWD
work="$root/target/jank/unified-search-m38"
python3 -B "$root/benchmarks/analytics/milestone_runner.py" \
  --javelin "m38=$work/m38/unified-search-bench" \
  --javelin "m37=$work/m37/unified-search-bench" \
  --output "$work/follow-up" --sizes 5000 --trials 2 --iterations 12
python3 -B "$root/benchmarks/analytics/milestone_evidence.py" \
  --output "$root/benchmarks/analytics/results-m38/follow-up" --arms m37 m38 --sizes 5000
```
