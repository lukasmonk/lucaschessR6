"""Conservative, per-move training decision. Scores use the mover's perspective."""
from dataclasses import dataclass
from datetime import datetime
import json
from pathlib import Path
import shutil
import subprocess
import sys
import threading
import time
import uuid

import chess
import chess.engine

VALUES = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9}
MAJOR_AND_MINOR = (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN)

DEFAULT_THREADS = 12
DEFAULT_HASH_MIB = 1024
DEFAULT_MULTIPV = 3
DEFAULT_SECONDS_PER_SEARCH = 30
DEFAULT_SEARCH_TIMEOUT_MARGIN = 15.0

# Minimum Tutor centipawn loss required before lightweight tactical indicators
# can escalate a move below investigate_cp to deep Stockfish 19 confirmation.
CRITICAL_TACTICAL_INDICATORS = frozenset(
    {"fork_threat", "hanging_piece", "removed_defender", "discovered_attack", "forcing_material_loss"}
)
TACTICAL_ESCALATION_CRITICAL_MIN_CP = 50
TACTICAL_ESCALATION_GENERAL_MIN_CP = 100


@dataclass(frozen=True)
class ValidationRequest:
    """Immutable snapshot of a player move and validation settings."""

    fen: str
    played_uci: str
    player_is_white: bool
    tutor_best_uci: str
    tutor_best_cp: int
    tutor_best_mate: int
    tutor_user_cp: int
    tutor_user_mate: int
    warn_cp: int
    investigate_cp: int
    log_path: Path
    validation_id: str = ""
    session_id: str = ""
    move_id: int = 0
    move_number: int | None = None
    assigned_nag: int | None = None
    engine_path: Path | None = None
    threads: int = DEFAULT_THREADS
    hash_mib: int = DEFAULT_HASH_MIB
    multipv: int = DEFAULT_MULTIPV
    seconds_per_search: float = DEFAULT_SECONDS_PER_SEARCH
    search_timeout: float | None = None
    tutor_mistake_fallback: bool = False

    def __post_init__(self):
        if not self.validation_id:
            object.__setattr__(self, "validation_id", uuid.uuid4().hex)
        if not isinstance(self.log_path, Path):
            object.__setattr__(self, "log_path", Path(self.log_path))


@dataclass
class ValidationResult:
    """Result returned after preliminary or deep serious-blunder validation."""

    validation_id: str
    session_id: str
    move_id: int
    stop_message: str | None
    notice: str | None
    decision: str
    status: str
    audit: dict


def material(board, side):
    return sum(value * (len(board.pieces(piece, side)) - len(board.pieces(piece, not side)))
               for piece, value in VALUES.items())


def classification(loss, result, material_gap, new_mate, warn, investigate):
    if new_mate:
        return "mate"
    if loss < warn:
        return "continue"
    if loss >= investigate and result <= -150 and material_gap >= 3:
        return "material"
    return "warning"


def tactical_swing(best, played, loss):
    """Require a confirmed reversal and a forcing capture of a piece."""
    return (
        loss is not None
        and best["cp"] >= 200
        and played["cp"] <= -200
        and loss >= 400
        and played["reply_capture"] is not None
    )


def incremental_tactical_loss(best, played, cp_loss, investigate):
    """Identify new, preventable multi-ply tactical losses even from inferior positions.

    Compares Stockfish's confirmed best and played continuations from the same position.
    Never triggers when the resulting position is still favorable/compensated (> -200 cp).
    """
    if cp_loss is None or played["cp"] is None or best["cp"] is None:
        return False, None
    if played["cp"] > -200:
        return False, None
    if cp_loss < max(investigate, 350):
        return False, None

    incremental_material_gap = best["material"] - played["material"]
    durable_material_gap = min(played["durable_loss"], incremental_material_gap)

    if played.get("first_reply_fork") is not None and durable_material_gap >= 2:
        return True, "fork_refutation"

    if len(played.get("opponent_piece_captures", [])) > 0 and durable_material_gap >= 2 and cp_loss >= 400:
        return True, "delayed_material_loss"

    if best["cp"] < -100 and cp_loss >= 450 and played["checks"] >= 2 and durable_material_gap >= 2:
        return True, "inferior_position_attack"

    return False, None


