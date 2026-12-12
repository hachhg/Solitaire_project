"""Check boundary values, replay validation and randomized game contracts."""

import json
import random
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import Mock

from sprint4.board_view import BoardView
from sprint4.game import ManualGame
from sprint4.recording import GameRecording, GameReplay


class GameReviewTests(unittest.TestCase):
    def test_bad_restore_values_leave_the_position_unchanged(self):
        game = ManualGame()
        before = (game.get_pegs(), game.get_move_count())
        cases = [([None], 0), ([(3,)], 0), ([(3, "3")], 0),
                 ([(3.0, 3)], 0), ([(3, 3)], True)]
        for positions, moves in cases:
            with self.subTest(positions=positions, moves=moves):
                with self.assertRaises(ValueError):
                    game.restore_position(positions, moves)
                self.assertEqual((game.get_pegs(), game.get_move_count()), before)

    def test_unfinished_game_has_no_rating(self):
        game = ManualGame()
        self.assertFalse(game.is_game_over())
        self.assertIsNone(game.rating())

    def test_three_isolated_pegs_receive_good_rating(self):
        game = ManualGame()
        game.restore_position([(0, 2), (0, 4), (6, 2)])
        self.assertTrue(game.is_game_over())
        self.assertEqual(game.rating(), "Good")

    def test_randomized_positions_preserve_move_contracts(self):
        generator = random.Random(449)
        for board_type in ("English", "Hexagon", "Diamond"):
            for size in (5, 7):
                game = ManualGame(size, board_type)
                holes = sorted(game.get_holes())
                for case in range(20):
                    with self.subTest(board=board_type, size=size, case=case):
                        count = generator.randint(1, len(holes))
                        pegs = generator.sample(holes, count)
                        moves = generator.randint(0, 20)
                        game.restore_position(pegs, moves)
                        available = game.legal_moves()
                        if available:
                            start, end = generator.choice(available)
                            self.assertTrue(game.move(start, end))
                            self.assertEqual(game.get_peg_count(), count - 1)
                            self.assertEqual(game.get_move_count(), moves + 1)
                            self.assertNotIn(start, game.get_pegs())
                            self.assertIn(end, game.get_pegs())
                            self.assertTrue(game.get_pegs() <= game.get_holes())
                        before = (game.get_pegs(), game.get_move_count())
                        occupied = sorted(game.get_pegs())[0]
                        self.assertFalse(game.move(occupied, occupied))
                        self.assertEqual((game.get_pegs(), game.get_move_count()), before)


class BoardViewReviewTests(unittest.TestCase):
    def test_coordinate_labels_match_the_space_available(self):
        game = ManualGame()
        for pixels, label_count in ((700, 14), (100, 0)):
            with self.subTest(pixels=pixels):
                canvas = Mock()
                canvas.winfo_width.return_value = pixels
                canvas.winfo_height.return_value = pixels
                view = BoardView(canvas)
                view.draw(game)
                self.assertEqual(canvas.create_text.call_count, label_count)
                self.assertEqual(canvas.create_rectangle.call_count, 33)
                self.assertEqual(canvas.create_oval.call_count, 32)
                x, y = view.get_center((3, 3))
                self.assertEqual(view.find_hole(x, y), (3, 3))


class ReplayReviewTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.path = Path(self.folder.name) / "recording.txt"
        GameRecording(ManualGame()).save(self.path)
        self.data = json.loads(self.path.read_text(encoding="utf-8"))

    def write_data(self, data):
        self.path.write_text(json.dumps(data), encoding="utf-8")

    def test_boolean_format_version_is_rejected(self):
        self.data["version"] = True
        self.write_data(self.data)
        with self.assertRaises(ValueError):
            GameReplay.load(self.path)

    def test_rejected_randomization_keeps_the_replay_position(self):
        self.data["events"] = [{"action": "randomize", "pegs": [[3, 3]]}]
        replay = GameReplay(self.data)
        before = replay.get_game()
        with self.assertRaises(ValueError):
            replay.step()
        after = replay.get_game()
        self.assertEqual(after.get_pegs(), before.get_pegs())
        self.assertEqual(after.get_move_count(), before.get_move_count())
        self.assertFalse(replay.is_finished())

    def test_invalid_headers_and_event_lists_are_rejected(self):
        cases = [None, [], {**self.data, "version": 2},
                 {**self.data, "version": 1.0}, {**self.data, "events": {}}]
        for data in cases:
            with self.subTest(data=data):
                self.write_data(data)
                with self.assertRaises(ValueError):
                    GameReplay.load(self.path)

    def test_bad_move_coordinates_are_rejected(self):
        for start in (None, [1], ["1", 3], [True, 3]):
            with self.subTest(start=start):
                self.data["events"] = [{"action": "move", "start": start, "end": [3, 3]}]
                self.write_data(self.data)
                with self.assertRaises(ValueError):
                    GameReplay.load(self.path)

    def test_events_after_game_over_are_rejected(self):
        self.data["initial_pegs"] = [[3, 3]]
        self.data["events"] = [{"action": "move", "start": [3, 3], "end": [3, 5]}]
        self.write_data(self.data)
        with self.assertRaises(ValueError):
            GameReplay.load(self.path)

    def test_unknown_actions_and_automated_randomization_are_rejected(self):
        cases = [("Manual", "erase"), ("Automated", "randomize")]
        for mode, action in cases:
            with self.subTest(mode=mode, action=action):
                self.data["mode"] = mode
                self.data["events"] = [{"action": action, "pegs": self.data["initial_pegs"]}]
                self.write_data(self.data)
                with self.assertRaises(ValueError):
                    GameReplay.load(self.path)

    def test_randomized_malformed_recordings_are_rejected(self):
        generator = random.Random(449)
        for case in range(120):
            data = deepcopy(self.data)
            kind = generator.randrange(4)
            if kind == 0:
                start = generator.choice([None, [], [1], [1, 3, 4]])
            elif kind == 1:
                start = [generator.choice([True, False, "row", 1.5]), 3]
            elif kind == 2:
                start = [1, generator.choice([True, False, "column", 3.5])]
            else:
                start = [generator.randint(-100, -1), generator.randint(-100, -1)]
            data["events"] = [{"action": "move", "start": start, "end": [3, 3]}]
            with self.subTest(case=case, start=start):
                self.write_data(data)
                with self.assertRaises(ValueError):
                    GameReplay.load(self.path)


if __name__ == "__main__":
    unittest.main()
