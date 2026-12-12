# Windows Build, Execution & Data Migration Guide

Use this procedure on your personal Windows desktop to pull the feature branch, validate the customized application with an isolated `UserData`, and safely migrate your profile once validation is complete.

## 1. Pull the Feature Branch on Windows

Clone your fork outside your existing portable installation (never inside `<portable-install-dir>`):

```powershell
# Ensure Git LFS is available before cloning
git lfs install

# Fresh clone
git clone <your-fork-url> lucaschessR6-custom
cd lucaschessR6-custom
git remote add upstream https://github.com/lukasmonk/lucaschessR6.git
git fetch origin
git switch -c feature/serious-blunders origin/feature/serious-blunders
```

If you already have a local clone of your fork on Windows:

```powershell
cd <path-to-your-local-clone>
git fetch origin
git checkout -B feature/serious-blunders origin/feature/serious-blunders
git log -n 3 --oneline
```

## 2. Set Up an Isolated Python 3.12 Environment

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

Verify the bundled Windows binary runtime is present:

- `bin\OS\win32\FasterCode.cp312-win_amd64.pyd`
- `bin\OS\win32\Engines\stockfish\stockfish-windows-x86-64-universal.exe`
- `Resources\`

## 3. Launch Directly from the Checkout (Isolated `UserData`)

```powershell
python bin\LucasR.py -healthcheck
python bin\LucasR.py
```

Running from the checkout creates a fresh, git-ignored `UserData\` inside the checkout directory and leaves your existing portable installation completely untouched.

### Alternative: Testing Inside an Isolated Copy of the Portable Package

If you want to validate inside a standalone portable copy instead of a Python venv:

1. Copy the entire portable R6.2.4 directory to a **new** folder (never edit the original installation).
2. In the **copy**, check `bin\python312._pth` and update any absolute paths so they point to the copy's `bin` and `bin\extlibs`.
3. Copy the three files from `feature/serious-blunders` (`ManagerPlayAgainstEngine.py`, `WPlayAgainstEngine.py`, `SeriousBlunders.py`) into the copy's `bin\Code\PlayAgainstEngine\`.
4. Launch the copy's `bin\LucasR.exe` with the copy's `bin\` as the working directory.

## 4. Run Automated & Real-Engine Tests on Windows

See [docs/TESTING.md](TESTING.md) for the full Windows test commands and manual GUI verification checklist.

## 5. Reversible `UserData` Migration (After Validation Only)

Do **not** migrate personal data until all Windows tests pass.

1. **Bootstrap clean target**: Start the validated custom build once with an empty `UserData\`, confirm resources and Stockfish 19 work, then close it cleanly.
2. **Save & close source**: In the original portable installation, save or adjourn any active game, then close Lucas Chess completely.
3. **Create verified backup**: Copy the entire source `UserData\` to a dated backup folder (keeping `OpeningLines\openinglines.pk` together with all `.opk` files, `Databases\`, `TemporaryDatabases\`, `__Config__\`, `Results\`, `Personal Training\`, `Tactics\`, and `serious-blunders.jsonl`). Generate and compare relative paths, sizes, and SHA-256 hashes between source and backup:

   ```powershell
   Get-ChildItem -Recurse -File <source-userdata> |
     Get-FileHash -Algorithm SHA256 |
     Export-Csv backup-source-hashes.csv -NoTypeInformation
   ```

4. **Stage working copy**: Make a second copy from the verified backup into the custom build's `UserData\` (keeping the initial empty `UserData\` separately). Do not hand-merge SQLite or `.opk` files.
5. **Validate migrated data**: Open only the custom build; re-check any external engine/book/database paths; confirm Stockfish 19, Tutor, Analyzer, Analysis Bar, and Fabian's `SERIOUS_ONLY` setting; verify KIA (`21` lines), KID (`26` lines), and Pirc (`11` OPK vs. `18` PGN lines — reconcile before importing) along with sequential training progress and saved/adjourned games.
6. **Rollback**: Close the custom build and return to the untouched original portable installation, or restore from the verified SHA-256 backup. Never open a `UserData\` modified by the custom build in an older version without a backup.
