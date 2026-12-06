#!/usr/bin/env python3
"""Writes compiler/data's model tables from a GTA San Andreas 1.0 PC install's data/ folder.

usage: make-model-tables.py GAME/data [OUT]   (OUT defaults to compiler/data)

The compiler reads model names from gta.dat's IDE files (objects) and from vehicles.ide, peds.ide and default.ide
(cars, peds and the default models). It keeps only each line's id and name, so these tables keep only those, in the
game files' order (duplicates included, as the compiler warns about them the same way): enough to compile the
scripts without a game install, as CI does. The scripts compile to the same bytes with these tables as with the
game's own files.
"""
import os
import sys

HEADER = "# {}: the id and name of every model line of {}, for the script compiler (tools/make-model-tables.py)\n"


def find(directory, relative):
    """The file at relative (a Windows path), matched without case as the game does."""
    path = directory
    for part in relative.replace("\\", "/").split("/"):
        names = {name.lower(): name for name in os.listdir(path)}
        path = os.path.join(path, names[part.lower()])
    return path


def words(line):
    for c in ",()\t":
        line = line.replace(c, " ")
    return line.split()


def model_lines(path, sections):
    """(id, name) of the lines of path whose first word is a number: all of them (sections None), or only those in the
    given sections (objs, tobj, anim) as the compiler's object loader reads them."""
    inside = sections is None
    for line in open(path, encoding="latin-1"):
        w = words(line.strip())
        if not w:
            continue
        if sections is not None:
            if w[0].lower() in sections:
                inside = True
                continue
            if w[0].lower() == "end":
                inside = False
                continue
        if inside and w[0].lstrip("-").isdigit() and len(w) > 1:
            yield w[0], w[1]


def main():
    if len(sys.argv) not in (2, 3):
        sys.exit(__doc__)
    data = sys.argv[1]
    out = sys.argv[2] if len(sys.argv) == 3 else os.path.join(os.path.dirname(__file__), "..", "compiler", "data")
    os.makedirs(out, exist_ok=True)
    for name in ("vehicles.ide", "peds.ide", "default.ide"):
        with open(os.path.join(out, name), "w", newline="\n") as f:
            f.write(HEADER.format(name, "the game's data/" + name))
            for model, model_name in model_lines(find(data, name), None):
                f.write(f"{model}, {model_name}\n")
    ides = []
    for line in open(find(data, "gta.dat"), encoding="latin-1"):
        w = line.split()
        if len(w) >= 2 and w[0] == "IDE":
            ides.append(w[1])
    with open(os.path.join(out, "objects.ide"), "w", newline="\n") as f:
        f.write(HEADER.format("objects.ide", "the IDE files gta.dat names, in its order"))
        f.write("objs\n")
        for ide in ides:
            f.write(f"# {ide}\n")
            for model, model_name in model_lines(find(data, ide[len("DATA\\"):]), ("objs", "tobj", "anim")):
                f.write(f"{model}, {model_name}\n")
        f.write("end\n")
    with open(os.path.join(out, "gta.dat"), "w", newline="\n") as f:
        f.write("# the script compiler's gta.dat: one IDE, every object of the game's (tools/make-model-tables.py)\n")
        f.write("IDE DATA\\objects.ide\n")


if __name__ == "__main__":
    main()