def _hanging_squares(board: chess.Board, side: bool) -> set[int]:
    """Return squares of non-pawn pieces of `side` that are undefended or attacked by a lesser piece."""
    opp = not side
    hanging: set[int] = set()
    for ptype in MAJOR_AND_MINOR:
        pval = VALUES[ptype]
        for sq in board.pieces(ptype, side):
            attackers = board.attackers(opp, sq)
            if not attackers:
                continue
            defenders = board.attackers(side, sq)
            if not defenders:
                hanging.add(sq)
                continue
            min_attacker = min(
                VALUES.get(board.piece_type_at(a_sq), 10) for a_sq in attackers
            )
            if min_attacker < pval:
                hanging.add(sq)
    return hanging


def _captured_value(board: chess.Board, move: chess.Move) -> int:
    if not board.is_capture(move):
        return 0
    if board.is_en_passant(move):
        return VALUES[chess.PAWN]
    captured = board.piece_type_at(move.to_square)
    return VALUES.get(captured, 0)


def _fork_targets_after_reply(board: chess.Board, reply: chess.Move, opp: bool, mover: bool) -> list[str]:
    """Inspect targets attacked by `reply` after it has been pushed on `board`."""
    attacker_sq = reply.to_square
    attacker_piece = board.piece_type_at(attacker_sq)
    if attacker_piece is None:
        return []
    attacker_val = VALUES.get(attacker_piece, 10)

    # Ignore forks where the forking piece can be immediately captured cheaply
    # unless the move is a check and the capturing piece is not a pawn/lower-value piece
    # Wait: if the opponent's forking square is attacked by a lesser piece or undefended
    # and the mover can simply take it with a non-king piece (e.g., 17...Rf7 18.Nc7+ Rxc7),
    # it is not a genuine winning fork.
    mover_attackers = board.attackers(mover, attacker_sq)
    if mover_attackers:
        if not board.is_attacked_by(opp, attacker_sq):
            return []
        min_mover_att = min(VALUES.get(board.piece_type_at(sq), 10) for sq in mover_attackers)
        if min_mover_att <= attacker_val and not board.is_check():
            return []
        # Even with check, if a rook/minor/pawn can capture an undefended or lesser-defended knight, check above caught undefended.
        # If mover has a strictly lower-value attacker (e.g. pawn takes knight), not a real fork.
        if min_mover_att < attacker_val:
            return []

    attacked = board.attacks(attacker_sq)
    targets: list[tuple[int, str]] = []
    has_royal_or_major = False
    for sq in attacked:
        piece = board.piece_at(sq)
        if piece is None or piece.color != mover:
            continue
        if piece.piece_type == chess.KING:
            has_royal_or_major = True
            targets.append((100, f"king@{chess.square_name(sq)}"))
        elif piece.piece_type in (chess.QUEEN, chess.ROOK):
            has_royal_or_major = True
            targets.append((VALUES[piece.piece_type], f"{chess.piece_name(piece.piece_type)}@{chess.square_name(sq)}"))
        elif piece.piece_type in (chess.KNIGHT, chess.BISHOP):
            if not board.is_attacked_by(mover, sq) or attacker_val < VALUES[piece.piece_type]:
                targets.append((VALUES[piece.piece_type], f"{chess.piece_name(piece.piece_type)}@{chess.square_name(sq)}"))

    if len(targets) >= 2 and has_royal_or_major:
        targets.sort(key=lambda item: (-item[0], item[1]))
        return [label for _, label in targets]
    return []


def _max_opponent_winning_capture(board: chess.Board, mover: bool) -> int:
    best_gain = 0
    for m in board.legal_moves:
        if not board.is_capture(m):
            continue
        victim = board.piece_type_at(m.to_square)
        if victim not in MAJOR_AND_MINOR:
            continue
        v_val = VALUES[victim]
        a_val = VALUES.get(board.piece_type_at(m.from_square), 10)
        if not board.is_attacked_by(mover, m.to_square):
            gain = v_val
        elif v_val > a_val:
            gain = v_val - a_val
        else:
            gain = 0
        if gain > best_gain:
            best_gain = gain
    return best_gain


def _has_opponent_fork(board: chess.Board, opp: bool, mover: bool) -> tuple[bool, bool]:
    """Return (has_fork, has_check_fork) for opponent's immediate legal replies."""
    has_fork = False
    has_check_fork = False
    for m in board.legal_moves:
        is_check = board.gives_check(m)
        if not is_check and board.is_attacked_by(mover, m.to_square):
            continue
        board.push(m)
        targets = _fork_targets_after_reply(board, m, opp, mover)
        board.pop()
        if targets:
            has_fork = True
            if is_check:
                has_check_fork = True
                break
    return has_fork, has_check_fork


