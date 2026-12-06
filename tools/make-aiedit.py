#!/usr/bin/env python3
"""Writes compiler/Scripts/aiedit: the decision makers' event and task names the script compiler reads.

usage: make-aiedit.py EventTypes.h TaskTypes.h PedEvent.txt [OUT]   (OUT defaults to compiler/Scripts/aiedit)

Rockstar's compiler read these from their AI editor's files (../Scripts/aiedit/ from the data folder), which never
shipped. They are rebuilt here:
- the events: those of the game's data/Decision/PedEvent.txt (the events a decision maker answers), for characters
  and groups alike;
- the ids: the game's own eEventType and eTaskType, from gtasa-pc-matching's src/Game/Event/EventTypes.h and
  src/Game/Task/TaskTypes.h (Almamu/gtasa-pc-matching);
- the tasks: those the scripts give to ADD_CHAR_DECISION_MAKER_EVENT_RESPONSE and
  ADD_GROUP_DECISION_MAKER_EVENT_RESPONSE (the compiler takes only names it knows: add a task here to use a new one);
- the valid tasks for each event (PedEditConfig.txt, GroupEditConfig.txt): every listed task, as the editor's own
  lists are lost. The game itself doesn't check them.
The names and ids are all the compiled scripts carry, so these give the same bytes as Rockstar's files did.
"""
import os
import re
import sys

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")


def enum(path, name):
    text = open(path).read()
    body = re.search(r"enum\s+" + name + r"\s*\{(.*?)\};", text, re.S).group(1)
    body = re.sub(r"/\*.*?\*/", "", re.sub(r"//[^\n]*", "", body), flags=re.S)
    values, value = {}, -1
    for item in (i.strip() for i in body.split(",")):
        if not item:
            continue
        if "=" in item:
            item, given = (s.strip() for s in item.split("="))
            value = int(given, 0) if re.fullmatch(r"-?(0x)?[0-9a-fA-F]+", given) else values[given]
        else:
            value += 1
        values[item] = value
    return values


def used_tasks():
    used = {"CHAR": set(), "GROUP": set()}
    pattern = re.compile(r"ADD_(CHAR|GROUP)_DECISION_MAKER_EVENT_RESPONSE\s+\S+\s+\S+\s+(TASK_\w+)", re.I)
    for directory, _, files in os.walk(ROOT):
        for name in files:
            if name.lower().endswith(".sc"):
                for line in open(os.path.join(directory, name), encoding="latin-1"):
                    match = pattern.search(line.split("//")[0])
                    if match:
                        used[match.group(1).upper()].add(match.group(2).upper())
    return used


def main():
    if len(sys.argv) not in (4, 5):
        sys.exit(__doc__)
    events, tasks = enum(sys.argv[1], "eEventType"), enum(sys.argv[2], "eTaskType")
    answered = [line.split()[0] for line in open(sys.argv[3]) if line.strip()]
    out = sys.argv[4] if len(sys.argv) == 5 else os.path.join(ROOT, "compiler", "Scripts", "aiedit")
    os.makedirs(out, exist_ok=True)
    header = "// {}: written by tools/make-aiedit.py\n"
    for kind, prefix in (("CHAR", "Ped"), ("GROUP", "Group")):
        chosen = sorted(used_tasks()[kind], key=lambda task: tasks[task])
        with open(os.path.join(out, prefix + "EventChoices.txt"), "w", newline="\n") as f:
            f.write(header.format(prefix + "EventChoices.txt"))
            f.writelines(f"{event} {events[event]}\n" for event in answered)
        with open(os.path.join(out, prefix + "TaskChoices.txt"), "w", newline="\n") as f:
            f.write(header.format(prefix + "TaskChoices.txt"))
            f.writelines(f"{task} {tasks[task]}\n" for task in chosen)
        with open(os.path.join(out, prefix + "EditConfig.txt"), "w", newline="\n") as f:
            f.write(header.format(prefix + "EditConfig.txt"))
            f.writelines(f"{event}, {', '.join(chosen)}\n" for event in answered)


if __name__ == "__main__":
    main()
