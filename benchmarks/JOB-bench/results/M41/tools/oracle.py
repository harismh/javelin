"""Independent closed-form and sparse-hole oracle for the physical fixture."""
from functools import lru_cache

MULTIPLIER = 104729
GROUPS = ("source-rank", "target-rank", "source-value", "clustered", "shuffled",
          "source-label", "target-label", *(f"{side}-payload-{g}"
          for side in ("source", "target") for g in range(4)))


def fanout(index):
    return (index // 4) * 4 + index % 2


def prefix(index):
    return (index // 4) * 4 + min(index % 4, 2) * 2


def payload_prefix_count(n):
    bad = {(-17*i) % 1024 for i in range(32)}
    return n // 1024 * (1024-len(bad)) + sum(i not in bad for i in range(n%1024))


def group_facts(n, group):
    return n - n // 17 if group == "source-value" else 8*n if "payload" in group else n


@lru_cache(maxsize=4)
def answers(n):
    low = n // 3 + 123
    end = low + min(1_000_003, n // 7)
    half = n // 2
    selected, broad = prefix(end) - prefix(low), prefix(half)
    cs = ss = selected
    cb = sb = broad
    for hole in range(16, n, 17):
        c, s = fanout(hole), fanout((hole * MULTIPLIER) % n)
        cs -= low <= c < end
        ss -= low <= s < end
        cb -= c < half
        sb -= s < half
    largest = next(i for i in range(n, 0, -1)
                   if i % 17 and fanout((i - 1) * MULTIPLIER % n) < half)
    inverse = pow(MULTIPLIER, -1, n)
    smallest = next(t for t in range(half) if t % 4 < 2 and
                    any((p * inverse % n + 1) % 17 for p in (t, t + 2)))
    bad = {(-17 * i) % 1024 for i in range(32)}
    def residues(join):
        allowed = [i for i in range(1024) if i not in bad and
                   (not join or fanout(i) not in bad)]
        return n // 1024 * len(allowed) + sum(i < n % 1024 for i in allowed)
    return {
        "numeric-selective": min(1001, n // 10),
        "numeric-broad": half,
        "string-selective": [[min(n-1, half+123)]],
        "string-broad": [[0]],
        "cluster-selective-count": cs,
        "shuffle-selective-count": ss,
        "cluster-broad-count": cb,
        "shuffle-broad-count": sb,
        "shuffle-broad-min": [[-largest, smallest]],
        "payload-source-broad": residues(False),
        "payload-target-broad": residues(False),
        "out-of-core-join": residues(True),
    }


def edn(value):
    return "[" + " ".join(map(edn, value)) + "]" if isinstance(value, list) else str(value)