def detect_tactical_indicators(
    board_before: chess.Board,
    played_move: chess.Move,
    best_move: chess.Move | None = None,
) -> list[str]:
    """Detect lightweight, high-signal tactical indicators introduced by `played_move`.

    Indicators are used only to escalate suspicious moves to Stockfish 19 confirmation;
    they never stop a game on their own.
    """
    mover = board_before.turn
    opp = not mover

    board_after = board_before.copy()
    board_after.push(played_move)

    best_after: chess.Board | None = None
    if best_move is not None and best_move != played_move and best_move in board_before.legal_moves:
        best_after = board_before.copy()
        best_after.push(best_move)

    indicators: list[str] = []

    def add(name: str):
        if name not in indicators:
            indicators.append(name)

    # 1. Newly hanging pieces & removed defenders
    hang_before = _hanging_squares(board_before, mover)
    hang_after = _hanging_squares(board_after, mover)
    moved_piece = board_before.piece_type_at(played_move.from_square)
    moved_val = VALUES.get(moved_piece, 0)
    cap_val = _captured_value(board_before, played_move)

    if played_move.to_square in hang_after and moved_piece in MAJOR_AND_MINOR:
        if cap_val < moved_val:
            add("hanging_piece")

    newly_hanging_other = {sq for sq in (hang_after - hang_before) if sq != played_move.to_square}
    if newly_hanging_other:
        add("hanging_piece")
        add("removed_defender")

    # 2. Opponent forcing checks, forks, discovered attacks, and king exposure
    opp_checks_after = 0
    best_checks = sum(1 for m in best_after.legal_moves if best_after.gives_check(m)) if best_after is not None else 0

    mover_majors = list(board_after.pieces(chess.QUEEN, mover)) + list(board_after.pieces(chess.ROOK, mover))
    slider_attacked_before_reply = {
        sq: len(board_after.attackers(opp, sq)) for sq in mover_majors
    }

    for m in board_after.legal_moves:
        is_check = board_after.gives_check(m)
        if is_check:
            opp_checks_after += 1

        if is_check or not board_after.is_attacked_by(mover, m.to_square):
            board_after.push(m)
            targets = _fork_targets_after_reply(board_after, m, opp, mover)
            if targets:
                add("fork_threat")
                if is_check:
                    add("forcing_check")
            if is_check and mover_majors:
                for sq in mover_majors:
                    if board_after.piece_at(sq) is not None and len(board_after.attackers(opp, sq)) > slider_attacked_before_reply[sq]:
                        # Check if attack came from a square other than the moved piece (discovered attack)
                        other_attackers = [a for a in board_after.attackers(opp, sq) if a != m.to_square]
                        if other_attackers:
                            add("discovered_attack")
            board_after.pop()

    # Suppress fork_threat if best_move allowed the exact same fork threat
    if "fork_threat" in indicators and best_after is not None:
        best_has_fork, _ = _has_opponent_fork(best_after, opp, mover)
        if best_has_fork:
            indicators = [i for i in indicators if i not in ("fork_threat", "forcing_check")]

    if opp_checks_after >= 2 and (best_after is None or opp_checks_after > best_checks):
        add("king_exposure")

    # 3. Forcing material loss (1-ply winning capture not already present after best_move)
    max_cap_after = _max_opponent_winning_capture(board_after, mover)
    max_cap_best = _max_opponent_winning_capture(best_after, mover) if best_after is not None else 0
    if max_cap_after >= 2 and max_cap_after > max_cap_best:
        add("forcing_material_loss")

    return indicators


