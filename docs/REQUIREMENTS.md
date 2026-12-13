# Training Mode Requirements

## Pedagogical Objective

Support structured training games against intermediate engines (such as Fabian, ~1700 Elo) to reinforce opening repertoires (KIA, KID, Pirc), piece development and coordination, king safety, and tactical threat anticipation.

The mode must allow reasonable plans and minor inaccuracies while using Stockfish 19 to confirm serious tactical blunders and explain their concrete consequences.

## Functional Requirements

1. **Opt-in Mode & Backward Compatibility**
   - Expose **Stop only on confirmed serious blunders** inside **Help configuration -> Play as long as you make no mistakes**.
   - Keep the original "Play as long as you make no mistakes" flow fully accessible when the option is unchecked.
   - Legacy profiles missing `SERIOUS_ONLY`, `SERIOUS_WARN`, or `SERIOUS_CHECK` must default to original behavior (`False`, `200`, `300`).
2. **Per-Move Evaluation & NAG Preservation**
   - Preserve original move evaluations and NAGs (`!`, `!!`, `?!`, `?`, `??`).
   - Evaluate loss strictly per move from the mover's perspective, with no reference to the first analyzed move and no cumulative penalty across turns.
3. **Configurable Preliminary Thresholds & Tactical Indicators**
   - Default thresholds: `0–199 cp` continue silently; `200–299 cp` show a non-stopping warning; `>= 300 cp` (or an avoidable mate detected by the Tutor) trigger deep Stockfish 19 confirmation.
   - Lightweight tactical indicators (newly hanging pieces, removed defenders, opponent forks/check-forks, discovered attacks, king exposure, forcing 1-ply material loss) can escalate suspicious moves below `SERIOUS_CHECK` (when Tutor loss is at least `50 cp` for critical indicators or `100 cp` for general indicators and the played move is not the Tutor's best move) to Stockfish confirmation. Indicators never stop a game by themselves.
   - Persist `SERIOUS_ONLY`, `SERIOUS_WARN`, and `SERIOUS_CHECK` in the profile, enforcing `SERIOUS_CHECK >= SERIOUS_WARN + 1` on save.
   - If confirmation is inconclusive or fails, allow play to continue with a notice.
4. **Confirmed Stop Conditions (Stockfish 19)**
   - **Avoidable mate (`mate`)**: Chosen move allows forced mate against the player while the best alternative does not.
   - **Decisive material loss (`material`)**: Confirmed loss `>= SERIOUS_CHECK`, resulting eval `<= -150 cp`, and `>= 3` points of durable material loss along the principal variation (also compared against the best alternative).
   - **Decisive attack (`attack`)**: Confirmed loss `>= SERIOUS_CHECK`, evaluation drops from `>= -100 cp` to `<= -450 cp`, and the opponent delivers `>= 2` checks in the variation.
   - **Confirmed tactical swing (`tactical_swing`)**: Best alternative `>= +200 cp`, played move `<= -200 cp`, confirmed loss `>= 400 cp`, and the opponent's immediate reply captures a knight, bishop, rook, or queen. When both `material` and `tactical_swing` match, `tactical_swing` takes precedence.
   - **Incremental multi-ply tactical blunder (`tactical_blunder`)**: Confirmed incremental loss `>= max(SERIOUS_CHECK, 350)` leaving the player `<= -200 cp` even from an already-inferior position, backed by Stockfish PV evidence of a forcing fork (including non-capturing checks like `18.Nc7+`), delayed forced piece capture (`>= 2` pts durable incremental loss and `>= 400 cp` loss), or an inferior-position king attack (`>= 2` checks, `>= 2` pts durable loss, `>= 450 cp` loss). Compensated sacrifices and still-winning positions (`> -200 cp`) never stop.
5. **Pedagogical Feedback & Per-Move Audit Logging**
   - Present a clear explanation of what was played, the best alternative, the evaluation swing, the opponent's refutation line (including fork motifs when present), and what to check before moving.
   - Append a structured JSONL audit record for **every evaluated player move** (including `continue` moves that skip deep search) to `UserData/serious-blunders.jsonl`.
   - Preserve original Lucas Chess NAGs (`!!`, `!`, `!?`, `?!`, `?`, `??`), numerical evaluations, and PGN color coding independently of the serious-blunder stopping policy across both sync and async move completion.
6. **Non-Interference**
   - Do not alter opening repertoires, training progress, unrelated engines, Analyzer profiles, or Analysis Bar configuration.

## Performance & Safety Requirements

- Use the fast Tutor as a preliminary filter; invoke deep Stockfish 19 confirmation (`Threads=12`, `Hash=1024 MiB`, `MultiPV=3`, `30s` per search, unrestricted depth) only on stop candidates.
- When the played move falls outside MultiPV 3, run a second `30s` search restricted to `root_moves=[played]` from the same FEN.
- Enforce color symmetry (mover's POV) and separate handling of mate vs. centipawn scores.
- Never stop a game because of engine disagreement, evaluation noise, or dropping from a huge winning advantage to a still-winning position (e.g., `+9.00` to `+5.50`).

## Acceptance Criteria

| Scenario | Expected Behavior |
|---|---|
| Legacy profile without `SERIOUS_*` keys | Runs original PWW mode; defaults to `SERIOUS_ONLY=False`, `200`, `300`. |
| Threshold boundaries (`199`, `200`, `299`, `300 cp`) | Continue, warn, warn, and trigger confirmation respectively (`300 cp` alone does not stop). |
| `8...Bg4` regression | Continue play; optional warning about missed opportunity (`8...Nxd4`). |
| `11...Nxe4` regression | Stop play on confirmed blunder; explain `12.Nxe4` and log JSONL audit entry. |
| `+9.00` to `+5.50` | Continue play. |
| Consecutive minor inaccuracies | No cumulative stop across turns. |
| Mirrored White/Black positions | Identical decision from the mover's perspective. |
| Avoidable mate vs. already inevitable mate | Stop on avoidable mate; do not flag an already forced mate as newly allowed. |
| Engine error or log write failure | Continue play gracefully with a user-facing notice. |
| Profile save/reload | `SERIOUS_ONLY`, `SERIOUS_WARN`, and `SERIOUS_CHECK` persist across restarts. |

## Deferred Scope (Future Iterations)

The following items are explicitly **out of scope** for this baseline migration phase:

- Expanding tactical-swing detection beyond immediate piece captures on ply 2 (e.g., deflections, delayed tactics, non-capturing refutations).
- Asynchronous confirmation search with progress indicator, cancellation, and clock pause/resume.
- Configurable confirmation engine path, UCI parameters, and internal thresholds in the UI.
- Full i18n/localization cleanup for the custom UI labels and dialog messages.
- Opening-book bypass handling and end-to-end Analysis Bar integration tests.
