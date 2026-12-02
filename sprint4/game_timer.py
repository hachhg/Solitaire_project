"""Start and stop repeated Tkinter callbacks."""


class GameTimer:
    """Own the running state and the one pending timer callback."""

    def __init__(self, root, callback, delay_ms=350):
        self._root = root
        self._callback = callback
        self._delay_ms = delay_ms
        self._running = False
        self._timer_id = None

    def is_running(self):
        return self._running

    def start(self):
        if self._running:
            return
        self._running = True
        self._timer_id = self._root.after(self._delay_ms, self._tick)

    def stop(self):
        self._running = False
        if self._timer_id is not None:
            self._root.after_cancel(self._timer_id)
            self._timer_id = None

    def _tick(self):
        self._timer_id = None
        if not self._running:
            return
        self._callback()
        if self._running:
            self._timer_id = self._root.after(self._delay_ms, self._tick)