def outcome(board, info):
    side = board.turn
    opp = not side
    score = info["score"].pov(side)
    line = info["pv"][:12]
    position = board.copy()
    balances = []
    reply_capture = None
    first_reply_check = False
    first_reply_fork = None
    captures = []
    opponent_piece_captures = []
    checks = 0
    for index, move in enumerate(line):
        move_san = position.san(move)
        is_opp_turn = position.turn != side
        is_check = position.gives_check(move)
        if position.is_capture(move):
            captured = position.piece_type_at(move.to_square) or chess.PAWN
            capture = dict(move=move_san, square=chess.square_name(move.to_square),
                           piece=chess.piece_name(captured), by_opponent=is_opp_turn)
            captures.append(capture)
            if index == 1 and captured in MAJOR_AND_MINOR:
                reply_capture = capture
            if is_opp_turn and captured in MAJOR_AND_MINOR:
                opponent_piece_captures.append(capture)
        if is_opp_turn and is_check:
            checks += 1
            if index == 1:
                first_reply_check = True
        position.push(move)
        if index == 1 and is_opp_turn:
            targets = _fork_targets_after_reply(position, move, opp, side)
            if targets:
                first_reply_fork = dict(
                    move=move_san,
                    square=chess.square_name(move.to_square),
                    targets=targets,
                    is_check=is_check,
                )
        balances.append(material(position, side))
    durable_loss = material(board, side) - max(balances[-3:])

    return dict(cp=score.score(), mate=score.mate(), material=material(position, side), durable_loss=durable_loss,
                checks=checks, captures=captures, reply_capture=reply_capture,
                first_reply_check=first_reply_check, first_reply_fork=first_reply_fork,
                opponent_piece_captures=opponent_piece_captures,
                move=board.san(line[0]), line=board.variation_san(line), depth=info["depth"])


def _default_engine_path():
    os_root = Path(__file__).resolve().parents[2] / "OS"
    if sys.platform == "win32":
        return os_root / "win32/Engines/stockfish/stockfish-windows-x86-64-universal.exe"
    if sys.platform == "darwin":
        bundled = os_root / "darwin/Engines/stockfish/stockfish"
        if bundled.exists():
            return bundled
        system_sf = shutil.which("stockfish")
        if system_sf:
            return Path(system_sf)
        return bundled
    return os_root / "linux/Engines/stockfish/stockfish-linux-x86-64-universal"


def terminate_engine(engine):
    """Best-effort, thread-safe termination and reaping of a python-chess engine process."""
    if engine is None:
        return
    transport = getattr(engine, "transport", None)
    if transport is None:
        protocol = getattr(engine, "protocol", None)
        transport = getattr(protocol, "transport", None) if protocol is not None else None

    proc = getattr(transport, "_proc", None) if transport is not None else None

    try:
        if transport is not None and hasattr(transport, "terminate"):
            transport.terminate()
    except Exception:
        pass

    if proc is not None:
        try:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=1.5)
                except Exception:
                    proc.kill()
                    proc.wait(timeout=1.5)
        except Exception:
            pass

    try:
        if hasattr(engine, "close"):
            engine.close()
    except Exception:
        pass


def _append_audit(log_path: Path, audit: dict) -> bool:
    try:
        log_path.parent.mkdir(parents=True, exist_ok=True)
        with open(log_path, "a", encoding="utf-8") as stream:
            stream.write(json.dumps(audit, ensure_ascii=False) + "\n")
        return True
    except OSError:
        return False


def _base_audit(
    request: ValidationRequest,
    board: chess.Board,
    san: str,
    started_iso: str,
    tactical_indicators: list[str] | None = None,
    preliminary_decision: str = "investigate",
    preliminary_reason: str = "tutor_threshold",
    deep_validation_requested: bool = False,
) -> dict:
    tutor_loss_cp = (
        None
        if (request.tutor_best_mate or request.tutor_user_mate)
        else (request.tutor_best_cp - request.tutor_user_cp)
    )
    return dict(
        validation_id=request.validation_id,
        session_id=request.session_id,
        move_id=request.move_id,
        move_number=request.move_number if request.move_number is not None else board.fullmove_number,
        time=started_iso,
        started_at=started_iso,
        fen=request.fen,
        move=san,
        uci=request.played_uci,
        player_color="white" if request.player_is_white else "black",
        tutor_best=request.tutor_best_uci,
        tutor_cp=[request.tutor_best_cp, request.tutor_user_cp],
        tutor_mates=[request.tutor_best_mate, request.tutor_user_mate],
        tutor_loss_cp=tutor_loss_cp,
        assigned_nag=request.assigned_nag,
        warning=request.warn_cp,
        investigate=request.investigate_cp,
        preliminary_decision=preliminary_decision,
        preliminary_reason=preliminary_reason,
        tactical_indicators=list(tactical_indicators or []),
        deep_validation_requested=deep_validation_requested,
        search_count=0,
        search_durations=[],
    )


