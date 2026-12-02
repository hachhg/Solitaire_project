"""Check file round trips, randomization replay and invalid recordings."""

import json
import tempfile
import unittest
from pathlib import Path

from sprint4.game import AutomatedGame, ManualGame
from sprint4.recording import GameRecording, GameReplay


class RecordingTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.path = Path(self.folder.name) / "game.txt"

    def test_manual_moves_replay_every_position(self):
        game = ManualGame()
        recording = GameRecording(game)
        expected = [(game.get_pegs(), game.get_move_count())]
        while not game.is_game_over():
            start, end = game.legal_moves()[0]
            game.move(start, end)
            recording.record_move(start, end)
            expected.append((game.get_pegs(), game.get_move_count()))
        recording.save(self.path)
        replay = GameReplay.load(self.path)
        self.assertEqual((replay.get_game().get_pegs(), replay.get_game().get_move_count()), expected[0])
        for state in expected[1:]:
            self.assertEqual(replay.step(), "move")
            self.assertEqual((replay.get_game().get_pegs(), replay.get_game().get_move_count()), state)
        self.assertTrue(replay.is_finished())
        self.assertTrue(replay.get_game().is_game_over())
        self.assertIsNone(replay.step())

    def test_complete_randomized_manual_game_replays_every_position(self):
        game = ManualGame(5, "English", seed=4)
        recording = GameRecording(game)
        initial_pegs = game.get_pegs()
        expected = []
        randomizations = 0
        while not game.is_game_over():
            start, end = game.legal_moves()[0]
            game.move(start, end)
            recording.record_move(start, end)
            expected.append(("move", game.get_pegs(), game.get_move_count()))
            if game.get_move_count() % 2 == 0 and not game.is_game_over():
                game.randomize()
                recording.record_randomization(game)
                expected.append(("randomize", game.get_pegs(), game.get_move_count()))
                randomizations += 1
        self.assertGreaterEqual(randomizations, 2)
        recording.save(self.path)

        replay = GameReplay.load(self.path)
        self.assertEqual(replay.get_game().get_pegs(), initial_pegs)
        for action, pegs, moves in expected:
            self.assertEqual(replay.step(), action)
            position = replay.get_game()
            self.assertEqual(position.get_pegs(), pegs)
            self.assertEqual(position.get_move_count(), moves)
        self.assertTrue(replay.is_finished())
        self.assertTrue(replay.get_game().is_game_over())
        self.assertEqual(replay.get_game().rating(), game.rating())

    def test_replay_keeps_its_own_copy_of_recording_data(self):
        game = ManualGame()
        initial_pegs = game.get_pegs()
        recording = GameRecording(game)
        game.move((1, 3), (3, 3))
        recording.record_move((1, 3), (3, 3))
        recording.save(self.path)
        data = json.loads(self.path.read_text(encoding="utf-8"))
        replay = GameReplay(data)

        data["events"].clear()
        data["initial_pegs"][0][0] = -1

        self.assertFalse(replay.is_finished())
        self.assertEqual(replay.step(), "move")
        self.assertEqual(replay.get_game().get_pegs(), game.get_pegs())
        self.assertEqual(replay.get_game().get_move_count(), 1)
        replay.restart()
        self.assertEqual(replay.get_game().get_pegs(), initial_pegs)
        self.assertEqual(replay.get_game().get_move_count(), 0)

    def test_changing_game_copy_cannot_change_replay(self):
        game = ManualGame()
        recording = GameRecording(game)
        game.move((1, 3), (3, 3))
        recording.record_move((1, 3), (3, 3))
        recording.save(self.path)
        replay = GameReplay.load(self.path)

        display_game = replay.get_game()
        display_game.restore_position([(3, 3)], 99)

        self.assertEqual(replay.get_game().get_peg_count(), 32)
        self.assertEqual(replay.get_game().get_move_count(), 0)
        self.assertEqual(replay.step(), "move")
        self.assertEqual(replay.get_game().get_pegs(), game.get_pegs())
        self.assertEqual(replay.get_game().get_move_count(), 1)

    def test_randomized_position_is_replayed_exactly(self):
        game = ManualGame(seed=1)
        game.move((1, 3), (3, 3))
        recording = GameRecording(game)
        initial = game.get_pegs()
        game.randomize()
        recording.record_randomization(game)
        expected = game.get_pegs()
        recording.save(self.path)
        replay = GameReplay.load(self.path)
        self.assertEqual(replay.get_game().get_pegs(), initial)
        self.assertEqual(replay.step(), "randomize")
        self.assertEqual(replay.get_game().get_pegs(), expected)
        self.assertEqual(replay.get_game().get_move_count(), 1)

    def test_complete_automated_game_replays_same_result(self):
        game = AutomatedGame(5, "Hexagon", seed=4)
        recording = GameRecording(game)
        while True:
            move = game.auto_move()
            if move is None:
                break
            recording.record_move(*move)
        recording.save(self.path)
        replay = GameReplay.load(self.path)
        while replay.step():
            pass
        self.assertEqual(replay.get_game().MODE, "Automated")
        self.assertEqual(replay.get_game().get_pegs(), game.get_pegs())
        self.assertEqual(replay.get_game().get_move_count(), game.get_move_count())
        self.assertEqual(replay.get_game().rating(), game.rating())

    def test_recording_can_start_in_the_middle_of_a_game(self):
        game = ManualGame()
        game.move((1, 3), (3, 3))
        GameRecording(game).save(self.path)
        replay = GameReplay.load(self.path)
        self.assertTrue(replay.is_finished())
        self.assertEqual(replay.get_game().get_pegs(), game.get_pegs())
        self.assertEqual(replay.get_game().get_move_count(), 1)

    def test_truncated_file_is_rejected(self):
        self.path.write_text('{"version":', encoding="utf-8")
        with self.assertRaises(ValueError):
            GameReplay.load(self.path)

    def test_invalid_move_in_recording_is_rejected(self):
        recording = GameRecording(ManualGame())
        recording.record_move((0, 2), (3, 3))
        recording.save(self.path)
        with self.assertRaises(ValueError):
            GameReplay.load(self.path)

    def test_randomization_cannot_change_peg_count(self):
        GameRecording(ManualGame()).save(self.path)
        data = json.loads(self.path.read_text(encoding="utf-8"))
        data["events"] = [{"action": "randomize", "pegs": [[3, 3]]}]
        self.path.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaises(ValueError):
            GameReplay.load(self.path)

    def test_file_errors_are_reported_to_caller(self):
        with self.assertRaises(OSError):
            GameRecording(ManualGame()).save(Path(self.folder.name) / "missing" / "game.json")
        with self.assertRaises(OSError):
            GameReplay.load(Path(self.folder.name) / "missing.json")


if __name__ == "__main__":
    unittest.main()
