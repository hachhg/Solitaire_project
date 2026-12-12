"""Check GUI error paths and state preservation found during review."""

import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from unittest.mock import patch

from sprint4.recording import GameRecording
from sprint4.solitaire_gui import SolitaireApp


class GuiReviewTests(unittest.TestCase):
    def setUp(self):
        self.root = tk.Tk()
        self.root.withdraw()
        self.app = SolitaireApp(self.root)
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.path = Path(self.folder.name) / "recording.txt"
        after_patch = patch.object(self.root, "after", return_value="review-timer")
        cancel_patch = patch.object(self.root, "after_cancel")
        self.after = after_patch.start()
        self.cancel = cancel_patch.start()
        self.addCleanup(after_patch.stop)
        self.addCleanup(cancel_patch.stop)

    def tearDown(self):
        self.app.timer.stop()
        try:
            self.root.destroy()
        except tk.TclError:
            pass  # The close-button test has already destroyed this window.

    def start_automated_game(self):
        self.app.size_var.set("5")
        self.app.mode_var.set("Automated")
        self.app.start_new_game()
        self.app.toggle_autoplay()

    def enable_recording(self):
        with patch("sprint4.solitaire_gui.filedialog.asksaveasfilename", return_value=str(self.path)):
            self.app.record_var.set(True)
            self.app.change_recording()

    def test_cancelled_recorded_new_game_preserves_current_game(self):
        self.start_automated_game()
        self.enable_recording()
        before = self.app.game
        recording = self.app.recording
        with patch("sprint4.solitaire_gui.filedialog.asksaveasfilename", return_value=""):
            self.assertFalse(self.app.start_new_game())
        self.assertIs(self.app.game, before)
        self.assertIs(self.app.recording, recording)
        self.assertTrue(self.app.timer.is_running())
        self.cancel.assert_not_called()

    def test_failed_new_recording_preserves_current_game(self):
        self.start_automated_game()
        self.enable_recording()
        before = self.app.game
        recording = self.app.recording
        missing = str(Path(self.folder.name) / "missing" / "recording.txt")
        with patch("sprint4.solitaire_gui.filedialog.asksaveasfilename", return_value=missing):
            self.assertFalse(self.app.start_new_game())
        self.assertIs(self.app.game, before)
        self.assertIs(self.app.recording, recording)
        self.assertTrue(self.app.timer.is_running())
        self.assertIn("Could not save recording", self.app.status_var.get())

    def test_recording_can_be_turned_off_without_changing_the_game(self):
        self.enable_recording()
        before = (self.app.game.get_pegs(), self.app.game.get_move_count())
        self.app.record_var.set(False)
        self.app.change_recording()
        self.assertIsNone(self.app.recording)
        self.assertEqual((self.app.game.get_pegs(), self.app.game.get_move_count()), before)
        self.assertTrue(self.path.exists())

    def test_cancelled_replay_keeps_the_current_game(self):
        before = self.app.game
        with patch("sprint4.solitaire_gui.filedialog.askopenfilename", return_value=""):
            self.assertFalse(self.app.open_replay())
        self.assertIs(self.app.game, before)
        self.assertEqual(self.app.game.get_move_count(), 0)

    def test_recording_with_no_events_finishes_without_starting_a_timer(self):
        GameRecording(self.app.game).save(self.path)
        with patch("sprint4.solitaire_gui.filedialog.askopenfilename", return_value=str(self.path)):
            self.assertTrue(self.app.open_replay())
        self.assertTrue(self.app.replay.is_finished())
        self.assertFalse(self.app.timer.is_running())
        self.assertEqual(self.app.game.get_peg_count(), 32)
        self.assertIn("starting position only", self.app.status_var.get())
        self.app.toggle_autoplay()
        self.assertFalse(self.app.timer.is_running())

    def test_automated_save_failure_stops_recording_but_keeps_playing(self):
        self.start_automated_game()
        self.app.recording = GameRecording(self.app.game)
        self.app.recording_path = str(Path(self.folder.name) / "missing" / "recording.txt")
        self.app.record_var.set(True)
        scheduled_tick = self.after.call_args.args[1]
        scheduled_tick()
        self.assertEqual(self.app.game.get_move_count(), 1)
        self.assertIsNone(self.app.recording)
        self.assertFalse(self.app.record_var.get())
        self.assertTrue(self.app.timer.is_running())
        self.assertIn("could not be saved", self.app.status_var.get())

    def test_automated_mode_rejects_hint_and_randomization(self):
        self.start_automated_game()
        before = (self.app.game.get_pegs(), self.app.game.get_move_count())
        self.app.show_hint()
        self.assertFalse(self.app.randomize_board())
        self.assertEqual((self.app.game.get_pegs(), self.app.game.get_move_count()), before)

    def test_finished_manual_game_rejects_moves_and_randomization(self):
        self.app.game.restore_position([(3, 3)], 31)
        self.app.select_hole((3, 3))
        self.assertFalse(self.app.randomize_board())
        self.app.show_hint()
        self.assertEqual(self.app.game.get_pegs(), {(3, 3)})
        self.assertEqual(self.app.game.get_move_count(), 31)
        self.assertIn("You won!", self.app.status_var.get())

    def test_selection_feedback_keeps_the_game_unchanged(self):
        before = self.app.game.get_pegs()
        self.app.select_hole((3, 3))
        self.assertIsNone(self.app.selected)
        self.assertIn("Choose a peg first", self.app.status_var.get())
        self.app.select_hole((1, 3))
        self.app.select_hole((1, 3))
        self.assertIsNone(self.app.selected)
        self.app.select_hole((0, 0))
        self.assertIn("outside the board", self.app.status_var.get())
        self.assertEqual(self.app.game.get_pegs(), before)
        self.assertEqual(self.app.game.get_move_count(), 0)

    def test_close_cancels_the_pending_autoplay_tick(self):
        self.start_automated_game()
        self.app.close()
        self.assertFalse(self.app.timer.is_running())
        self.cancel.assert_called_once_with("review-timer")


if __name__ == "__main__":
    unittest.main()