def _should_escalate_from_indicators(
    indicators: list[str],
    loss: int,
    played_uci: str,
    tutor_best_uci: str,
    warn_cp: int,
) -> bool:
    if not indicators or played_uci == tutor_best_uci:
        return False
    if any(ind in CRITICAL_TACTICAL_INDICATORS for ind in indicators):
        return loss >= TACTICAL_ESCALATION_CRITICAL_MIN_CP
    return loss >= min(warn_cp, TACTICAL_ESCALATION_GENERAL_MIN_CP)


def preliminary_check(request: ValidationRequest) -> tuple[bool, ValidationResult | None]:
    """Run the fast Tutor + lightweight tactical filter on the main thread.

    Every evaluated player move is audited to ``request.log_path`` (lightweight JSONL).
    Returns ``(True, None)`` when deep Stockfish 19 confirmation is required.
    Returns ``(False, ValidationResult)`` when the move resolves without deep search.
    """
    started_dt = datetime.now()
    started_mono = time.monotonic()
    board = chess.Board(request.fen)
    played_move = board.parse_uci(request.played_uci)
    san = board.san(played_move)
    best_move = None
    if request.tutor_best_uci:
        try:
            candidate = board.parse_uci(request.tutor_best_uci)
            if candidate in board.legal_moves:
                best_move = candidate
        except ValueError:
            best_move = None

    new_mate = request.tutor_user_mate < 0 and request.tutor_best_mate >= 0
    loss = request.tutor_best_cp - request.tutor_user_cp
    has_mate = bool(request.tutor_best_mate or request.tutor_user_mate)

    # Only compute lightweight tactical indicators when we haven't already triggered
    # deep validation and there is a non-mate, non-best-move loss worth inspecting.
    tactical_indicators: list[str] = []
    if (
        not new_mate
        and not has_mate
        and loss < request.investigate_cp
        and loss >= TACTICAL_ESCALATION_CRITICAL_MIN_CP
        and request.played_uci != request.tutor_best_uci
    ):
        tactical_indicators = detect_tactical_indicators(board, played_move, best_move)

    if new_mate:
        return True, None
    if not has_mate and loss >= request.investigate_cp:
        return True, None
    if not has_mate and _should_escalate_from_indicators(
        tactical_indicators, loss, request.played_uci, request.tutor_best_uci, request.warn_cp
    ):
        return True, None

    completed_iso = datetime.now().isoformat()
    elapsed = round(time.monotonic() - started_mono, 3)

    if has_mate or loss < request.warn_cp:
        prelim_reason = "tutor_mate_present" if has_mate else "below_warning_threshold"
        audit = _base_audit(
            request,
            board,
            san,
            started_dt.isoformat(),
            tactical_indicators=tactical_indicators,
            preliminary_decision="continue",
            preliminary_reason=prelim_reason,
            deep_validation_requested=False,
        )
        audit.update(
            time=completed_iso,
            completed_at=completed_iso,
            elapsed_seconds=elapsed,
            status="skipped",
            decision="continue",
            final_decision="continue",
            classification_reason=prelim_reason,
            classification_source="preliminary_tutor",
            message="",
        )
        _append_audit(request.log_path, audit)
        return False, ValidationResult(
            validation_id=request.validation_id,
            session_id=request.session_id,
            move_id=request.move_id,
            stop_message=None,
            notice=None,
            decision="continue",
            status="skipped",
            audit=audit,
        )

    message = f"Aviso: {san}. El Tutor estima una pérdida de {loss} cp."
    audit = _base_audit(
        request,
        board,
        san,
        started_dt.isoformat(),
        tactical_indicators=tactical_indicators,
        preliminary_decision="warning",
        preliminary_reason="tutor_warning_range",
        deep_validation_requested=False,
    )
    audit.update(
        time=completed_iso,
        completed_at=completed_iso,
        elapsed_seconds=elapsed,
        status="completed",
        decision="warning",
        final_decision="warning",
        classification_reason="tutor_warning",
        classification_source="preliminary_tutor",
        message=message,
    )
    if not _append_audit(request.log_path, audit):
        return False, ValidationResult(
            validation_id=request.validation_id,
            session_id=request.session_id,
            move_id=request.move_id,
            stop_message=None,
            notice="No se pudo registrar la decisión. Puedes continuar.",
            decision="warning",
            status="log_error",
            audit=audit,
        )

    return False, ValidationResult(
        validation_id=request.validation_id,
        session_id=request.session_id,
        move_id=request.move_id,
        stop_message=None,
        notice=message,
        decision="warning",
        status="completed",
        audit=audit,
    )


