# Development Guide (macOS & Git Workflow)

## Branching & Remote Strategy

| Name | Purpose |
|---|---|
| `origin` | Personal GitHub fork (`lucaschessR6`) |
| `upstream` | Official upstream repository (`https://github.com/lukasmonk/lucaschessR6.git`) |
| `main` | Stable releases (currently anchored to R6.2.4, `9b1c1d073423f67e5f99c439918913d4f32caa5c`) |
| `develop` | Validated development changes |
| `feature/serious-blunders` | Active migration and validation branch for serious-blunder detection |

Do not merge `feature/serious-blunders` into `develop` or `main` until Windows validation passes.

## Platform Dependency Matrix

| Component | macOS (`darwin` / `arm64`, dev) | Windows (`win32` / `x86_64`, runtime & build) |
|---|---|---|
| Python | 3.12 via `uv` (`.venv/`) | 3.12 (venv or portable embedded runtime) |
| GUI toolkit | `PySide6==6.8.3` | `PySide6==6.8.3` |
| Chess library | `python-chess>=1.999` | `python-chess>=1.999` |
| `FasterCode` | Not shipped by upstream; optionally compiled locally into git-ignored `bin/OS/darwin/` | Prebuilt `bin/OS/win32/FasterCode.cp312-win_amd64.pyd` |
| Stockfish 19 | Homebrew (`brew install stockfish`) | Bundled `bin/OS/win32/Engines/stockfish/stockfish-windows-x86-64-universal.exe` |
| Git LFS | Optional (no LFS pointers present in R6.2.4 checkout; install via `brew install git-lfs` if needed) | Recommended (`winget install GitHub.GitLFS`) |

## Reproducible macOS Setup

From the repository root:

```bash
# 1. Create an isolated Python 3.12 virtual environment and install dependencies
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r requirements.txt

# 2. Install Stockfish 19 (for real-engine regression tests)
brew install stockfish
echo "uci" | stockfish | head -n 5   # verify: id name Stockfish 19
```

### Optional: Running the GUI Natively on macOS

Upstream R6.2.4 only ships `bin/OS/win32` and `bin/OS/linux`, and `bin/_fastercode/src/irina/cpu_flags.c` includes x86-only `<cpuid.h>`. To launch the GUI locally on Apple Silicon without modifying upstream source files:

1. Copy `bin/_fastercode/src` to a temporary directory (e.g., `/tmp/build_fastercode`), guard `cpuid` for `__aarch64__`/`__arm64__` in that temporary copy, build `libirina.a` with `clang`, and build `FasterCode.cpython-312-darwin.so` with `.venv/bin/python` (`setuptools` + `Cython`).
2. Place `FasterCode.cpython-312-darwin.so`, a copy of `bin/OS/linux/uci_options_v2.sqlite`, a symlink to `/opt/homebrew/bin/stockfish` at `bin/OS/darwin/Engines/stockfish/stockfish`, and a minimal `bin/OS/darwin/OSEngines.py` (registering `stockfish` and an `irina` alias) inside `bin/OS/darwin/`.
3. `bin/OS/darwin/` is listed in `.gitignore`, so it remains strictly local and untracked.
4. Launch the GUI with an isolated, git-ignored `UserData/`:

```bash
.venv/bin/python bin/LucasR.py
```

## Data Isolation Rules

- Never place personal `UserData`, repertoires, or games inside this repository.
- Always verify `git status` and `git diff` before committing to ensure only intended source and documentation files are tracked.
