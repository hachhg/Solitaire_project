"""Draw the board and translate canvas clicks into board positions."""


class BoardView:
    """Keep drawing and click coordinates together."""

    def __init__(self, canvas):
        self._canvas = canvas
        self._centers = {}
        self._cell_half_size = 20

    def get_center(self, position):
        return self._centers[position]

    def find_hole(self, x, y):
        """Return the clicked hole, or None for a click outside the board."""
        for position, (center_x, center_y) in self._centers.items():
            inside_x = abs(x - center_x) <= self._cell_half_size
            inside_y = abs(y - center_y) <= self._cell_half_size
            if inside_x and inside_y:
                return position
        return None

    def draw(self, game, selected=None):
        """Draw square holes and pegs using the current game state."""
        canvas = self._canvas
        canvas.delete("all")
        width = max(canvas.winfo_width(), 100)
        height = max(canvas.winfo_height(), 100)
        size = game.get_size()
        cell_size = min((width - 70) / size, (height - 70) / size)
        self._cell_half_size = cell_size / 2
        first_x = (width - (size - 1) * cell_size) / 2
        first_y = (height - (size - 1) * cell_size) / 2
        self._centers = {}
        pegs = game.get_pegs()

        for row, column in sorted(game.get_holes()):
            x = first_x + column * cell_size
            y = first_y + row * cell_size
            self._centers[(row, column)] = (x, y)

            color = "white"
            if (row, column) == selected:
                color = "#fff0b3"
            half = self._cell_half_size
            canvas.create_rectangle(
                x - half, y - half, x + half, y + half,
                fill=color, outline="#333333", width=1.5,
            )
            if (row, column) in pegs:
                peg_radius = max(2, cell_size * 0.145)
                canvas.create_oval(
                    x - peg_radius, y - peg_radius,
                    x + peg_radius, y + peg_radius,
                    fill="#222222", outline="#222222",
                )

        # Hide coordinate labels when the cells are too small to read them.
        if cell_size >= 28:
            for index in range(size):
                canvas.create_text(
                    first_x + index * cell_size, first_y - cell_size * 0.8,
                    text=str(index + 1), fill="#777777", font=("Arial", 8),
                )
                canvas.create_text(
                    first_x - cell_size * 0.8, first_y + index * cell_size,
                    text=str(index + 1), fill="#777777", font=("Arial", 8),
                )
