# Testing & Validation

## Automated Test Commands

### macOS (Development Machine)

```bash
HANDOFF="<path-to-LucasChessCustom-Handoff>"

# Fast unit/policy tests (mocked UCI, ~1s)
LUCAS_CHESS_ROOT="$PWD" .venv/bin/python "$HANDOFF/tests/test_policy.py"
LUCAS_CHESS_ROOT="$PWD" .venv/bin/python "$HANDOFF/tests/test_tactical_swing.py"

# Real Stockfish 19 regression tests (~2 minutes)
LUCAS_CHESS_ROOT="$PWD" STOCKFISH19="/opt/homebrew/bin/stockfish" \
  .venv/bin/python "$HANDOFF/tests/test_tactical_swing.py" --real
```

### Windows (Validation & Training Desktop)

```powershell
$env:LUCAS_CHESS_ROOT = (Get-Location).Path
$handoff = "<path-to-LucasChessCustom-Handoff>"

# Fast unit/policy tests
python "$handoff\tests\test_policy.py"
python "$handoff\tests\test_tactical_swing.py"

# Real Stockfish 19 regression tests (~2 minutes)
$env:STOCKFISH19 = "$PWD\bin\OS\win32\Engines\stockfish\stockfish-windows-x86-64-universal.exe"
python "$handoff\tests\test_tactical_swing.py" --real
```

## Validation Status: macOS vs. Windows

### Completed on macOS (`feature/serious-blunders`)

| Check | Status | Notes |
|---|---|---|
| Baseline R6.2.4 startup (`9b1c1d0`) | Passed | `bin/LucasR.py -healthcheck` and full GUI launch verified in isolated `.venv` + `UserData/` using local `bin/OS/darwin/` runtime. |
| `tests/test_policy.py` | Passed | Mirrored UCI scores, compensated position, avoidable vs. existing mate, engine disagreement, and restricted `root_moves` search. |
| `tests/test_tactical_swing.py` (fast) | Passed | PGN/FEN fixture integrity, boundary thresholds (`199/200/299/300`, `400 cp` swing), color mirroring, and consecutive inaccuracies. |
| `tests/test_tactical_swing.py --real` (`8...Bg4`) | Passed | Stockfish 19: `Nxd4` (`+2.51`) vs. `Bg4` (`+0.14`), loss `237 cp` -> `warning` (continue). |
| `tests/test_tactical_swing.py --real` (`11...Nxe4`) | Stopped (variance noted) | Stockfish 19: `c5` (`+3.43`, d25) vs. `Nxe4` (`-1.93`, d29), loss `536 cp`, `durable_loss=3`, `reply_capture=12.Nxe4`. Game **stopped**, classified as `material` rather than `tactical_swing` because `-1.93` was 7 cp above the `-2.00` cutoff due to multi-threaded search variance. |
| Customized GUI `Help configuration` verification | Passed | Visually confirmed **Stop only on confirmed serious blunders**, `Aviso cp = 200`, `Validar cp = 300`, `save_dic()`/`restore_dic()` persistence, threshold clamping (`350/300 -> 351`), and legacy profile fallback (`SERIOUS_ONLY=False`). |

### Still Requires Windows Validation

| Check | Procedure |
|---|---|
| Windows venv / portable launch | Run `bin\LucasR.py` on Windows with bundled `FasterCode.cp312-win_amd64.pyd` and Windows Stockfish 19 binary. |
| Windows fast + `--real` test suite | Run `test_policy.py`, `test_tactical_swing.py`, and `test_tactical_swing.py --real` against `stockfish-windows-x86-64-universal.exe`. |
| Live GUI regression: `11...Nxe4` | Open **Play -> Play against an engine -> Fabian -> Help configuration**, enable **Play as long as you make no mistakes** + **Stop only on confirmed serious blunders** (`200`/`300`), load the `11...Nxe4` FEN from `fixtures/positions.json` as Black, play `Nxe4`, and verify the stop dialog and `UserData\serious-blunders.jsonl`. |
| Live GUI regression: `8...Bg4` | Same setup with the `8...Bg4` FEN as Black; verify warning/continuation without stopping. |
| Original PWW mode fallback | Uncheck **Stop only on confirmed serious blunders** while keeping **Play as long as you make no mistakes** checked; verify original behavior. |
| White-side GUI check & Analysis Bar | Verify equivalent behavior playing as White and confirm Analysis Bar remains responsive after a stop dialog. |
| Reversible `UserData` migration | Only after all checks above pass, execute the SHA-256 verified migration in [docs/WINDOWS_BUILD.md](WINDOWS_BUILD.md). |
