# Testing & Validation

## Automated Test Commands

### macOS (Development Machine)

```bash
HANDOFF="<path-to-LucasChessCustom-Handoff>"

# Fast unit/policy tests (mocked UCI, ~1s)
LUCAS_CHESS_ROOT="$PWD" .venv/bin/python "$HANDOFF/tests/test_policy.py"
LUCAS_CHESS_ROOT="$PWD" .venv/bin/python "$HANDOFF/tests/test_tactical_swing.py"

# Async Qt worker, lifecycle, concurrency, audit schema, and 8...Bg4 / 11...Nxe4 / 16...Bxe5 tests (~2s)
.venv/bin/python tests/test_serious_blunders_async.py

# Fabian vs Zkr regression suite (10...c6 through 17...Be6, Tutor underestimation, NAG preservation)
.venv/bin/python tests/test_fabian_zkr_regressions.py
.venv/bin/python tests/test_fabian_zkr_regressions.py --real --engine /opt/homebrew/bin/stockfish

# Real Stockfish 19 regression tests (~2 minutes)
LUCAS_CHESS_ROOT="$PWD" STOCKFISH19="/opt/homebrew/bin/stockfish" \
  .venv/bin/python "$HANDOFF/tests/test_tactical_swing.py" --real
```

### Windows (Validation & Training Desktop)

```powershell
$env:LUCAS_CHESS_ROOT = (Get-Location).Path
$handoff = "<path-to-LucasChessCustom-Handoff>"

# Fast unit/policy, async Qt, and Fabian vs Zkr tests
python "$handoff\tests\test_policy.py"
python "$handoff\tests\test_tactical_swing.py"
python tests\test_serious_blunders_async.py
python tests\test_fabian_zkr_regressions.py

# Real Stockfish 19 regression tests (~3 minutes total)
$env:STOCKFISH19 = "$PWD\bin\OS\win32\Engines\stockfish\stockfish-windows-x86-64-universal.exe"
python "$handoff\tests\test_tactical_swing.py" --real
python tests\test_fabian_zkr_regressions.py --real --engine "$env:STOCKFISH19"
```

## Validation Status: macOS vs. Windows

### Completed on macOS (`feature/serious-blunders`)

| Check | Status | Notes |
|---|---|---|
| Baseline R6.2.4 startup (`9b1c1d0`) | Passed | `bin/LucasR.py -healthcheck` and full GUI launch verified in isolated `.venv` + `UserData/` using local `bin/OS/darwin/` runtime. |
| `tests/test_policy.py` | Passed | Mirrored UCI scores, compensated position, avoidable vs. existing mate, engine disagreement, and restricted `root_moves` search. |
| `tests/test_tactical_swing.py` (fast) | Passed | PGN/FEN fixture integrity, boundary thresholds (`199/200/299/300`, `400 cp` swing), color mirroring, and consecutive inaccuracies. |
| `tests/test_serious_blunders_async.py` | Passed | Verified `8...Bg4` (continue), `11...Nxe4` (`tactical_swing` stop), `16...Bxe5` (`material` stop), White/Black symmetry, normal moves skipping deep search, Qt event-loop responsiveness (14 main-thread ticks during worker execution), indeterminate progress dialog, duplicate-request guard, stale-result rejection, at-most-once move commit, engine error/timeout recovery, subprocess reaping, and extended JSONL audit schema. |
| `tests/test_tactical_swing.py --real` (`8...Bg4`) | Passed | Stockfish 19: `Nxd4` (`+2.51`) vs. `Bg4` (`+0.14`), loss `237 cp` -> `warning` (continue). |
| `tests/test_tactical_swing.py --real` (`11...Nxe4`) | Stopped (variance noted) | Stockfish 19: `c5` (`+3.43`, d25) vs. `Nxe4` (`-1.93`, d29), loss `536 cp`, `durable_loss=3`, `reply_capture=12.Nxe4`. Game **stopped**, classified as `material` rather than `tactical_swing` because `-1.93` was 7 cp above the `-2.00` cutoff due to multi-threaded search variance. |
| Customized GUI `Help configuration` & progress dialog | Passed | Visually confirmed **Stop only on confirmed serious blunders**, `Aviso cp = 200`, `Validar cp = 300`, persistence/clamping/legacy fallback, and the non-blocking **Validating potential serious blunder...** indeterminate progress dialog. |

### Still Requires Windows Validation

| Check | Procedure |
|---|---|
| Windows async GUI responsiveness | Play `11...Nxe4` and `16...Bxe5` on Windows against Fabian; verify the window stays responsive (no "Not Responding" title bar), the indeterminate progress dialog updates stage + elapsed time, conflicting clicks/moves are blocked, and the final stop dialog appears cleanly. |
| Windows cancel & reset during confirmation | Trigger deep validation on Windows and click **Cancel** (confirm graceful continuation + `status: "cancelled"` in `UserData\serious-blunders.jsonl`) and also test **Reinit** / **Close** mid-validation (confirm Stockfish process terminates cleanly in Task Manager and no stale dialog appears). |
| Windows fast + async + `--real` test suite | Run `test_policy.py`, `test_tactical_swing.py`, `tests\test_serious_blunders_async.py`, and `test_tactical_swing.py --real` against `stockfish-windows-x86-64-universal.exe`. |
| Live GUI regression: `11...Nxe4` | Open **Play -> Play against an engine -> Fabian -> Help configuration**, enable **Play as long as you make no mistakes** + **Stop only on confirmed serious blunders** (`200`/`300`), load the `11...Nxe4` FEN from `fixtures/positions.json` as Black, play `Nxe4`, and verify the stop dialog and `UserData\serious-blunders.jsonl`. |
| Live GUI regression: `8...Bg4` | Same setup with the `8...Bg4` FEN as Black; verify warning/continuation without stopping. |
| Original PWW mode fallback | Uncheck **Stop only on confirmed serious blunders** while keeping **Play as long as you make no mistakes** checked; verify original behavior. |
| White-side GUI check & Analysis Bar | Verify equivalent behavior playing as White and confirm Analysis Bar remains responsive after a stop dialog. |
| Reversible `UserData` migration | Only after all checks above pass, execute the SHA-256 verified migration in [docs/WINDOWS_BUILD.md](WINDOWS_BUILD.md). |
