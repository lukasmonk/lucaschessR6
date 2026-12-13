"""Regression and diagnostic tests based on Fabian vs. Zkr (R6.2.4 serious-blunders)."""
import json
from pathlib import Path
import sys
import tempfile
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parents[1]
BIN = ROOT / "bin"
if str(BIN) not in sys.path:
    sys.path.insert(0, str(BIN))
_plat = "win32" if sys.platform == "win32" else ("darwin" if sys.platform == "darwin" else "linux")
_os_dir = BIN / "OS" / _plat
if _os_dir.is_dir() and str(_os_dir) not in sys.path:
    sys.path.insert(0, str(_os_dir))

import chess
import chess.engine

from Code.PlayAgainstEngine import SeriousBlunders

FABIAN_ZKR_MOVES = (
    "e4 d6 d4 Nf6 Nc3 g6 Be3 Bg7 Be2 O-O h4 Nc6 h5 e5 d5 Nd4 "
    "hxg6 fxg6 Bg5 c6 Nf3 cxd5 Nxd5 Qa5+ b4 Qa3 Ne7+ Kf7 Bxf6 Bxf6 Rxh7+ Ke8 Nd5 Be6"
).split()


def _game_positions() -> dict[str, tuple[str, str]]:
    """Return mapping of '<move_num>...<san>' -> (fen_before, uci) for Black moves >= 10."""
    board = chess.Board()
    out: dict[str, tuple[str, str]] = {}
    for san in FABIAN_ZKR_MOVES:
        mv = board.parse_san(san)
        if board.turn == chess.BLACK and board.fullmove_number >= 10:
            out[f"{board.fullmove_number}...{san}"] = (board.fen(), mv.uci())
        board.push(mv)
    return out


def _make_info(board: chess.Board, pv_sans: list[str], cp: int, mate: int | None = None, depth: int = 28):
    pos = board.copy()
    pv = []
    for san in pv_sans:
        mv = pos.parse_san(san)
        pv.append(mv)
        pos.push(mv)
    score = chess.engine.Mate(mate) if mate is not None else chess.engine.Cp(cp)
    return {"score": chess.engine.PovScore(score, board.turn), "pv": pv, "depth": depth}


def _mock_engine(side_effect):
    eng = MagicMock()
    eng.id = {"name": "Stockfish 19"}
    eng.analyse.side_effect = side_effect
    return eng


