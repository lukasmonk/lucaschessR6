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

When both `WITH_LIMIT_PWW` and `SERIOUS_ONLY` are enabled, `ManagerPlayAgainstEngine` delegates the per-move decision to `Code.PlayAgainstEngine.SeriousBlunders.assess(...)`:

```text
Player move (FEN, UCI)
  -> Fast Tutor MultiPV result (best_rm, user_rm)
  -> Preliminary filter (mover POV):
       - Not avoidable mate AND (mate score present OR loss < SERIOUS_WARN) -> continue silently
       - SERIOUS_WARN <= loss < SERIOUS_CHECK -> non-stopping warning in label2
       - Avoidable mate OR loss >= SERIOUS_CHECK -> Stockfish 19 confirmation
  -> Stockfish 19 deep confirmation (12 threads, 1024 MiB, MultiPV 3, 30s):
       - If played move not in MultiPV 3 -> second 30s search with root_moves=[played]
       - Extract mover-POV cp/mate, durable material loss, opponent checks, ply-2 reply capture
       - Classify: mate | material | attack | tactical_swing | warning
  -> Write JSONL audit entry to <folder_userdata>/serious-blunders.jsonl
  -> Return (stop_message, None) for stop decisions, or (None, notice) to continue
```

## Modified and Added Modules

All custom code is isolated under `bin/Code/PlayAgainstEngine/`:

| File | Responsibility |
|---|---|
| `WPlayAgainstEngine.py` | Adds the **Stop only on confirmed serious blunders** checkbox and `Aviso cp` / `Validar cp` spinboxes inside the existing `gb_pww` group box. Persists `SERIOUS_ONLY`, `SERIOUS_WARN`, and `SERIOUS_CHECK` in `save_dic()` / `restore_dic()`, clamping `SERIOUS_CHECK >= SERIOUS_WARN + 1`. |
| `ManagerPlayAgainstEngine.py` | Loads `self.serious_only` and `self.serious_thresholds`. Skips mandatory opening/book/line restrictions in `player_has_moved_mandatory()` when `serious_only` is active. Routes PWW evaluation to `SeriousBlunders.assess(...)` with the audit log located under `self.configuration.paths.folder_userdata()`. Keeps the original `elif` branch intact. |
| `SeriousBlunders.py` | Standalone decision engine using `python-chess` (`chess`, `chess.engine`). Implements `material()`, `classification()`, `tactical_swing()`, `outcome()`, `_default_engine_path()`, and `assess()`. Guards Windows-only `subprocess.CREATE_NO_WINDOW` for cross-platform execution. |

## Known Design Constraints & Technical Debt

- **Synchronous UCI execution**: Confirmation runs synchronously on the turn and can block the GUI for 30s (or 60s if the restricted second search runs).
- **Hardcoded confirmation profile**: Engine name (`"Stockfish 19"`), threads (`12`), hash (`1024 MiB`), MultiPV (`3`), time (`30s`), and classification thresholds are currently constants in `SeriousBlunders.py`.
- **FEN-only search context**: Confirmation reconstructs the board from the current FEN without full repetition history.
- **Mixed UI localization**: The custom checkbox label is in English while spinbox labels and feedback messages are in Spanish and not yet wrapped in `_()`.
- **Threshold boundary sensitivity**: Because `tactical_swing()` checks `played["cp"] <= -200`, multi-threaded Stockfish 19 search variance near `-2.00` (e.g., `-1.93` on `11...Nxe4`) can classify a confirmed stop as `material` instead of `tactical_swing`.
