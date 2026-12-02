"""Check timer scheduling and cancellation without opening a window."""

import unittest
from unittest.mock import Mock

from sprint4.game_timer import GameTimer


class GameTimerTests(unittest.TestCase):
    def setUp(self):
        self.root = Mock()
        self.root.after.return_value = "test-timer"
        self.callback = Mock()
        self.timer = GameTimer(self.root, self.callback, 350)

    def test_start_does_not_schedule_duplicate_callbacks(self):
        self.timer.start()
        self.timer.start()
        self.assertTrue(self.timer.is_running())
        self.root.after.assert_called_once()
        self.assertEqual(self.root.after.call_args.args[0], 350)
        self.callback.assert_not_called()

    def test_stop_cancels_tick_and_prevents_another_move(self):
        self.timer.start()
        scheduled_tick = self.root.after.call_args.args[1]
        self.timer.stop()
        scheduled_tick()
        self.assertFalse(self.timer.is_running())
        self.root.after_cancel.assert_called_once_with("test-timer")
        self.callback.assert_not_called()
        self.root.after.assert_called_once()

    def test_ticks_repeat_until_the_callback_stops_the_timer(self):
        self.timer.start()
        scheduled_tick = self.root.after.call_args.args[1]
        scheduled_tick()
        self.callback.assert_called_once()
        self.assertEqual(self.root.after.call_count, 2)

        self.callback.side_effect = self.timer.stop
        scheduled_tick = self.root.after.call_args.args[1]
        scheduled_tick()
        self.assertEqual(self.callback.call_count, 2)
        self.assertFalse(self.timer.is_running())
        self.assertEqual(self.root.after.call_count, 2)


if __name__ == "__main__":
    unittest.main()
