# sa_scm_sources

The mission scripts of *Grand Theft Auto: San Andreas* 1.0 for PC as `.sc` source, and fixes to them.

- **The base** is the PC 1.0 source, as [UndefinifiedGrove](https://github.com/Sergeanur/UndefinifiedGrove) (Sergeanur's
  sources, cured from the 3master plague) has it at its `pc_1.00` tag, plus the commits that make it compile back to
  the game's own `main.scm` and `script.img` (see [Matching the 1.0 files](#matching-the-10-files)).
- **Each fix is one commit** on top of the base, on `master`. [The fixes](#the-fixes) lists them.

[gtasa-pc-matching](https://github.com/Almamu/gtasa-pc-matching) pins this repository as a submodule, checks that the
base still compiles to the 1.0 files, and ships the fixed `main.scm` and `script.img` in its releases.

## Layout

| Path | What it is |
|---|---|
| `main.sc`, `main/` | The scripts: `main.sc` includes the rest. Mission scripts become `main.scm`'s missions, streamed scripts the files of `script.img` |
| `compiler/data/` | What the compiler reads from the game's data folder, so that no game install is needed: the model tables (`gta.dat`, `objects.ide`, `vehicles.ide`, `peds.ide`, `default.ide`: each model's id and name only, from `tools/make-model-tables.py`), the audio events (`AudioEvents_PC.txt`) and the widget and HID headers (`TouchInterface_SA.h`, `HID_Base.h`), from UndefinifiedGrove's `patch/` |
| `compiler/Scripts/aiedit/` | The decision makers' event and task names, which Rockstar's compiler read from their AI editor's files (`../Scripts/aiedit/` from the data folder); rebuilt by `tools/make-aiedit.py` |
| `tools/` | The scripts that wrote `compiler/`'s tables |

## Compiling

The compiler is [sa_script_compiler](https://github.com/Almamu/sa_script_compiler), the decompiled `sc.exe`, with its
native Linux command line. Build it with the PC 1.0 layout (32 locals, `TIMERA`/`TIMERB` at 32 and 33):

```bash
git clone https://github.com/Almamu/sa_script_compiler
sa_script_compiler/tools/build-linux.sh --sergeanur-patch      # writes build/linux-patched/sc
```

Then compile from a copy of this repository (the compiler writes its output and reports next to `main.sc`):

```bash
sc --data-dir compiler/data -san_andreas_pc --compile-id 574 --uppercase-strings -f main.sc
```

- `main.scm` is written next to `main.sc`, and the streamed scripts to `streamed/*.scm`.
- `script.img` is those streamed scripts in a VER2 archive: gtasa-pc-matching's `tools/build-scm.py` builds the
  compiler, compiles and packs it in one go (`build/scm/main.scm`, `build/scm/script.img`).
- `--compile-id 574` is the 1.0 files' compile id (`main.scm`'s header and `aaa.scm`); `--uppercase-strings` writes
  `SAVE_STRING_TO_DEBUG_FILE`'s strings in upper case as the 2004 compiler did.

### Checks

Every pull request and push to `master` runs `.github/workflows/verify.yml`, one check named `scm`:
- **It compiles** `main.scm` and `script.img` with sa_modern's `tools/build-scm.py` and the compiler commit sa_modern's
  `main` pins (its `scm/compiler` submodule). Any compiler error fails it, with the compiler's last lines in the log.
- **Saves still load:** the base (the pull request's base branch) is compiled too, and `tools/check-saves.py` compares
  the two. A change to the global variable area's size or layout, or to the main section's code, fails it, as saves
  made before the change would load wrong after it. The main section may only grow at its very end (the last
  subscript's code, mobile.sc's) and by missions appended after the base's, whose 4 bytes each in the header's mission
  table move the whole code: sa_modern's engine saves the main section's script addresses as 1.0's main.scm has them
  and shifts them by the loaded file's code start (sa_modern#5954; the script's docstring has the rules). The usual cause is a `VAR_INT` in a streamed script, which is a
  global: use `LVAR_INT`. Mission and streamed-script changes are fine. A change meant to break saves gets the
  `breaks-saves` label, which turns the failure into a warning.

To run the save check locally, compile both commits from an sa_modern checkout whose `scm/sources` is this repository
(`python3 tools/build-scm.py --rev BASE --out OUT1`, the same with `--rev HEAD --out OUT2`), then
`tools/check-saves.py OUT1 OUT2`.

## Matching the 1.0 files

The base compiles to the game's `data/script/main.scm` (sha256 `601def3b…`) and `script.img` (`582b2ad4…`) byte for
byte, except for the bytes after the terminating zero of fixed-size string arguments: the 8-byte text labels and
`SAVE_STRING_TO_DEBUG_FILE`'s 128-byte strings. Rockstar's 2004 compiler left whatever its stack held there (stack
addresses, return addresses, a previous call's numbers); this compiler writes zeros. The game never reads them.

| File | Differing bytes | All of them |
|---|---|---|
| `main.scm` | 6,539 | 2,121 in 8-byte text labels, 4,418 in debug strings |
| `script.img` | 6,278 | in 40 of its 79 streamed scripts, the same kinds |

With those bytes zeroed in the originals the files are identical: gtasa-pc-matching keeps their sha256 and checks the
base against them.

What the base changes from UndefinifiedGrove's `pc_1.00` to get there:
- 10 coordinates that 3master's rounding left off by a float step (`sweet5.sc`, `RaceTour.sc`, `desert9.sc`,
  `heist2.sc`, `heist9.sc`), given back the digits that make the 1.0 values.

## The fixes

One squash-merged pull request each, on `master` after the base (`pc_1.00` is UndefinifiedGrove's source; the first
commit after it is the base together with the first fix, and the base alone is tagged `v1.0-base`). The list of fixes
is the commit log, `git log --reverse --oneline pc_1.00..master`: each commit says what it fixes, where, and where it
was found. gtasa-pc-matching's release notes list them under "Script fixes", and its wiki's Fixes page describes each
one under "Script fixes (main.scm and script.img)".

Pull requests don't add a line to this readme, so that they don't conflict with each other.

## History

The base keeps UndefinifiedGrove's history up to `pc_1.00` (REV 1: the PS2 release, REV 2, REV 3: the PC port). The
other versions were removed from this repository on 2026-12-07, as only PC 1.0 is used here. They are all still in
[Sergeanur/UndefinifiedGrove](https://github.com/Sergeanur/UndefinifiedGrove), at the same commits:

| Removed ref | Commit |
|---|---|
| branch `pc` (PC 2.00) | `333a7a3ccd04fd2d3a97dd591de9446b7fb24f23` |
| branch `console` (post-release Second Edition) | `547e9f4f7fc554565f5541ef116a249e65e4d69f` |
| branch `console_jp` (2007 Japanese release) | `1346ad359e704c89f284f7292c82c60946722e06` |
| tag `ps2_1.03` | `8f19c5be9d22e924e3134a37ef9a2cefc659be43` |
| tag `xbox_1.00` | `98291a340ecf53b907ea62b0df2634fc33861fad` |
| tag `pc_2.00` | `333a7a3ccd04fd2d3a97dd591de9446b7fb24f23` |
| tag `ps2_2.01` | `08925e2919abfc4c22bc1abb6eeba54694e14522` |
| tag `xbox_2.01` | `08925e2919abfc4c22bc1abb6eeba54694e14522` |
| tag `ps2_jp_2011` | `e9d94ad54e97097a242d3b02fd3020d83ac0b097` |
| tag `ps2_jp_2007` | `1346ad359e704c89f284f7292c82c60946722e06` |

`pc_1.00` (`0cd6863b8c4f4f431da5187298c7e547bd300673`) is kept. Also removed: `patch/`'s xdelta patch for 3master's
`sc.exe` and the PS2 and Xbox audio event lists, which the decompiled compiler doesn't need.

To get a removed version back: `git fetch https://github.com/Sergeanur/UndefinifiedGrove <commit>`.

Rockstar's scripts are theirs; this repository is unofficial and for educational and research purposes.