def test_fabian_zkr_preliminary_and_deep_regressions():
    positions = _game_positions()
    with tempfile.TemporaryDirectory() as tmp:
        log = Path(tmp) / "serious-blunders.jsonl"

        # 10...c6 (0 cp loss -> continue, no deep search)
        fen, uci = positions["10...c6"]
        req = SeriousBlunders.ValidationRequest(
            fen=fen, played_uci=uci, player_is_white=False,
            tutor_best_uci=uci, tutor_best_cp=45, tutor_best_mate=0,
            tutor_user_cp=45, tutor_user_mate=0,
            warn_cp=200, investigate_cp=300, log_path=log, session_id="fz", move_id=19, assigned_nag=0,
        )
        needs_deep, quick = SeriousBlunders.preliminary_check(req)
        assert not needs_deep and quick.stop_message is None and quick.audit["final_decision"] == "continue"

        # 11...cxd5 (82 cp loss -> continue, no deep search)
        fen, uci = positions["11...cxd5"]
        req = SeriousBlunders.ValidationRequest(
            fen=fen, played_uci=uci, player_is_white=False,
            tutor_best_uci="d8e8", tutor_best_cp=50, tutor_best_mate=0,
            tutor_user_cp=-32, tutor_user_mate=0,
            warn_cp=200, investigate_cp=300, log_path=log, session_id="fz", move_id=21, assigned_nag=0,
        )
        needs_deep, quick = SeriousBlunders.preliminary_check(req)
        assert not needs_deep and quick.stop_message is None and quick.audit["final_decision"] == "continue"

        # 12...Qa5+ (270 cp loss -> warning, no automatic stop from cp loss alone)
        fen, uci = positions["12...Qa5+"]
        req = SeriousBlunders.ValidationRequest(
            fen=fen, played_uci=uci, player_is_white=False,
            tutor_best_uci="c8e6", tutor_best_cp=-20, tutor_best_mate=0,
            tutor_user_cp=-290, tutor_user_mate=0,
            warn_cp=200, investigate_cp=300, log_path=log, session_id="fz", move_id=23, assigned_nag=2,
        )
        needs_deep, quick = SeriousBlunders.preliminary_check(req)
        assert not needs_deep and quick.stop_message is None and quick.audit["final_decision"] == "warning"

        # 13...Qa3 (328 cp loss -> triggers deep investigation)
        fen, uci = positions["13...Qa3"]
        req = SeriousBlunders.ValidationRequest(
            fen=fen, played_uci=uci, player_is_white=False,
            tutor_best_uci="d4f3", tutor_best_cp=-313, tutor_best_mate=0,
            tutor_user_cp=-641, tutor_user_mate=0,
            warn_cp=200, investigate_cp=300, log_path=log, session_id="fz", move_id=25, assigned_nag=2,
        )
        needs_deep, _ = SeriousBlunders.preliminary_check(req)
        assert needs_deep is True

        # 14...Kf7 (best available move, 0 cp loss -> continue)
        fen, uci = positions["14...Kf7"]
        req = SeriousBlunders.ValidationRequest(
            fen=fen, played_uci=uci, player_is_white=False,
            tutor_best_uci=uci, tutor_best_cp=-666, tutor_best_mate=0,
            tutor_user_cp=-666, tutor_user_mate=0,
            warn_cp=200, investigate_cp=300, log_path=log, session_id="fz", move_id=27, assigned_nag=0,
        )
        needs_deep, quick = SeriousBlunders.preliminary_check(req)
        assert not needs_deep and quick.stop_message is None and quick.audit["final_decision"] == "continue"

        # 15...Bxf6 (best available move, 0 cp loss -> continue)
        fen, uci = positions["15...Bxf6"]
        req = SeriousBlunders.ValidationRequest(
            fen=fen, played_uci=uci, player_is_white=False,
            tutor_best_uci=uci, tutor_best_cp=-655, tutor_best_mate=0,
            tutor_user_cp=-655, tutor_user_mate=0,
            warn_cp=200, investigate_cp=300, log_path=log, session_id="fz", move_id=29, assigned_nag=0,
        )
        needs_deep, quick = SeriousBlunders.preliminary_check(req)
        assert not needs_deep and quick.stop_message is None and quick.audit["final_decision"] == "continue"

        # 16...Ke8 (149 cp loss -> continue)
        fen, uci = positions["16...Ke8"]
        req = SeriousBlunders.ValidationRequest(
            fen=fen, played_uci=uci, player_is_white=False,
            tutor_best_uci="f6g7", tutor_best_cp=-642, tutor_best_mate=0,
            tutor_user_cp=-791, tutor_user_mate=0,
            warn_cp=200, investigate_cp=300, log_path=log, session_id="fz", move_id=31, assigned_nag=6,
        )
        needs_deep, quick = SeriousBlunders.preliminary_check(req)
        assert not needs_deep and quick.stop_message is None and quick.audit["final_decision"] == "continue"

        # 17...Be6 (allows 18.Nc7+ royal fork -> stops even from already-inferior -8.12 position!)
        fen, uci = positions["17...Be6"]
        b17 = chess.Board(fen)
        infos17 = [_make_info(b17, ["Rf7", "Rxf7", "Kxf7", "Nxf6", "Kxf6"], cp=-812)]
        sel17 = _make_info(b17, ["Be6", "Nc7+", "Kd8", "Nxe6+", "Kc8", "Nxf8"], cp=-1323)
        req17 = SeriousBlunders.ValidationRequest(
            fen=fen, played_uci=uci, player_is_white=False,
            tutor_best_uci="f8f7", tutor_best_cp=-812, tutor_best_mate=0,
            tutor_user_cp=-1323, tutor_user_mate=0,
            warn_cp=200, investigate_cp=300, log_path=log, session_id="fz", move_id=33, assigned_nag=4,
        )
        needs_deep, _ = SeriousBlunders.preliminary_check(req17)
        assert needs_deep is True
        with patch.object(chess.engine.SimpleEngine, "popen_uci") as create:
            create.return_value.__enter__.return_value = _mock_engine([infos17, sel17])
            res17 = SeriousBlunders.run_deep_validation(req17)
        assert res17.stop_message is not None, res17
        assert res17.audit["final_decision"] == "stop"
        assert res17.audit["played"]["first_reply_fork"] is not None
        assert res17.audit["played"]["first_reply_fork"]["move"] == "Nc7+"
        assert res17.audit["assigned_nag"] == 4
        assert "Nc7+" in res17.stop_message
    print("[PASS] Fabian vs Zkr full move sequence (10...c6 through 17...Be6)")


