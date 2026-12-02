"""Test real Tkinter handlers with hidden windows and mocked file dialogs."""

import json
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from sprint4.game import AutomatedGame, create_game
from sprint4.recording import GameRecording
from sprint4.solitaire_gui import SolitaireApp


class GuiTests(unittest.TestCase):
    def setUp(self):
        self.root = tk.Tk()
        self.root.withdraw()
        self.app = SolitaireApp(self.root)
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.path = Path(self.folder.name) / "game.txt"
        # Test one tick at a time without waiting for real wall-clock timers.
        self.after = patch.object(self.root, "after", return_value="test-timer").start()
        self.cancel = patch.object(self.root, "after_cancel").start()
        self.addCleanup(patch.stopall)

    def tearDown(self):
        self.root.destroy()

    def test_default_controls_show_manual_english_game(self):
        self.assertEqual(self.app.type_var.get(), "English")
        self.assertEqual(self.app.mode_var.get(), "Manual")
        self.assertEqual(self.app.game.get_peg_count(), 32)
        self.assertEqual(str(self.app.auto_button["state"]), "disabled")

    def test_selected_size_type_and_mode_apply_on_new_game(self):
        self.app.size_var.set("5")
        self.app.type_var.set("Hexagon")
        self.app.mode_var.set("Automated")
        self.assertEqual(self.app.game.MODE, "Manual")
        self.app.new_game_button.invoke()
        self.assertIsInstance(self.app.game, AutomatedGame)
        self.assertEqual((self.app.game.get_size(), self.app.game.get_board_type()), (5, "Hexagon"))
        self.assertEqual(self.app.game.get_move_count(), 0)
        self.assertEqual(str(self.app.random_button["state"]), "disabled")

    def test_invalid_settings_preserve_current_game(self):
        before = self.app.game
        self.app.size_var.set("6")
        self.assertFalse(self.app.start_new_game())
        self.assertIs(self.app.game, before)
        self.assertIn("Invalid settings", self.app.status_var.get())

    def test_manual_canvas_clicks_make_one_jump(self):
        self.app.draw_board()
        for position in ((1, 3), (3, 3)):
            x, y = self.app.board_view.get_center(position)
            self.app.on_canvas_click(SimpleNamespace(x=x, y=y))
        self.assertEqual((self.app.game.get_peg_count(), self.app.game.get_move_count()), (31, 1))

    def test_board_view_handles_clicks_after_board_changes(self):
        boards = [("English", 20), ("Hexagon", 18), ("Diamond", 12)]
        for board_type, initial_count in boards:
            with self.subTest(board=board_type):
                self.app.size_var.set("5")
                self.app.type_var.set(board_type)
                self.app.start_new_game()
                for position in ((0, 2), (2, 2)):
                    x, y = self.app.board_view.get_center(position)
                    self.app.on_canvas_click(SimpleNamespace(x=x, y=y))
                self.assertEqual(self.app.game.get_peg_count(), initial_count - 1)
                self.assertEqual(self.app.game.get_move_count(), 1)

    def test_canvas_click_outside_board_keeps_game_unchanged(self):
        self.app.draw_board()
        before = self.app.game.get_pegs()
        self.app.on_canvas_click(SimpleNamespace(x=0, y=0))
        self.assertEqual(self.app.game.get_pegs(), before)
        self.assertEqual(self.app.game.get_move_count(), 0)
        self.assertIsNone(self.app.selected)
        self.assertIn("Click inside a hole", self.app.status_var.get())

    def test_invalid_manual_move_shows_error_without_changes(self):
        before = self.app.game.get_pegs()
        self.app.select_hole((0, 2))
        self.app.select_hole((3, 3))
        self.assertEqual(self.app.game.get_pegs(), before)
        self.assertEqual(self.app.game.get_move_count(), 0)
        self.assertIn("Invalid move", self.app.status_var.get())

    def test_manual_game_over_displays_result_and_rating(self):
        cases = [([(3, 1), (3, 2)], "You won!", "Outstanding"),
                 ([(3, 1), (3, 2), (0, 2)], "Game over", "Very Good")]
        for positions, message, rating in cases:
            with self.subTest(result=message):
                self.app.start_new_game()
                self.app.game.restore_position(positions)
                self.app.select_hole((3, 1))
                self.app.select_hole((3, 3))
                self.assertTrue(self.app.game.is_game_over())
                self.assertIn(message, self.app.status_var.get())
                self.assertIn(rating, self.app.status_var.get())
                self.assertEqual(str(self.app.random_button["state"]), "disabled")

    def test_automated_mode_blocks_manual_clicks(self):
        self.app.mode_var.set("Automated")
        self.app.start_new_game()
        before = self.app.game.get_pegs()
        self.app.select_hole((1, 3))
        self.app.select_hole((3, 3))
        self.assertEqual(self.app.game.get_pegs(), before)
        self.assertEqual(self.app.game.get_move_count(), 0)

    def test_autoplay_stops_at_game_over(self):
        self.app.mode_var.set("Automated")
        self.app.size_var.set("5")
        self.app.start_new_game()
        self.app.toggle_autoplay()
        for _ in range(21):
            if not self.app.timer.is_running():
                break
            scheduled_tick = self.after.call_args.args[1]
            scheduled_tick()
        self.assertTrue(self.app.game.is_game_over())
        self.assertFalse(self.app.timer.is_running())
        self.assertIn("Rating:", self.app.status_var.get())

    def test_pause_and_new_game_cancel_pending_tick(self):
        self.app.mode_var.set("Automated")
        self.app.start_new_game()
        self.app.toggle_autoplay()
        self.app.toggle_autoplay()
        self.assertFalse(self.app.timer.is_running())
        self.cancel.assert_called_with("test-timer")
        self.app.toggle_autoplay()
        self.app.start_new_game()
        self.assertFalse(self.app.timer.is_running())
        self.assertEqual(self.app.game.get_move_count(), 0)

    def test_hint_does_not_make_a_move(self):
        before = self.app.game.get_pegs()
        self.app.hint_button.invoke()
        self.assertIn("Hint: click row", self.app.status_var.get())
        self.assertEqual(self.app.game.get_pegs(), before)
        self.assertEqual(self.app.game.get_move_count(), 0)

    def test_randomize_clears_selection_and_keeps_counts(self):
        self.app.select_hole((1, 3))
        self.assertTrue(self.app.randomize_board())
        self.assertIsNone(self.app.selected)
        self.assertEqual((self.app.game.get_peg_count(), self.app.game.get_move_count()), (32, 0))

    def test_recording_saves_only_successful_actions(self):
        with patch("sprint4.solitaire_gui.filedialog.asksaveasfilename", return_value=str(self.path)):
            self.app.record_var.set(True)
            self.app.change_recording()
        self.app.select_hole((0, 2))
        self.app.select_hole((3, 3))
        self.assertEqual(json.loads(self.path.read_text())["events"], [])
        self.app.selected = None
        self.app.select_hole((1, 3))
        self.app.select_hole((3, 3))
        self.app.randomize_board()
        events = json.loads(self.path.read_text())["events"]
        self.assertEqual([event["action"] for event in events], ["move", "randomize"])

    def test_cancel_recording_dialog_keeps_recording_off(self):
        with patch("sprint4.solitaire_gui.filedialog.asksaveasfilename", return_value=""):
            self.app.record_var.set(True)
            self.app.change_recording()
        self.assertFalse(self.app.record_var.get())
        self.assertIsNone(self.app.recording)

    def test_replay_displays_saved_final_position(self):
        recording = GameRecording(self.app.game)
        self.app.game.move((1, 3), (3, 3))
        recording.record_move((1, 3), (3, 3))
        recording.save(self.path)
        expected = self.app.game.get_pegs()
        with patch("sprint4.solitaire_gui.filedialog.askopenfilename", return_value=str(self.path)):
            self.assertTrue(self.app.open_replay())
        self.assertEqual(self.app.game.get_move_count(), 0)
        scheduled_tick = self.after.call_args.args[1]
        scheduled_tick()
        self.assertFalse(self.app.timer.is_running())
        self.assertEqual(self.app.game.get_pegs(), expected)
        self.assertIn("Replay finished", self.app.status_var.get())
        self.assertEqual(str(self.app.record_check["state"]), "disabled")

    def test_bad_replay_file_does_not_replace_game(self):
        before = self.app.game
        self.path.write_text("not a recording", encoding="utf-8")
        with patch("sprint4.solitaire_gui.filedialog.askopenfilename", return_value=str(self.path)):
            self.assertFalse(self.app.open_replay())
        self.assertIs(self.app.game, before)
        self.assertIn("Could not open recording", self.app.status_var.get())

    def test_recording_save_error_keeps_game_playable(self):
        self.app.recording = GameRecording(self.app.game)
        self.app.recording_path = str(self.path / "missing.json")
        self.app.record_var.set(True)
        self.app.select_hole((1, 3))
        self.app.select_hole((3, 3))
        self.assertEqual(self.app.game.get_move_count(), 1)
        self.assertIn("could not be saved", self.app.status_var.get())
        self.assertFalse(self.app.record_var.get())

    def test_game_over_keeps_recording_error_with_different_wording(self):
        self.app.game.restore_position([(3, 1), (3, 2)])
        with patch.object(self.app, "_save_recording", return_value="Recording failed."):
            self.app.select_hole((3, 1))
            self.app.select_hole((3, 3))
        self.assertTrue(self.app.game.is_game_over())
        self.assertIn("You won!", self.app.status_var.get())
        self.assertIn("Recording failed.", self.app.status_var.get())

    def _check_complete_recording_and_replay(self, mode, use_randomize=False):
        game = create_game(5, "English", mode, seed=4)
        self.app.size_var.set("5")
        self.app.mode_var.set(mode)
        with patch("sprint4.solitaire_gui.create_game", return_value=game):
            self.assertTrue(self.app.start_new_game())
        with patch("sprint4.solitaire_gui.filedialog.asksaveasfilename", return_value=str(self.path)):
            self.app.record_var.set(True)
            self.app.change_recording()
        expected = [(game.get_pegs(), game.get_move_count())]

        if mode == "Automated":
            self.app.toggle_autoplay()
            while self.app.timer.is_running():
                scheduled_tick = self.after.call_args.args[1]
                scheduled_tick()
                expected.append((game.get_pegs(), game.get_move_count()))
        else:
            while not game.is_game_over():
                start, end = game.legal_moves()[0]
                self.app.select_hole(start)
                self.app.select_hole(end)
                expected.append((game.get_pegs(), game.get_move_count()))
                if use_randomize and game.get_move_count() % 2 == 0 and not game.is_game_over():
                    self.assertTrue(self.app.randomize_board())
                    expected.append((game.get_pegs(), game.get_move_count()))

        self.assertTrue(game.is_game_over())
        self.assertFalse(self.app.timer.is_running())
        data = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(data["initial_moves"], 0)
        self.assertEqual(len(data["events"]), len(expected) - 1)
        randomizations = sum(event["action"] == "randomize" for event in data["events"])
        if use_randomize:
            self.assertGreaterEqual(randomizations, 2)
        else:
            self.assertEqual(randomizations, 0)

        with patch("sprint4.solitaire_gui.filedialog.askopenfilename", return_value=str(self.path)):
            self.assertTrue(self.app.open_replay())
        self.assertEqual(self.app.game.get_pegs(), expected[0][0])
        self.assertEqual(self.app.game.get_move_count(), 0)
        for pegs, moves in expected[1:]:
            self.assertTrue(self.app.timer.is_running())
            scheduled_tick = self.after.call_args.args[1]
            scheduled_tick()
            self.assertEqual(self.app.game.get_pegs(), pegs)
            self.assertEqual(self.app.game.get_move_count(), moves)
        self.assertTrue(self.app.replay.is_finished())
        self.assertFalse(self.app.timer.is_running())
        self.assertTrue(self.app.game.is_game_over())
        self.assertEqual(self.app.game.rating(), game.rating())
        self.assertIn("Replay finished", self.app.status_var.get())

    def test_complete_manual_game_records_and_replays(self):
        self._check_complete_recording_and_replay("Manual")

    def test_complete_randomized_manual_game_records_and_replays(self):
        self._check_complete_recording_and_replay("Manual", use_randomize=True)

    def test_complete_automated_game_records_and_replays(self):
        self._check_complete_recording_and_replay("Automated")


if __name__ == "__main__":
    unittest.main()
