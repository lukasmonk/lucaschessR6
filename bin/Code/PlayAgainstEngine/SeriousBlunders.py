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

DEFAULT_THREADS = 12
DEFAULT_HASH_MIB = 1024
DEFAULT_MULTIPV = 3
DEFAULT_SECONDS_PER_SEARCH = 30
DEFAULT_SEARCH_TIMEOUT_MARGIN = 15.0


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


def outcome(board, info):
    side = board.turn
    score = info["score"].pov(side)
    line = info["pv"][:12]
    position = board.copy()
    balances = []
    reply_capture = None
    captures = []
    checks = 0
    for index, move in enumerate(line):
        if position.is_capture(move):
            captured = position.piece_type_at(move.to_square) or chess.PAWN
            capture = dict(move=position.san(move), square=chess.square_name(move.to_square),
                           piece=chess.piece_name(captured), by_opponent=position.turn != side)
            captures.append(capture)
            if index == 1 and captured in (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN):
                reply_capture = capture
        if position.turn != side and position.gives_check(move):
            checks += 1
        position.push(move)
        balances.append(material(position, side))
    durable_loss = material(board, side) - max(balances[-3:])

    return dict(cp=score.score(), mate=score.mate(), material=material(position, side), durable_loss=durable_loss,
                checks=checks, captures=captures, reply_capture=reply_capture,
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


def _base_audit(request: ValidationRequest, san: str, started_iso: str) -> dict:
    return dict(
        validation_id=request.validation_id,
        time=started_iso,
        started_at=started_iso,
        fen=request.fen,
        move=san,
        tutor_best=request.tutor_best_uci,
        tutor_cp=[request.tutor_best_cp, request.tutor_user_cp],
        tutor_mates=[request.tutor_best_mate, request.tutor_user_mate],
        warning=request.warn_cp,
        investigate=request.investigate_cp,
        search_count=0,
        search_durations=[],
    )


def preliminary_check(request: ValidationRequest) -> tuple[bool, ValidationResult | None]:
    """Run the fast Tutor-only filter on the main thread.

    Returns ``(True, None)`` when deep Stockfish 19 confirmation is required.
    Returns ``(False, ValidationResult)`` when the move can be resolved immediately
    without spawning a background engine search.
    """
    started_dt = datetime.now()
    started_mono = time.monotonic()
    board = chess.Board(request.fen)
    san = board.san(board.parse_uci(request.played_uci))
    new_mate = request.tutor_user_mate < 0 and request.tutor_best_mate >= 0
    loss = request.tutor_best_cp - request.tutor_user_cp

    if not new_mate and (request.tutor_best_mate or request.tutor_user_mate or loss < request.warn_cp):
        return False, ValidationResult(
            validation_id=request.validation_id,
            session_id=request.session_id,
            move_id=request.move_id,
            stop_message=None,
            notice=None,
            decision="continue",
            status="skipped",
            audit={},
        )

    if new_mate or loss >= request.investigate_cp:
        return True, None

    completed_iso = datetime.now().isoformat()
    elapsed = round(time.monotonic() - started_mono, 3)
    message = f"Aviso: {san}. El Tutor estima una pérdida de {loss} cp."
    audit = _base_audit(request, san, started_dt.isoformat())
    audit.update(
        time=completed_iso,
        completed_at=completed_iso,
        elapsed_seconds=elapsed,
        status="completed",
        decision="warning",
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
    audit = _base_audit(request, san, started_iso)

    search_durations: list[float] = []
    decision = "warning"
    message = "Validación inconclusa. Puedes continuar."
    status = "completed"
    reason: str | None = None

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
                                elif decision == "attack":
                                    message += (
                                        "Tu rey queda bajo un ataque decisivo. Sigue los jaques de la variante "
                                        "y comprueba las salidas del rey antes de mover."
                                    )
                                elif decision == "material":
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
        decision, message = "warning", "Validación inconclusa. Puedes continuar."
    except Exception as exc:
        if is_cancelled():
            status = "cancelled"
            reason = get_cancel_reason()
            decision, message = "warning", "Validación cancelada. Puedes continuar."
        elif timed_out.is_set():
            status = "timeout"
            reason = f"Search timed out after {search_timeout:.1f}s"
            decision, message = "warning", "Validación inconclusa. Puedes continuar."
        else:
            status = "error"
            audit["error"] = str(exc)
            decision, message = "warning", "Validación inconclusa. Puedes continuar."

    completed_iso = datetime.now().isoformat()
    elapsed = round(time.monotonic() - started_mono, 3)
    audit.update(
        time=completed_iso,
        completed_at=completed_iso,
        elapsed_seconds=elapsed,
        search_count=len(search_durations),
        search_durations=search_durations,
        status=status,
        decision=decision,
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

    is_stop = status == "completed" and decision in ("material", "mate", "attack", "tactical_swing")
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