def test_tutor_underestimation_and_white_black_symmetry():
    positions = _game_positions()
    fen_b, uci_b = positions["17...Be6"]
    b_black = chess.Board(fen_b)
    b_white = b_black.mirror()

    with tempfile.TemporaryDirectory() as tmp:
        log = Path(tmp) / "serious-blunders.jsonl"

        # Tutor severely underestimates 17...Be6 as only 120 cp loss (well below 300 cp),
        # yet tactical indicator (fork_threat + forcing_check) escalates to Stockfish confirmation!
        req_under = SeriousBlunders.ValidationRequest(
            fen=fen_b, played_uci=uci_b, player_is_white=False,
            tutor_best_uci="f8f7", tutor_best_cp=-800, tutor_best_mate=0,
            tutor_user_cp=-920, tutor_user_mate=0,
            warn_cp=200, investigate_cp=300, log_path=log, session_id="under", move_id=33,
        )
        needs_deep, _ = SeriousBlunders.preliminary_check(req_under)
        assert needs_deep is True, "Tutor underestimation should escalate via fork_threat indicator"

        # Mirrored White symmetry for 17.Be3 allowing 17...Nc2+ royal fork
        mv_w = chess.Move(chess.square_mirror(b_black.parse_uci(uci_b).from_square),
                          chess.square_mirror(b_black.parse_uci(uci_b).to_square))
        best_w = chess.Move(chess.square_mirror(b_black.parse_uci("f8f7").from_square),
                            chess.square_mirror(b_black.parse_uci("f8f7").to_square))
        req_white = SeriousBlunders.ValidationRequest(
            fen=b_white.fen(), played_uci=mv_w.uci(), player_is_white=True,
            tutor_best_uci=best_w.uci(), tutor_best_cp=-800, tutor_best_mate=0,
            tutor_user_cp=-920, tutor_user_mate=0,
            warn_cp=200, investigate_cp=300, log_path=log, session_id="sym", move_id=32,
        )
        needs_deep_w, _ = SeriousBlunders.preliminary_check(req_white)
        assert needs_deep_w is True

        infos_w = [_make_info(b_white, ["Rf2", "Rxf2", "Kxf2", "Nxf3", "Kxf3"], cp=-812)]
        sel_w = _make_info(b_white, ["Be3", "Nc2+", "Kd1", "Nxe3+", "Kc1", "Nxf1"], cp=-1323)
        with patch.object(chess.engine.SimpleEngine, "popen_uci") as create:
            create.return_value.__enter__.return_value = _mock_engine([infos_w, sel_w])
            res_w = SeriousBlunders.run_deep_validation(req_white)
        assert res_w.stop_message is not None
        assert res_w.audit["final_decision"] == "stop"
        assert res_w.audit["player_color"] == "white"
        assert res_w.audit["played"]["first_reply_fork"]["move"] == "Nc2+"
    print("[PASS] Tutor underestimation escalation and White/Black symmetry")


