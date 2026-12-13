"""Automated regression, concurrency, lifecycle, and Qt responsiveness tests for async SeriousBlunders."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace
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
from PySide6 import QtCore, QtWidgets

from Code.PlayAgainstEngine import SeriousBlunders
from Code.PlayAgainstEngine.SeriousBlundersAsync import (
    SeriousBlunderProgressDialog,
    SeriousBlunderWorker,
)

# Real regression FENs
BG4_FEN = "r1bq1rk1/ppp2pbp/2np1np1/4p1B1/3PP3/P1N5/1PP1NPPP/2RQKB1R b K - 1 8"
NXE4_FEN = "r1bq1rk1/2p1ppbp/p2p1np1/1p1P4/1P2PPn1/2N5/P1PBB1PP/R2QK1NR b KQ - 0 11"
# Move 16 position where Black plays 16...Bxe5 losing a bishop for a pawn (confirmed material loss)
BXE5_FEN = "r2q1rk1/pp2ppbp/2np2p1/4P3/3P4/2N2N2/PP2BPPP/R1BQ1RK1 b - - 0 16"


def _make_info(board: chess.Board, pv_sans: list[str], cp: int, mate: int | None = None, depth: int = 28):
    pos = board.copy()
    pv = []
    for san in pv_sans:
        mv = pos.parse_san(san)
        pv.append(mv)
        pos.push(mv)
    score = chess.engine.Mate(mate) if mate is not None else chess.engine.Cp(cp)
    return {"score": chess.engine.PovScore(score, board.turn), "pv": pv, "depth": depth}


def _mock_engine(analyse_side_effect, name="Stockfish 19"):
    eng = MagicMock()
    eng.id = {"name": name}
    eng.analyse.side_effect = analyse_side_effect
    return eng


def test_normal_moves_skip_deep_search():
    with tempfile.TemporaryDirectory() as tmp:
        log = Path(tmp) / "serious-blunders.jsonl"
        req = SeriousBlunders.ValidationRequest(
            fen=BG4_FEN,
            played_uci="c8g4",
            player_is_white=False,
            tutor_best_uci="c6d4",
            tutor_best_cp=150,
            tutor_best_mate=0,
            tutor_user_cp=0,
            tutor_user_mate=0,
            warn_cp=200,
            investigate_cp=300,
            log_path=log,
        )
        with patch.object(chess.engine.SimpleEngine, "popen_uci") as popen_mock:
            needs_deep, quick = SeriousBlunders.preliminary_check(req)
            assert needs_deep is False
            assert quick.stop_message is None
            assert quick.notice is None
            assert quick.status == "skipped"
            assert not popen_mock.called
            assert log.exists()
            rec = json.loads(log.read_text(encoding="utf-8").splitlines()[-1])
            assert rec["final_decision"] == "continue"
            assert rec["deep_validation_requested"] is False
            assert rec["search_count"] == 0
    print("[PASS] normal moves skip deep search and log diagnostic record")


def test_regressions_bg4_nxe4_bxe5_and_audit_schema():
    with tempfile.TemporaryDirectory() as tmp:
        log = Path(tmp) / "serious-blunders.jsonl"

        # 1. 8...Bg4 -> continues with warning
        b_bg4 = chess.Board(BG4_FEN)
        infos_bg4 = [_make_info(b_bg4, ["Nxd4", "Nxd4", "exd4"], cp=263)]
        sel_bg4 = _make_info(b_bg4, ["Bg4", "f3", "exd4", "Nxd4"], cp=13)
        eng_bg4 = _mock_engine([infos_bg4, sel_bg4])
        req_bg4 = SeriousBlunders.ValidationRequest(
            fen=BG4_FEN,
            played_uci="c8g4",
            player_is_white=False,
            tutor_best_uci="c6d4",
            tutor_best_cp=450,
            tutor_best_mate=0,
            tutor_user_cp=0,
            tutor_user_mate=0,
            warn_cp=200,
            investigate_cp=300,
            log_path=log,
            session_id="sess-1",
            move_id=15,
        )
        with patch.object(chess.engine.SimpleEngine, "popen_uci") as create:
            create.return_value.__enter__.return_value = eng_bg4
            res_bg4 = SeriousBlunders.run_deep_validation(req_bg4)
        assert res_bg4.stop_message is None
        assert res_bg4.decision == "warning"
        assert res_bg4.status == "completed"

        # 2. 11...Nxe4 -> stops with tactical_swing
        b_nxe4 = chess.Board(NXE4_FEN)
        infos_nxe4 = [_make_info(b_nxe4, ["c5", "h3", "cxb4"], cp=456)]
        sel_nxe4 = _make_info(b_nxe4, ["Nxe4", "Nxe4", "c6", "dxc6", "Qb6"], cp=-223)
        eng_nxe4 = _mock_engine([infos_nxe4, sel_nxe4])
        req_nxe4 = SeriousBlunders.ValidationRequest(
            fen=NXE4_FEN,
            played_uci="f6e4",
            player_is_white=False,
            tutor_best_uci="c7c5",
            tutor_best_cp=450,
            tutor_best_mate=0,
            tutor_user_cp=0,
            tutor_user_mate=0,
            warn_cp=200,
            investigate_cp=300,
            log_path=log,
            session_id="sess-1",
            move_id=21,
        )
        with patch.object(chess.engine.SimpleEngine, "popen_uci") as create:
            create.return_value.__enter__.return_value = eng_nxe4
            res_nxe4 = SeriousBlunders.run_deep_validation(req_nxe4)
        assert res_nxe4.stop_message is not None
        assert res_nxe4.decision == "tactical_swing"
        assert res_nxe4.status == "completed"
        assert res_nxe4.audit["played"]["reply_capture"]["move"] == "Nxe4"

        # 3. 16...Bxe5 -> stops due to confirmed material loss (no +200 -> -200 tactical_swing required)
        b_bxe5 = chess.Board(BXE5_FEN)
        assert b_bxe5.san(b_bxe5.parse_uci("g7e5")) == "Bxe5"
        infos_bxe5 = [_make_info(b_bxe5, ["dxe5", "d5", "Nd4"], cp=50)]
        sel_bxe5 = _make_info(b_bxe5, ["Bxe5", "Nxe5", "Re8", "Nxc6", "Qb6", "Nxe7+", "Rxe7"], cp=-320)
        eng_bxe5 = _mock_engine([infos_bxe5, sel_bxe5])
        req_bxe5 = SeriousBlunders.ValidationRequest(
            fen=BXE5_FEN,
            played_uci="g7e5",
            player_is_white=False,
            tutor_best_uci="d6e5",
            tutor_best_cp=350,
            tutor_best_mate=0,
            tutor_user_cp=0,
            tutor_user_mate=0,
            warn_cp=200,
            investigate_cp=300,
            log_path=log,
            session_id="sess-1",
            move_id=31,
        )
        with patch.object(chess.engine.SimpleEngine, "popen_uci") as create:
            create.return_value.__enter__.return_value = eng_bxe5
            res_bxe5 = SeriousBlunders.run_deep_validation(req_bxe5)
        assert res_bxe5.stop_message is not None
        assert res_bxe5.decision == "material", res_bxe5
        assert res_bxe5.status == "completed"

        # Verify Stockfish 19 config preserved
        eng_bxe5.configure.assert_called_once_with({"Threads": 12, "Hash": 1024})

        # Verify extended + backward-compatible JSONL audit schema
        records = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]
        assert len(records) == 3
        for rec in records:
            for key in (
                "time",
                "fen",
                "move",
                "tutor_best",
                "tutor_cp",
                "tutor_mates",
                "warning",
                "investigate",
                "engine",
                "threads",
                "hash_mib",
                "multipv",
                "seconds_per_search",
                "best",
                "played",
                "candidates",
                "decision",
                "message",
                # New extended audit fields
                "validation_id",
                "started_at",
                "completed_at",
                "elapsed_seconds",
                "search_count",
                "search_durations",
                "status",
            ):
                assert key in rec, f"Missing audit key {key}: {rec}"
            assert rec["search_count"] == 2
            assert len(rec["search_durations"]) == 2
            assert rec["status"] == "completed"
    print("[PASS] 8...Bg4, 11...Nxe4, 16...Bxe5 regressions and extended JSONL audit schema")


def test_white_and_black_symmetry():
    with tempfile.TemporaryDirectory() as tmp:
        log = Path(tmp) / "serious-blunders.jsonl"
        b_black = chess.Board(BXE5_FEN)
        b_white = b_black.mirror()

        def run_for(board, best_uci, played_uci, pv_best, pv_played):
            infos = [_make_info(board, pv_best, cp=50)]
            sel = _make_info(board, pv_played, cp=-320)
            eng = _mock_engine([infos, sel])
            req = SeriousBlunders.ValidationRequest(
                fen=board.fen(),
                played_uci=played_uci,
                player_is_white=board.turn == chess.WHITE,
                tutor_best_uci=best_uci,
                tutor_best_cp=350,
                tutor_best_mate=0,
                tutor_user_cp=0,
                tutor_user_mate=0,
                warn_cp=200,
                investigate_cp=300,
                log_path=log,
            )
            with patch.object(chess.engine.SimpleEngine, "popen_uci") as create:
                create.return_value.__enter__.return_value = eng
                return SeriousBlunders.run_deep_validation(req)

        res_black = run_for(
            b_black, "d6e5", "g7e5", ["dxe5", "d5", "Nd4"], ["Bxe5", "Nxe5", "Re8", "Nxc6", "Qb6", "Nxe7+", "Rxe7"]
        )
        res_white = run_for(
            b_white, "d3e4", "g2e4", ["dxe4", "d4", "Nd5"], ["Bxe4", "Nxe4", "Re1", "Nxc3", "Qb3", "Nxe2+", "Rxe2"]
        )
        assert res_black.decision == res_white.decision == "material"
        assert bool(res_black.stop_message) == bool(res_white.stop_message) is True
    print("[PASS] White and Black symmetry")


def test_qt_event_loop_responsive_and_progress_dialog(app: QtWidgets.QApplication):
    with tempfile.TemporaryDirectory() as tmp:
        log = Path(tmp) / "serious-blunders.jsonl"
        board = chess.Board(NXE4_FEN)
        infos = [_make_info(board, ["c5", "h3", "cxb4"], cp=456)]
        sel = _make_info(board, ["Nxe4", "Nxe4", "c6", "dxc6", "Qb6"], cp=-223)

        def slow_analyse(*args, **kwargs):
            time.sleep(0.22)
            return sel if "root_moves" in kwargs else infos

        eng = _mock_engine(slow_analyse)
        req = SeriousBlunders.ValidationRequest(
            fen=NXE4_FEN,
            played_uci="f6e4",
            player_is_white=False,
            tutor_best_uci="c7c5",
            tutor_best_cp=450,
            tutor_best_mate=0,
            tutor_user_cp=0,
            tutor_user_mate=0,
            warn_cp=200,
            investigate_cp=300,
            log_path=log,
            session_id="sess-qt",
            move_id=21,
        )

        dialog = SeriousBlunderProgressDialog()
        assert dialog.windowTitle() == "Validating potential serious blunder..."
        assert dialog.progress_bar.minimum() == 0
        assert dialog.progress_bar.maximum() == 0  # indeterminate

        stages = []
        results = []
        ticks = [0]

        loop = QtCore.QEventLoop()
        tick_timer = QtCore.QTimer()
        tick_timer.setInterval(25)
        tick_timer.timeout.connect(lambda: ticks.__setitem__(0, ticks[0] + 1))

        worker = SeriousBlunderWorker(req)
        worker.stage_changed.connect(
            lambda s: (stages.append(s), dialog.set_stage(s)),
            QtCore.Qt.ConnectionType.QueuedConnection,
        )

        def on_done(res):
            results.append(res)
            tick_timer.stop()
            dialog.close_and_cleanup()
            loop.quit()

        worker.validation_finished.connect(on_done, QtCore.Qt.ConnectionType.QueuedConnection)

        with patch.object(chess.engine.SimpleEngine, "popen_uci") as create:
            create.return_value.__enter__.return_value = eng
            dialog.show()
            tick_timer.start()
            worker.start()
            loop.exec()
            worker.wait(2000)

        assert len(results) == 1
        assert results[0].decision == "tactical_swing"
        assert ticks[0] >= 5, f"Qt event loop was blocked; only {ticks[0]} ticks"
        assert any("Starting Stockfish 19" in s for s in stages)
        assert any("MultiPV" in s for s in stages)
        assert any("Nxe4" in s for s in stages)
    print(f"[PASS] Qt event loop responsive during confirmation ({ticks[0]} main-thread ticks, {len(stages)} stages)")


def test_duplicate_guard_stale_results_and_single_commit(app: QtWidgets.QApplication):
    """Test ManagerPlayAgainstEngine async lifecycle methods directly with a lightweight harness."""
    import Code.Procesador  # noqa: F401 - matches Lucas Chess startup import order
    from Code.Base.Constantes import ST_PLAYING
    from Code.PlayAgainstEngine.ManagerPlayAgainstEngine import ManagerPlayAgainstEngine

    mgr = object.__new__(ManagerPlayAgainstEngine)
    mgr.state = ST_PLAYING
    mgr._serious_session_id = "sess-A"
    mgr._serious_validation_in_progress = False
    mgr._serious_active_validation_id = None
    mgr._serious_worker = None
    mgr._serious_progress_dialog = None
    mgr._serious_pending_context = None
    mgr._serious_committed_move_ids = set()
    mgr._serious_retiring_workers = []
    mgr.board = MagicMock()
    mgr.main_window = MagicMock()
    mgr.human_is_playing = True
    mgr.rival_is_thinking = False
    mgr.game_over_message_pww = None
    mgr.label2_calls = []
    mgr.finish_calls = []
    mgr.set_label2 = lambda msg: mgr.label2_calls.append(msg)
    mgr.disable_toolbar = MagicMock()
    mgr.enable_toolbar = MagicMock()
    mgr._finish_player_move = lambda move, si_analisis, mrm_tutor=None: (
        mgr.finish_calls.append((move, si_analisis)),
        True,
    )[1]

    # 1. Duplicate move blocked while validation is in progress
    mgr._serious_validation_in_progress = True
    assert mgr.player_has_moved_dispatcher("e2", "e4") is False

    # 2. Stale result from an older session or reset game is ignored
    mgr._serious_active_validation_id = "val-current"
    mgr._serious_pending_context = {
        "move": "MV1",
        "si_analisis": True,
        "best_from_to": ("c7", "c5"),
        "tutor_mistake_fallback": False,
    }
    stale_res = SeriousBlunders.ValidationResult(
        validation_id="val-old",
        session_id="sess-A",
        move_id=10,
        stop_message="STOP",
        notice=None,
        decision="tactical_swing",
        status="completed",
        audit={},
    )
    mgr._on_serious_validation_finished(stale_res)
    assert mgr.finish_calls == []
    assert mgr._serious_validation_in_progress is True

    # 3. Reset cancels validation and ignores subsequent completion
    fake_worker = MagicMock()
    fake_worker.isRunning.return_value = False
    mgr._serious_worker = fake_worker
    mgr._cancel_serious_validation("game_reset")
    fake_worker.request_cancel.assert_called_once_with("game_reset")
    assert mgr._serious_validation_in_progress is False
    late_res = SeriousBlunders.ValidationResult(
        validation_id="val-current",
        session_id="sess-A",
        move_id=10,
        stop_message="STOP",
        notice=None,
        decision="tactical_swing",
        status="completed",
        audit={},
    )
    mgr._on_serious_validation_finished(late_res)
    assert mgr.finish_calls == []

    # 4. Valid completion commits move AT MOST ONCE
    mgr._serious_session_id = "sess-B"
    mgr._serious_validation_in_progress = True
    mgr._serious_active_validation_id = "val-B1"
    mgr._serious_pending_context = {
        "move": "MV2",
        "si_analisis": True,
        "best_from_to": ("c7", "c5"),
        "tutor_mistake_fallback": False,
    }
    good_res = SeriousBlunders.ValidationResult(
        validation_id="val-B1",
        session_id="sess-B",
        move_id=12,
        stop_message="STOP_MSG",
        notice=None,
        decision="tactical_swing",
        status="completed",
        audit={},
    )
    mgr._on_serious_validation_finished(good_res)
    mgr._on_serious_validation_finished(good_res)  # duplicate delivery must be ignored
    assert len(mgr.finish_calls) == 1
    assert mgr.finish_calls[0] == ("MV2", True)
    mgr.board.put_arrow_scvar.assert_called_once_with([("c7", "c5")])
    print("[PASS] duplicate guard, stale result rejection, and at-most-once move commit")


def test_engine_failure_timeout_and_subprocess_reaping():
    with tempfile.TemporaryDirectory() as tmp:
        log = Path(tmp) / "serious-blunders.jsonl"

        # 1. Engine startup error -> graceful inconclusive continuation + audit error field
        req_err = SeriousBlunders.ValidationRequest(
            fen=NXE4_FEN,
            played_uci="f6e4",
            player_is_white=False,
            tutor_best_uci="c7c5",
            tutor_best_cp=450,
            tutor_best_mate=0,
            tutor_user_cp=0,
            tutor_user_mate=0,
            warn_cp=200,
            investigate_cp=300,
            log_path=log,
        )
        with patch.object(chess.engine.SimpleEngine, "popen_uci", side_effect=RuntimeError("boom")):
            res_err = SeriousBlunders.run_deep_validation(req_err)
        assert res_err.stop_message is None
        assert res_err.status == "error"
        assert "boom" in res_err.audit.get("error", "")

        # 2. Search timeout -> terminates engine, does not freeze, logs timeout + reason
        hung_eng = MagicMock()
        hung_eng.id = {"name": "Stockfish 19"}

        def hung_analyse(*args, **kwargs):
            time.sleep(0.35)
            return []

        hung_eng.analyse.side_effect = hung_analyse
        req_to = SeriousBlunders.ValidationRequest(
            fen=NXE4_FEN,
            played_uci="f6e4",
            player_is_white=False,
            tutor_best_uci="c7c5",
            tutor_best_cp=450,
            tutor_best_mate=0,
            tutor_user_cp=0,
            tutor_user_mate=0,
            warn_cp=200,
            investigate_cp=300,
            log_path=log,
            seconds_per_search=0.05,
            search_timeout=0.08,
        )
        with patch.object(chess.engine.SimpleEngine, "popen_uci") as create:
            create.return_value.__enter__.return_value = hung_eng
            res_to = SeriousBlunders.run_deep_validation(req_to)
        assert res_to.stop_message is None
        assert res_to.status == "timeout"
        assert "timed out" in res_to.audit.get("reason", "").lower()

        # 3. Real subprocess reaping via terminate_engine()
        proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
        assert proc.poll() is None
        fake_engine = SimpleNamespace(
            transport=SimpleNamespace(_proc=proc, terminate=proc.terminate),
            close=lambda: None,
        )
        SeriousBlunders.terminate_engine(fake_engine)
        assert proc.poll() is not None, "Subprocess was not terminated and reaped!"
    print("[PASS] engine failure, timeout recovery, and subprocess termination/reaping")


if __name__ == "__main__":
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    test_normal_moves_skip_deep_search()
    test_regressions_bg4_nxe4_bxe5_and_audit_schema()
    test_white_and_black_symmetry()
    test_qt_event_loop_responsive_and_progress_dialog(app)
    test_duplicate_guard_stale_results_and_single_commit(app)
    test_engine_failure_timeout_and_subprocess_reaping()
    print("ALL ASYNC SERIOUS BLUNDERS TESTS PASSED")
