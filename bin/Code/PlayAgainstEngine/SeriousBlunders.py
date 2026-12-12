"""Conservative, per-move training decision. Scores use the mover's perspective."""
import json
from datetime import datetime
from pathlib import Path

import chess
import chess.engine

VALUES = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9}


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
        balances.append(material(position,side))
    durable_loss = material(board,side)-max(balances[-3:])

    return dict(cp=score.score(), mate=score.mate(), material=material(position, side), durable_loss=durable_loss, checks=checks,
                captures=captures, reply_capture=reply_capture,
                move=board.san(line[0]), line=board.variation_san(line), depth=info["depth"])


def _default_engine_path():
    import shutil
    import sys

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


def assess(fen, played, best, user, warn, investigate, log_path, engine_path=None):
    import subprocess
    board = chess.Board(fen)
    san = board.san(board.parse_uci(played))
    new_mate = user.mate < 0 and best.mate >= 0
    loss = best.puntos - user.puntos
    if not new_mate and (best.mate or user.mate or loss < warn):
        return None, None
    audit = dict(time=datetime.now().isoformat(), fen=fen, move=san, tutor_best=best.movimiento(),
                 tutor_cp=[best.puntos,user.puntos], tutor_mates=[best.mate,user.mate],
                 warning=warn, investigate=investigate)
    decision = "warning"
    message = f"Aviso: {san}. El Tutor estima una pérdida de {loss} cp."
    try:
        if new_mate or loss >= investigate:
            exe = _default_engine_path()
            popen_kwargs = {}
            if hasattr(subprocess, "CREATE_NO_WINDOW"):
                popen_kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
            with chess.engine.SimpleEngine.popen_uci(str(engine_path or exe), **popen_kwargs) as engine:
                if engine.id.get("name") != "Stockfish 19":
                    raise ValueError(str(engine.id))
                engine.configure({"Threads":12,"Hash":1024})
                limit = chess.engine.Limit(time=30)
                infos = engine.analyse(board, limit, multipv=3)
                selected = next((i for i in infos if i["pv"][0].uci()==played), None)
                if selected is None:
                    selected = engine.analyse(board, limit, root_moves=[board.parse_uci(played)])
                a,b = outcome(board, infos[0]),outcome(board, selected)
            audit.update(engine="Stockfish 19",threads=12,hash_mib=1024,multipv=3,seconds_per_search=30, best=a,played=b, candidates=[outcome(board,i) for i in infos])
            forced = b["mate"] is not None and b["mate"] < 0 and (a["mate"] is None or a["mate"] > 0)
            cp_loss = None if a["cp"] is None or b["cp"] is None else max(0,a["cp"]-b["cp"])
            decision = classification(cp_loss or 0,b["cp"] or 0,min(b["durable_loss"],a["material"]-b["material"]),forced,warn,investigate)
            if decision=="warning" and cp_loss is not None and cp_loss>=investigate and b["cp"]<=-450 and a["cp"]>=-100 and b["checks"]>=2:
                decision="attack"
            if tactical_swing(a, b, cp_loss):
                decision = "tactical_swing"
            def fmt(v):
                return f'M{v["mate"]:+}' if v["mate"] is not None else f'{v["cp"]/100:+.2f}'
            message = (f'{san}. Mejor alternativa: {a["move"]}. Desde tu perspectiva: '
                       f'{fmt(a)} → {fmt(b)}. Pérdida: {str(cp_loss)+" cp" if cp_loss is not None else "mate, sin equivalencia en cp"}. '
                       f'Continuación: {b["line"]}. ')
            if decision=="mate":
                message += "Permitiste un mate evitable. Revisa los jaques del rival y las casillas de escape de tu rey."
            elif decision == "tactical_swing":
                reply = b["reply_capture"]
                names = {"knight": "caballo", "bishop": "alfil", "rook": "torre", "queen": "dama"}
                piece = names[reply["piece"]]
                message += (f'Vuelco táctico confirmado. {reply["move"]} captura tu {piece} '
                            f'en {reply["square"]}. La variante muestra cómo el rival aprovecha el cambio. '
                            'Antes de mover, calcula todas las capturas y recapturas de ambos lados '
                            'y comprueba qué pieza pierde un defensor.')
            elif decision=="attack":
                message += "Tu rey queda bajo un ataque decisivo. Sigue los jaques de la variante y comprueba las salidas del rey antes de mover."
            elif decision=="material":
                message += "La continuación rival obtiene material decisivo y te deja inferior. Revisa capturas y recapturas hasta que termine el intercambio."
            else:
                message += "Puedes continuar."
    except Exception as exc:
        audit["error"]=str(exc)
        decision,message="warning","Validación inconclusa. Puedes continuar."
    audit.update(decision=decision,message=message)
    try:
        with open(log_path,"a",encoding="utf-8") as stream:
            stream.write(json.dumps(audit,ensure_ascii=False)+"\n")
    except OSError:
        return None,"No se pudo registrar la decisión. Puedes continuar."
    return (message,None) if decision in ("material","mate","attack","tactical_swing") else (None,message)