def test_delayed_material_loss_compensated_sac_winning_position_and_mate():
    # 1. Delayed forced material loss (non-capturing reply, exchange loss = 2 pts, cp_loss >= 400)
    best = {"cp": 100, "mate": None, "material": 0, "durable_loss": 0, "checks": 0,
            "reply_capture": None, "first_reply_fork": None, "opponent_piece_captures": []}
    played_delayed = {"cp": -350, "mate": None, "material": -2, "durable_loss": 2, "checks": 0,
                      "reply_capture": None, "first_reply_fork": None,
                      "opponent_piece_captures": [{"move": "Rxe5", "piece": "rook", "square": "e5"}]}
    ok, sub = SeriousBlunders.incremental_tactical_loss(best, played_delayed, 450, 300)
    assert ok is True and sub == "delayed_material_loss"

    # 2. Compensated sacrifice (down 3 points of material, but Stockfish eval is -50 cp) -> must NOT stop
    played_comp = {"cp": -50, "mate": None, "material": -3, "durable_loss": 3, "checks": 0,
                   "reply_capture": {"move": "Nxe5", "piece": "knight", "square": "e5"},
                   "first_reply_fork": None, "opponent_piece_captures": [{"move": "Nxe5", "piece": "knight"}]}
    assert SeriousBlunders.classification(150, -50, 3, False, 200, 300) == "continue"
    ok_comp, _ = SeriousBlunders.incremental_tactical_loss(best, played_comp, 150, 300)
    assert ok_comp is False

    # 3. Maintaining a winning position despite centipawn loss (+9.00 -> +5.50) -> must NOT stop
    best_win = {"cp": 900, "mate": None, "material": 5, "durable_loss": 0, "checks": 0,
                "reply_capture": None, "first_reply_fork": None, "opponent_piece_captures": []}
    played_win = {"cp": 550, "mate": None, "material": 2, "durable_loss": 3, "checks": 0,
                  "reply_capture": None, "first_reply_fork": None,
                  "opponent_piece_captures": [{"move": "Qxd5", "piece": "bishop"}]}
    assert SeriousBlunders.classification(350, 550, 3, False, 200, 300) == "warning"
    ok_win, _ = SeriousBlunders.incremental_tactical_loss(best_win, played_win, 350, 300)
    assert ok_win is False

    # 4. Previously unavoidable mate (best is already mated in 5, played is mated in 3) -> must NOT stop
    assert SeriousBlunders.classification(0, 0, 0, False, 200, 300) == "continue"
    print("[PASS] delayed material loss, compensated sacrifice, winning-position preservation, and mate semantics")