def run_deep_validation(
    request: ValidationRequest,
    progress_callback=None,
    cancel_event: threading.Event | None = None,
    cancel_reason_fn=None,
    engine_register_cb=None,
) -> ValidationResult:
    """Execute independent Stockfish 19 confirmation (safe for worker threads)."""

    def emit_stage(stage: str):
        if progress_callback is not None:
            try:
                progress_callback(stage)
            except Exception:
                pass

    def is_cancelled() -> bool:
        return cancel_event is not None and cancel_event.is_set()

    def get_cancel_reason() -> str:
        if cancel_reason_fn is not None:
            try:
                reason = cancel_reason_fn()
                if reason:
                    return str(reason)
            except Exception:
                pass
        return "cancelled"

    started_iso = datetime.now().isoformat()
    started_mono = time.monotonic()
    board = chess.Board(request.fen)
    played_move = board.parse_uci(request.played_uci)
    san = board.san(played_move)
    best_move = None
    if request.tutor_best_uci:
        try:
            candidate = board.parse_uci(request.tutor_best_uci)
            if candidate in board.legal_moves:
                best_move = candidate
        except ValueError:
            best_move = None

    new_mate = request.tutor_user_mate < 0 and request.tutor_best_mate >= 0
    tutor_loss = request.tutor_best_cp - request.tutor_user_cp
    tactical_indicators = detect_tactical_indicators(board, played_move, best_move)
    if new_mate:
        prelim_reason = "tutor_mate"
    elif tutor_loss >= request.investigate_cp:
        prelim_reason = "tutor_threshold"
    else:
        prelim_reason = "tactical_indicator"

    audit = _base_audit(
        request,
        board,
        san,
        started_iso,
        tactical_indicators=tactical_indicators,
        preliminary_decision="investigate",
        preliminary_reason=prelim_reason,
        deep_validation_requested=True,
    )

    search_durations: list[float] = []
    decision = "warning"
    message = "Validación inconclusa. Puedes continuar."
    status = "completed"
    reason: str | None = None
    classification_source = "stockfish_confirmation"

    search_timeout = (
        request.search_timeout
        if request.search_timeout is not None
        else max(float(request.seconds_per_search) + DEFAULT_SEARCH_TIMEOUT_MARGIN, 1.0)
    )
    timed_out = threading.Event()
    active_engine = [None]

    def register_engine(eng):
        active_engine[0] = eng
        if engine_register_cb is not None:
            try:
                engine_register_cb(eng)
            except Exception:
                pass

    def run_timed_search(fn):
        timer = threading.Timer(search_timeout, _on_timeout)
        timer.daemon = True
        t0 = time.monotonic()
        timer.start()
        try:
            return fn()
        finally:
            timer.cancel()
            search_durations.append(round(time.monotonic() - t0, 3))

    def _on_timeout():
        timed_out.set()
        terminate_engine(active_engine[0])

    try:
        if is_cancelled():
            status = "cancelled"
            reason = get_cancel_reason()
            classification_source = "cancelled_fallback"
            message = "Validación cancelada. Puedes continuar."
        else:
            emit_stage("Starting Stockfish 19...")
            exe = _default_engine_path()
            popen_kwargs = {}
            if hasattr(subprocess, "CREATE_NO_WINDOW"):
                popen_kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW

            with chess.engine.SimpleEngine.popen_uci(str(request.engine_path or exe), **popen_kwargs) as engine:
                register_engine(engine)
                try:
                    if is_cancelled():
                        terminate_engine(engine)
                        status = "cancelled"
                        reason = get_cancel_reason()
                        classification_source = "cancelled_fallback"
                        message = "Validación cancelada. Puedes continuar."
                    else:
                        if engine.id.get("name") != "Stockfish 19":
                            raise ValueError(str(engine.id))
                        engine.configure({"Threads": request.threads, "Hash": request.hash_mib})
                        limit = chess.engine.Limit(time=request.seconds_per_search)

                        emit_stage(
                            f"Analyzing top candidate moves (MultiPV {request.multipv}, "
                            f"{int(request.seconds_per_search)}s)..."
                        )
                        infos = run_timed_search(
                            lambda: engine.analyse(board, limit, multipv=request.multipv)
                        )

                        if timed_out.is_set():
                            raise TimeoutError(f"Search timed out after {search_timeout:.1f}s")
                        if is_cancelled():
                            status = "cancelled"
                            reason = get_cancel_reason()
                            classification_source = "cancelled_fallback"
                            message = "Validación cancelada. Puedes continuar."
                        else:
                            selected = next((i for i in infos if i["pv"][0].uci() == request.played_uci), None)
                            if selected is None:
                                emit_stage(
                                    f"Evaluating played move {san} specifically "
                                    f"({int(request.seconds_per_search)}s)..."
                                )
                                selected = run_timed_search(
                                    lambda: engine.analyse(board, limit, root_moves=[played_move])
                                )
                                if timed_out.is_set():
                                    raise TimeoutError(f"Search timed out after {search_timeout:.1f}s")

                            if is_cancelled():
                                status = "cancelled"
                                reason = get_cancel_reason()
                                classification_source = "cancelled_fallback"
                                message = "Validación cancelada. Puedes continuar."
                            else:
                                emit_stage("Finalizing validation...")
                                a, b = outcome(board, infos[0]), outcome(board, selected)
                                audit.update(
                                    engine="Stockfish 19",
                                    threads=request.threads,
                                    hash_mib=request.hash_mib,
                                    multipv=request.multipv,
                                    seconds_per_search=request.seconds_per_search,
                                    best=a,
                                    played=b,
                                    candidates=[outcome(board, i) for i in infos],
                                )
                                forced = (
                                    b["mate"] is not None
                                    and b["mate"] < 0
                                    and (a["mate"] is None or a["mate"] > 0)
                                )
                                cp_loss = None if a["cp"] is None or b["cp"] is None else max(0, a["cp"] - b["cp"])
                                decision = classification(
                                    cp_loss or 0,
                                    b["cp"] or 0,
                                    min(b["durable_loss"], a["material"] - b["material"]),
                                    forced,
                                    request.warn_cp,
                                    request.investigate_cp,
                                )
                                if (
                                    decision == "warning"
                                    and cp_loss is not None
                                    and cp_loss >= request.investigate_cp
                                    and b["cp"] <= -450
                                    and a["cp"] >= -100
                                    and b["checks"] >= 2
                                ):
                                    decision = "attack"
                                if tactical_swing(a, b, cp_loss):
                                    decision = "tactical_swing"
                                tactical_subreason = None
                                if decision == "warning":
                                    is_inc_blunder, tactical_subreason = incremental_tactical_loss(
                                        a, b, cp_loss, request.investigate_cp
                                    )
                                    if is_inc_blunder:
                                        decision = "tactical_blunder"
                                        audit["tactical_subreason"] = tactical_subreason

                                def fmt(v):
                                    return f'M{v["mate"]:+}' if v["mate"] is not None else f'{v["cp"]/100:+.2f}'

                                message = (
                                    f'{san}. Mejor alternativa: {a["move"]}. Desde tu perspectiva: '
                                    f'{fmt(a)} → {fmt(b)}. Pérdida: '
                                    f'{str(cp_loss)+" cp" if cp_loss is not None else "mate, sin equivalencia en cp"}. '
                                    f'Continuación: {b["line"]}. '
                                )
                                if decision == "mate":
                                    message += (
                                        "Permitiste un mate evitable. Revisa los jaques del rival "
                                        "y las casillas de escape de tu rey."
                                    )
                                elif decision == "tactical_swing":
                                    reply = b["reply_capture"]
                                    names = {"knight": "caballo", "bishop": "alfil", "rook": "torre", "queen": "dama"}
                                    piece = names[reply["piece"]]
                                    message += (
                                        f'Vuelco táctico confirmado. {reply["move"]} captura tu {piece} '
                                        f'en {reply["square"]}. La variante muestra cómo el rival aprovecha el cambio. '
                                        'Antes de mover, calcula todas las capturas y recapturas de ambos lados '
                                        'y comprueba qué pieza pierde un defensor.'
                                    )
                                elif decision == "tactical_blunder":
                                    fork = b.get("first_reply_fork")
                                    if fork is not None:
                                        message += (
                                            f'Error táctico grave confirmado. {fork["move"]} crea un ataque doble '
                                            'con pérdida decisiva de material en la variante. Antes de mover, '
                                            'revisa jaques, horquillas y piezas indefensas.'
                                        )
                                    else:
                                        message += (
                                            "Error táctico grave confirmado. La variante forzada provoca una pérdida "
                                            "decisiva de material en varias jugadas. Revisa jaques, capturas y "
                                            "defensores antes de mover."
                                        )
                                elif decision == "attack":
                                    message += (
                                        "Tu rey queda bajo un ataque decisivo. Sigue los jaques de la variante "
                                        "y comprueba las salidas del rey antes de mover."
                                    )
                                elif decision == "material":
                                    fork = b.get("first_reply_fork")
                                    if fork is not None:
                                        message += (
                                            f'La continuación rival inicia con {fork["move"]} (ataque doble) y '
                                            "obtiene material decisivo dejándote inferior. Revisa jaques, horquillas "
                                            "y recapturas hasta que termine el intercambio."
                                        )
                                    else:
                                        message += (
                                            "La continuación rival obtiene material decisivo y te deja inferior. "
                                            "Revisa capturas y recapturas hasta que termine el intercambio."
                                        )
                                else:
                                    message += "Puedes continuar."
                finally:
                    if is_cancelled() or timed_out.is_set():
                        terminate_engine(engine)
                    register_engine(None)
    except TimeoutError as exc:
        status = "timeout"
        reason = str(exc)
        classification_source = "timeout_fallback"
        decision, message = "warning", "Validación inconclusa. Puedes continuar."
    except Exception as exc:
        if is_cancelled():
            status = "cancelled"
            reason = get_cancel_reason()
            classification_source = "cancelled_fallback"
            decision, message = "warning", "Validación cancelada. Puedes continuar."
        elif timed_out.is_set():
            status = "timeout"
            reason = f"Search timed out after {search_timeout:.1f}s"
            classification_source = "timeout_fallback"
            decision, message = "warning", "Validación inconclusa. Puedes continuar."
        else:
            status = "error"
            audit["error"] = str(exc)
            classification_source = "error_fallback"
            decision, message = "warning", "Validación inconclusa. Puedes continuar."

    completed_iso = datetime.now().isoformat()
    elapsed = round(time.monotonic() - started_mono, 3)
    is_stop = status == "completed" and decision in (
        "material",
        "mate",
        "attack",
        "tactical_swing",
        "tactical_blunder",
    )
    if status != "completed":
        final_decision = "inconclusive"
        classification_reason = status
    elif is_stop:
        final_decision = "stop"
        classification_reason = decision
    elif decision == "continue":
        final_decision = "continue"
        classification_reason = "below_warning_threshold"
    else:
        final_decision = "warning"
        classification_reason = decision

    audit.update(
        time=completed_iso,
        completed_at=completed_iso,
        elapsed_seconds=elapsed,
        search_count=len(search_durations),
        search_durations=search_durations,
        status=status,
        decision=decision,
        final_decision=final_decision,
        classification_reason=classification_reason,
        classification_source=classification_source,
        message=message,
    )
    if reason is not None:
        audit["reason"] = reason

    if not _append_audit(request.log_path, audit):
        return ValidationResult(
            validation_id=request.validation_id,
            session_id=request.session_id,
            move_id=request.move_id,
            stop_message=None,
            notice="No se pudo registrar la decisión. Puedes continuar.",
            decision="warning",
            status="log_error",
            audit=audit,
        )

    return ValidationResult(
        validation_id=request.validation_id,
        session_id=request.session_id,
        move_id=request.move_id,
        stop_message=message if is_stop else None,
        notice=None if is_stop else message,
        decision=decision,
        status=status,
        audit=audit,
    )


def assess(fen, played, best, user, warn, investigate, log_path, engine_path=None):
    """Synchronous entry point retained for backward compatibility and unit tests."""
    board = chess.Board(fen)
    request = ValidationRequest(
        fen=fen,
        played_uci=played,
        player_is_white=board.turn == chess.WHITE,
        tutor_best_uci=best.movimiento() if hasattr(best, "movimiento") else "",
        tutor_best_cp=best.puntos,
        tutor_best_mate=best.mate,
        tutor_user_cp=user.puntos,
        tutor_user_mate=user.mate,
        warn_cp=warn,
        investigate_cp=investigate,
        log_path=Path(log_path),
        engine_path=Path(engine_path) if engine_path is not None else None,
    )
    needs_deep, quick_result = preliminary_check(request)
    if not needs_deep:
        return quick_result.stop_message, quick_result.notice
    result = run_deep_validation(request)
    return result.stop_message, result.notice
