#!/usr/bin/env python3
"""Reconstruct the two intermediate snapshot builds from this experiment's source trees."""
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
import shutil

PROJECTION = Path("javelin/query/projection.jank")
PLANNER = Path("javelin/query/planner.jank")


DIGESTS = {
    "before": "65b63d007dfccc093d20f3e76267b5bab40ee92943a1446e8106617b84ac76eb",
    "projection": "cb728085f226f61e8c2f710f8f7f73e66e4099531fb475192a92a872c556f5e8",
    "dispatch": "1ca69fb708cead2452d899bcdec80f267dc94acbb17d0cbd788e9fcc52233965",
    "javelin": "5a86ebb16572198556280dc3406ed4ce7955341bc324692f3f0222c403b2bc58",
}


def verify(name, src):
    content = b"".join(p.read_bytes() for p in sorted(src.rglob("*.jank")))
    if sha256(content).hexdigest() != DIGESTS[name]:
        raise ValueError(f"Source mismatch for {name}. Use the revision that recorded these results.")


def controls(before, final, output):
    verify("before", before)
    verify("javelin", final)
    old = (before / PROJECTION).read_text()
    new = (final / PROJECTION).read_text()
    # With the old tuple builder the plan stores the output field order.
    # The new builder stores the emitter that closes over that order.
    dispatch = old[:old.index("(defn- bind-plan")] + new[new.index("(defn lookup-prepared"):].replace(
        " emit", " output")
    # Keep the old per-call plan and closure around the new tuple lookup.
    binding = old[old.index("(defn- bind-plan"):].replace(" output", " emit")
    start = binding.index("#(when-let [eid")
    end = binding.index("})", start)
    projection = (new[:new.index("(defn- bind-plan")] + binding[:start]
                  + "#(lookup-prepared prepared db start)" + binding[end:])
    for name, code in (("projection", projection), ("dispatch", dispatch)):
        src = output / name / "src"
        shutil.copytree(before, src)
        (src / PROJECTION).write_text(code)
        if name == "dispatch":
            shutil.copyfile(final / PLANNER, src / PLANNER)
        verify(name, src)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("final", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    controls(args.before, args.final, args.output)