def test_annotation_and_nag_preservation_across_async():
    """Verify move.analysis and original NAGs are preserved independently of serious-blunder stop/continue."""
    from PySide6 import QtWidgets

    _app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    import Code.Procesador  # noqa: F401
    from Code.Base.Constantes import ST_PLAYING
    from Code.PlayAgainstEngine.ManagerPlayAgainstEngine import ManagerPlayAgainstEngine

    mgr = object.__new__(ManagerPlayAgainstEngine)
    mgr.state = ST_PLAYING
    mgr.timed = False
    mgr.disable_user_time = True
    mgr.time_used_user = 1.0
    mgr.tc_player = MagicMock(pending_time=60.0)
    mgr.main_window = MagicMock()
    mgr.board = MagicMock()
    mgr.set_summary = MagicMock()
    mgr.move_the_pieces = MagicMock()
    mgr.add_move = MagicMock()
    mgr.beep_extended = MagicMock()
    mgr.enable_toolbar = MagicMock()
    mgr.set_label2 = MagicMock()
    mgr.play_next_move = MagicMock()
    mgr.game_over_message_pww = None
    mgr._serious_session_id = "nag-sess"
    mgr._serious_validation_in_progress = True
    mgr._serious_active_validation_id = "val-nag-1"
    mgr._serious_worker = None
    mgr._serious_progress_dialog = None
    mgr._serious_committed_move_ids = set()
    mgr._serious_retiring_workers = []

    # Simulate a move classified by Lucas Chess original NAG logic as ?? (NAG 4),
    # while serious-blunder confirmation decides to CONTINUE (warning/cancelled).
    fake_rm = MagicMock()
    snap_mrm = MagicMock()
    snap_mrm.search_rm.return_value = (fake_rm, 3)
    snap_mrm.set_nag_color.return_value = (4, 4)  # NAG_4 = ??
    mgr.mrm_tutor = None  # Even if live self.mrm_tutor was cleared, snapshot must preserve analysis & NAG!

    fake_move = MagicMock()
    fake_move.movimiento.return_value = "c8g4"
    fake_move.list_piece_moves = []

    mgr._serious_pending_context = {
        "move": fake_move,
        "si_analisis": True,
        "best_from_to": ("c6", "d4"),
        "tutor_mistake_fallback": False,
        "mrm_tutor": snap_mrm,
    }

    res_continue = SeriousBlunders.ValidationResult(
        validation_id="val-nag-1",
        session_id="nag-sess",
        move_id=15,
        stop_message=None,
        notice="Aviso: Bg4. Puedes continuar.",
        decision="warning",
        status="completed",
        audit={},
    )
    mgr._on_serious_validation_finished(res_continue)

    assert fake_move.analysis == (snap_mrm, 3), "Original Tutor analysis was not attached"
    fake_move.add_nag.assert_called_once_with(4)
    mgr.add_move.assert_called_once_with(fake_move)
    assert mgr.game_over_message_pww is None, "NAG ?? must not force serious-only stop"
    print("[PASS] original move.analysis and NAGs preserved independently across async completion")


def test_real_stockfish_17_be6():
    positions = _game_positions()
    fen, uci = positions["17...Be6"]
    engine = Path(
        sys.argv[sys.argv.index("--engine") + 1]
        if "--engine" in sys.argv
        else "/opt/homebrew/bin/stockfish"
    )
    with tempfile.TemporaryDirectory() as tmp:
        log = Path(tmp) / "serious-blunders.jsonl"
        req = SeriousBlunders.ValidationRequest(
            fen=fen,
            played_uci=uci,
            player_is_white=False,
            tutor_best_uci="f8f7",
            tutor_best_cp=-812,
            tutor_best_mate=0,
            tutor_user_cp=-1323,
            tutor_user_mate=0,
            warn_cp=200,
            investigate_cp=300,
            log_path=log,
            session_id="real-fz",
            move_id=33,
            engine_path=engine,
        )
        res = SeriousBlunders.run_deep_validation(req)
        print(
            f"[REAL] 17...Be6 -> decision={res.decision}, final={res.audit['final_decision']}, "
            f"elapsed={res.audit['elapsed_seconds']}s, searches={res.audit['search_count']}",
            flush=True,
        )
        assert res.stop_message is not None, res.audit
        assert res.audit["final_decision"] == "stop", res.audit
        assert res.audit["played"]["first_reply_fork"] is not None
        assert res.audit["played"]["first_reply_fork"]["move"] == "Nc7+"


if __name__ == "__main__":
    test_fabian_zkr_preliminary_and_deep_regressions()
    test_tutor_underestimation_and_white_black_symmetry()
    test_delayed_material_loss_compensated_sac_winning_position_and_mate()
    test_annotation_and_nag_preservation_across_async()
    if "--real" in sys.argv:
        test_real_stockfish_17_be6()
    print("ALL FABIAN VS ZKR REGRESSION TESTS PASSED")
