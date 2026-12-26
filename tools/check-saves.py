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
- the main section changes otherwise than as below: the third header segment's main size, and its code's bytes.
Any of these fails the check.

The main section may grow in one way only (sa_modern#5954, the PS2's two-player games):
- code appended at its very end, which is the last subscript's (LAUNCH_MISSION file's) code, not main.sc's;
- missions appended after the base's, which grow the header's mission table by 4 bytes each, so the whole code moves
  by that much. sa_modern's engine saves the main section's script addresses as 1.0's main.scm has them and shifts
  them by the loaded main.scm's code start (CTheScripts::MainScriptCodeDelta), so saves keep loading both ways;
- every other header segment (the models, the streamed scripts and the two after them) the same bytes, but for the
  jump at its start and the streamed scripts' places in the compile;
- the base's code byte for byte at its new place, except 32-bit label operands that moved with the code (old value in
  the base's code, new value that plus the shift) and GOTOs into the appended code (a loop the appended code hooks
  into, which goes back where it went), each listed;
- the main section below SIZE_MAIN_SCRIPT, 200000 bytes, the game's space for it.

A `VAR_INT` in a streamed script declares a global, as streamed scripts share the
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


# the game's space for the main section (script.h's SIZE_MAIN_SCRIPT)
SIZE_MAIN_SCRIPT = 200000
# main.scm's header: the global variables, the models, the missions, the streamed scripts and two more segments, each
# starting with a jump to the next; the main section's code follows
HEADER_SEGMENTS = 6
JUMP = b"\x02\x00\x01"
LABEL_TYPE = 0x01  # a 32-bit integer argument, which a label is


def header(path):
    """{name: value} of main.scm's header, its segments [(start, end)] and its bytes."""
    data = open(path, "rb").read()

    def jump(at):
        if data[at:at + 3] != JUMP:
            sys.exit(f"{path}: no header jump at 0x{at:x}")
        return struct.unpack_from("<i", data, at + 3)[0]

    segments, at = [], 0
    for _ in range(HEADER_SEGMENTS):
        segments.append((at, jump(at)))
        at = segments[-1][1]
    missions = segments[2][0]
    main_size, _, count, exclusive = struct.unpack_from("<iiHH", data, missions + 8)
    return {"global area end": segments[0][1], "main section size": main_size, "code start": at,
            "missions": count, "exclusive missions": exclusive}, segments, data


def main_section_problems(before, after):
    """What in the main section moves a saved script's address, as check-saves.py's docstring says it may not."""
    (old, old_segments, a), (new, new_segments, b) = before, after
    problems, notes = [], []
    if new["main section size"] >= SIZE_MAIN_SCRIPT:
        problems.append(f"the main section is {new['main section size']} bytes, SIZE_MAIN_SCRIPT {SIZE_MAIN_SCRIPT}")
    if old == new and a[old["code start"]:old["main section size"]] == b[new["code start"]:new["main section size"]]:
        return problems, notes
    shift = new["code start"] - old["code start"]
    if new["exclusive missions"] != old["exclusive missions"] or new["missions"] < old["missions"] or \
            shift != 4 * (new["missions"] - old["missions"]):
        problems.append(f"the code moved by {shift}, not by 4 bytes for each mission appended "
                        f"({old['missions']} -> {new['missions']})")
        return problems, notes
    for index in (1, 3, 4, 5):
        (s1, e1), (s2, e2) = old_segments[index], new_segments[index]
        body1, body2 = bytearray(a[s1 + 7:e1]), bytearray(b[s2 + 7:e2])
        if index == 3 and len(body1) == len(body2):
            # the streamed scripts: each one's name, its place in the compile (which the game skips:
            # CStreamedScripts::ReadStreamedScriptData) and its size, after the segment's own 9 bytes
            for entry in range(9, len(body1) - 27, 28):
                body1[entry + 20:entry + 24] = body2[entry + 20:entry + 24] = bytes(4)
        if body1 != body2:
            problems.append(f"header segment {index} changed")
    old_end, new_end = old["main section size"], new["main section size"]
    if new_end - shift < old_end:
        problems.append(f"the main section's code shrank ({old_end} -> {new_end} with the header's {shift})")
        return problems, notes
    if shift:
        notes.append(f"{new['missions'] - old['missions']} missions appended: the code moves by {shift} bytes "
                     f"(saved addresses are shifted by the engine, CTheScripts::MainScriptCodeDelta)")
    if new_end - shift > old_end:
        notes.append(f"{new_end - shift - old_end} bytes of code appended at the main section's end")
    start = old["code start"]
    diffs = [i for i in range(start, old_end) if a[i] != b[i + shift]]
    covered = -1
    labels, hooks = 0, []
    for i in diffs:
        if i <= covered:
            continue
        for j in range(max(start + 1, i - 3), i + 1):
            if a[j - 1] != LABEL_TYPE or b[j - 1 + shift] != LABEL_TYPE:
                continue
            (was,), (now,) = struct.unpack_from("<i", a, j), struct.unpack_from("<i", b, j + shift)
            if start <= was < old_end and now == was + shift:
                labels += 1
                covered = j + 3
                break
            if a[j - 3:j] == JUMP and b[j - 3 + shift:j + shift] == JUMP and old_end + shift <= now < new_end:
                hooks.append(f"the GOTO at 0x{j - 3:x} (0x{j - 3 + shift:x} now) to 0x{was:x} goes to 0x{now:x}, "
                             f"in the appended code")
                covered = j + 3
                break
        else:
            problems.append(f"the code at 0x{i:x} (0x{i + shift:x} now) changed: {a[i:i + 8].hex()} -> "
                            f"{b[i + shift:i + shift + 8].hex()}")
            if len(problems) > 20:
                break
    if labels:
        notes.append(f"{labels} label operands moved with the code")
    notes.extend(hooks)
    return problems, notes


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
    for key in ("global area end", "main section size", "code start", "missions"):
        print(f"{key}: {before[0][key]} -> {after[0][key]}")
    if before[0]["global area end"] != after[0]["global area end"]:
        problems.append(f"global area end: {before[0]['global area end']} -> {after[0]['global area end']}")
    else:
        main_problems, notes = main_section_problems(before, after)
        problems.extend(main_problems)
        for line in notes:
            print(f"main section: {line}")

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
