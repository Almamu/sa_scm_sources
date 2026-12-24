#!/usr/bin/env python3
"""Checks that a change keeps existing saves loading: compares two compiles' global variables and main section.

usage: check-saves.py BASE HEAD

BASE and HEAD are two output folders of sa_modern's tools/build-scm.py (`--rev REV --out DIR`): each has
main.scm and src/variable_info.txt, the compiler's report of where it put every variable.

A save holds the global variable area as a block of bytes and the main section's running scripts by their offsets
in main.scm, so a save from before a change loads wrong after it (values in the wrong variables, scripts resuming in
the middle of another command) when:
- the global variable area changes size: main.scm's first jump, to the end of the area;
- a global moves, appears, disappears or changes its array size: variable_info.txt's globals, offset and size;
- the main section changes size: the third header segment's main size, the start of the first mission.
Any of these fails the check. A `VAR_INT` in a streamed script declares a global, as streamed scripts share the
globals with main (sa_scm_sources#28's first version did exactly that); a new local in a mission (`LVAR_INT`, or a
`VAR_INT` inside a mission, which the compiler makes a local) or in a streamed script's own `LVAR_INT` doesn't.
Mission and streamed-script changes are otherwise fine: missions aren't saved, and the game loads the streamed
scripts from script.img by name.

A global renamed in place (same offset, same size) only warns: the save stays the same bytes.

variable_info.txt's offsets are 8 bytes below the real ones in main.scm: they count from the start of the global area,
which begins after the 8-byte jump over it (found in sa_scm_sources#28's review). The offsets shown here are
main.scm's.

The header parsing follows scmrev1's scmhdr.py from that review.
"""
import os
import re
import struct
import sys

# variable_info.txt's offsets start after main.scm's first command: the jump over the global area
VARIABLE_INFO_BIAS = 8
GLOBAL = re.compile(r'\{"([^"]*)", "([^"]*)", (\d+), (\d+) \d+\}')


def header(path):
    """{name: value} of main.scm's header: the global area's end and the main section's size."""
    data = open(path, "rb").read()

    def jump(at):
        if data[at:at + 3] != b"\x02\x00\x01":
            sys.exit(f"{path}: no header jump at 0x{at:x}")
        return struct.unpack_from("<i", data, at + 3)[0]

    globals_end = jump(0)
    missions = jump(globals_end)  # the models' segment, then the missions' one
    (main_size,) = struct.unpack_from("<i", data, missions + 8)
    return {"global area end": globals_end, "main section size": main_size}


def globals_of(path):
    """[(offset in main.scm, array size, script, name)] of the global variables, in variable_info.txt's order."""
    text = open(path, encoding="latin-1").read()
    start = text.find("stScriptVariables globalVariables")
    end = text.find("};", start)
    if start < 0 or end < 0:
        sys.exit(f"{path}: no global variables list")
    result = [(int(offset) + VARIABLE_INFO_BIAS, int(size), script, name)
              for script, name, size, offset in GLOBAL.findall(text[start:end])]
    if not result:
        sys.exit(f"{path}: no global variables in the list")
    return sorted(result)


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__.split("\n\n")[1])
    base, head = sys.argv[1:]
    problems, warnings = [], []

    before, after = (header(os.path.join(d, "main.scm")) for d in (base, head))
    for key in ("global area end", "main section size"):
        line = f"{key}: {before[key]} -> {after[key]}"
        print(line)
        if before[key] != after[key]:
            problems.append(line)

    old, new = (globals_of(os.path.join(d, "src", "variable_info.txt")) for d in (base, head))
    print(f"globals: {len(old)} -> {len(new)}")
    old_slots = {(offset, size): (script, name) for offset, size, script, name in old}
    new_slots = {(offset, size): (script, name) for offset, size, script, name in new}
    old_names = {name: (offset, size, script) for offset, size, script, name in old}
    new_names = {name: (offset, size, script) for offset, size, script, name in new}
    moved = []
    for name in sorted(set(old_names) & set(new_names), key=lambda name: old_names[name][0]):
        (o1, s1, _), (o2, s2, script) = old_names[name], new_names[name]
        if (o1, s1) != (o2, s2):
            moved.append(f"{name} ({script}) at {o1}, size {s1} -> at {o2}, size {s2}")
    # a name only in one of them, in a slot the other has with another name, is a rename, unless globals moved
    # (then the slot is only shifted onto)
    for name in sorted(set(new_names) - set(old_names)):
        offset, size, script = new_names[name]
        if moved or (offset, size) not in old_slots:
            problems.append(f"new global {name} ({script}), at {offset}, size {size}")
        else:
            warnings.append(f"global at {offset} renamed {old_slots[offset, size][1]} -> {name} "
                            f"(same offset and size: saves unaffected)")
    for name in sorted(set(old_names) - set(new_names)):
        offset, size, script = old_names[name]
        if moved or (offset, size) not in new_slots:
            problems.append(f"global {name} ({script}) removed from {offset}, size {size}")
    if moved:
        problems.append(f"{len(moved)} globals moved or resized, from {moved[0]}"
                        + (f" to {moved[-1]}" if len(moved) > 1 else ""))
    if sorted(old_slots) != sorted(new_slots) and not problems:
        problems.append("the globals' offsets or sizes changed")

    for line in warnings:
        print(f"warning: {line}")
    for line in problems:
        print(f"breaks saves: {line}")
    if problems:
        print("saves from before this change won't load right after it")
        return 1
    print("saves unaffected")
    return 0


if __name__ == "__main__":
    sys.exit(main())
