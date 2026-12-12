"""Save game events as readable JSON text and replay validated recordings."""

import json
from copy import deepcopy
from pathlib import Path

from .game import create_game


class GameRecording:
    """Store the starting position and each successful game action."""

    def __init__(self, game):
        positions = []
        for row, column in sorted(game.get_pegs()):
            positions.append([row, column])

        self._data = {
            "version": 1,
            "size": game.get_size(),
            "board_type": game.get_board_type(),
            "mode": game.MODE,
            "initial_pegs": positions,
            "initial_moves": game.get_move_count(),
            "events": [],
        }

    def record_move(self, start, end):
        self._data["events"].append({
            "action": "move", "start": list(start), "end": list(end),
        })

    def record_randomization(self, game):
        positions = []
        for row, column in sorted(game.get_pegs()):
            positions.append([row, column])

        self._data["events"].append({
            "action": "randomize",
            "pegs": positions,
        })

    def save(self, path):
        """Write text that can be opened in an ordinary text editor."""
        Path(path).write_text(json.dumps(self._data, indent=2) + "\n", encoding="utf-8")


class GameReplay:
    """Read a recording and apply its events one at a time."""

    def __init__(self, data):
        # Copy the nested lists too, so outside changes cannot affect the replay.
        self._data = deepcopy(data)
        self.restart()

    @classmethod
    def load(cls, path):
        """Validate the entire file before it replaces a game in the GUI."""
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
            if (not isinstance(data, dict)
                    or type(data.get("version")) is not int
                    or data["version"] != 1):
                raise ValueError("Unsupported recording format.")
            if not isinstance(data["events"], list):
                raise ValueError("The recording needs a list of events.")
            replay = cls(data)
            # Check each event now so a bad file never replaces the live game.
            while not replay.is_finished():
                replay.step()
            replay.restart()
            return replay
        except (KeyError, TypeError, ValueError, AttributeError) as error:
            raise ValueError("Invalid game recording: " + str(error)) from error

    def is_finished(self):
        return self._index == len(self._data["events"])

    def get_game(self):
        """Return a copy for display without exposing the game being replayed."""
        return deepcopy(self._game)

    def restart(self):
        self._game = create_game(
            self._data["size"], self._data["board_type"], self._data["mode"],
        )
        self._game.restore_position(self._data["initial_pegs"], self._data["initial_moves"])
        self._index = 0

    def step(self):
        """Apply the next event and return its action, or None at the end."""
        if self.is_finished():
            return None
        event = self._data["events"][self._index]
        if self._game.is_game_over():
            raise ValueError("An event occurs after the game ended.")
        action = event["action"]
        if action == "move":
            start = self._coordinate(event["start"])
            end = self._coordinate(event["end"])
            if not self._game.move(start, end):
                raise ValueError("The recording contains an illegal move.")
        elif action == "randomize" and self._game.MODE == "Manual":
            count = self._game.get_peg_count()
            positions = event["pegs"]
            if not isinstance(positions, list) or len(positions) != count:
                raise ValueError("Randomization changed the number of pegs.")
            self._game.restore_position(positions, self._game.get_move_count())
        else:
            raise ValueError("Unknown action or randomization in automated mode.")
        self._index += 1
        return action

    @staticmethod
    def _coordinate(value):
        if not isinstance(value, list) or len(value) != 2:
            raise ValueError("A move needs a row and column.")
        row, column = value
        if type(row) is not int or type(column) is not int:
            raise ValueError("Move coordinates must be whole numbers.")
        return (row, column)
