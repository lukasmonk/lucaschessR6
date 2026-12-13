# Architecture

## Lucas Chess R6 Runtime Overview

- Entry point: `bin/LucasR.py` -> `Code.Main.Init.init()` -> `Code.Main.LucasChessGui.run_gui()`.
- Platform resolution (`bin/Code/__init__.py`): maps `sys.platform` to `bin/OS/win32`, `bin/OS/linux`, or `bin/OS/darwin` and inserts that folder into `sys.path` to load `FasterCode`, `OSEngines.py`, `uci_options_v2.sqlite`, and bundled engines.
- User data (`bin/Code/Config/ConfigPaths.py`): defaults to `<repo-root>/UserData` via `configuration.paths.folder_userdata()`.

## Original vs. Custom "Play as Long as You Make No Mistakes" Flow

### Original Flow (`SERIOUS_ONLY = False`)

In `bin/Code/PlayAgainstEngine/ManagerPlayAgainstEngine.py`, `player_has_moved()` runs:

1. `Tutor.launch_tutor(self.mrm_tutor, rm_user, tp=MISTAKE)` — delegates to `AnalysisEval.evaluate` using a non-linear curve; any `MISTAKE` or `BLUNDER` stops the game with `"You have made a bad move."`.
2. `self.pww_centipawns_lost(self.mrm_tutor, rm_user) > self.limit_pww` — compares the current move against the best evaluation of the first analyzed player move (via `score_abs5()`), which can trigger stops due to multi-turn drift.

### Custom Flow (`SERIOUS_ONLY = True`)

When both `WITH_LIMIT_PWW` and `SERIOUS_ONLY` are enabled, `ManagerPlayAgainstEngine` snapshots the move state into an immutable `ValidationRequest` and runs a two-phase pipeline:

```text
Player move (FEN, UCI) on Qt main thread
  -> Fast Tutor MultiPV result (best_rm, user_rm)
  -> Preliminary filter (SeriousBlunders.preliminary_check, < 1 ms on main thread):
       - Computes lightweight tactical indicators when 50 cp <= loss < SERIOUS_CHECK and played != best
       - Normal / continue moves -> log lightweight JSONL diagnostic record, commit move immediately
       - Warning-only moves -> log warning JSONL, show notice in label2, commit move immediately
       - Avoidable mate, loss >= SERIOUS_CHECK, or tactical-indicator escalation -> lock board/toolbar, show non-blocking progress dialog, start QThread
  -> Background QThread (SeriousBlunderWorker -> SeriousBlunders.run_deep_validation):
       - Stockfish 19 (Threads=12, Hash=1024 MiB, MultiPV=3, 30s/search, no fixed depth limit)
       - If played move not in MultiPV 3 -> second 30s search with root_moves=[played]
       - Evaluates mate, material, attack, tactical_swing, and incremental_tactical_loss (multi-ply / non-capturing forks / inferior-position blunders)
       - Emits live stage updates to SeriousBlunderProgressDialog (indeterminate bar + elapsed timer)
       - Handles cancellation, per-search timeout, and guaranteed Stockfish subprocess reaping
       - Writes extended JSONL audit entry to <folder_userdata>/serious-blunders.jsonl
  -> Queued completion callback on Qt main thread (_on_serious_validation_finished):
       - Drops stale results if session_id, validation_id, or game state changed
       - Guarantees at-most-once move commit via move_id tracking
       - Applies notice or stop dialog + best-move arrow, restores UI, and calls _finish_player_move() using the snapshotted mrm_tutor so move.analysis and original NAGs are always preserved
```

## Modified and Added Modules

All custom code is isolated under `bin/Code/PlayAgainstEngine/`:

| File | Responsibility |
|---|---|
| `WPlayAgainstEngine.py` | Adds the **Stop only on confirmed serious blunders** checkbox and `Aviso cp` / `Validar cp` spinboxes inside the existing `gb_pww` group box. Persists `SERIOUS_ONLY`, `SERIOUS_WARN`, and `SERIOUS_CHECK` in `save_dic()` / `restore_dic()`, clamping `SERIOUS_CHECK >= SERIOUS_WARN + 1`. |
| `ManagerPlayAgainstEngine.py` | Loads `self.serious_only` and `self.serious_thresholds`. Skips mandatory opening/book/line restrictions when `serious_only` is active. Snapshots immutable `ValidationRequest`s, enforces per-game validation-in-progress guards and session/move identity checks, prevents conflicting actions while validating, cancels in-flight workers on game reset/close/resign/adjourn, and commits each move at most once on the main thread. Keeps the original `elif` branch intact. |
| `SeriousBlunders.py` | Pure-Python (`python-chess`) decision engine. Provides `ValidationRequest`, `ValidationResult`, `preliminary_check()`, `run_deep_validation()`, `terminate_engine()`, and backward-compatible `assess()`. Preserves exact Stockfish 19 parameters, thresholds, classification, and pedagogical messages while adding extended JSONL audit metadata (`validation_id`, `started_at`, `completed_at`, `elapsed_seconds`, `search_count`, `search_durations`, `status`, `reason`, `error`). |
| `SeriousBlundersAsync.py` | Qt integration module providing `SeriousBlunderWorker(QThread)` and `SeriousBlunderProgressDialog(QDialog)` with indeterminate progress bar, live analysis stage text, elapsed timer, and thread-safe cancellation. |

## Known Design Constraints & Technical Debt

- **Hardcoded confirmation profile**: Engine name (`"Stockfish 19"`), threads (`12`), hash (`1024 MiB`), MultiPV (`3`), time (`30s`), and classification thresholds are currently constants in `SeriousBlunders.py`.
- **FEN-only search context**: Confirmation reconstructs the board from the current FEN without full repetition history.
- **Mixed UI localization**: The custom checkbox label and progress dialog are in English while spinbox labels and feedback messages are in Spanish and not yet wrapped in `_()`.
- **Threshold boundary sensitivity**: Because `tactical_swing()` checks `played["cp"] <= -200`, multi-threaded Stockfish 19 search variance near `-2.00` (e.g., `-1.93` on `11...Nxe4`) can classify a confirmed stop as `material` instead of `tactical_swing`.
