import random


ALPHABET = "АБВГДЕЖЗИЙКЛМНОПРСТУФХЦЧШЪЫӔ"
FORWARD = ((0, 1), (1, 0))
STRAIGHT = (*FORWARD, (0, -1), (-1, 0))
DIAGONALS = ((1, 1), (1, -1), (-1, 1), (-1, -1))
ALL_DIRECTIONS = (*STRAIGHT, *DIAGONALS)


def paths(size, length, directions):
    for row in range(size):
        for column in range(size):
            for row_step, column_step in directions:
                end_row = row + (length - 1) * row_step
                end_column = column + (length - 1) * column_step
                if 0 <= end_row < size and 0 <= end_column < size:
                    yield [(row + step * row_step) * size + column + step * column_step
                           for step in range(length)]


def next_board(word, mission):
    word = word.upper()
    size = max(len(word), 9 if mission >= 3 else 8)
    if mission == 1:
        directions = FORWARD
    elif mission == 2:
        directions = STRAIGHT
    else:
        directions = ALL_DIRECTIONS
    placed = random.choice(list(paths(size, len(word), directions)))
    candidates = [path for path in paths(size, len(word), ALL_DIRECTIONS)
                  if path != placed and path != placed[::-1]]

    def plant(letters):
        for tile, letter in zip(placed, word):
            letters[tile] = letter
        return letters

    for _ in range(12):
        cells = plant(random.choices(ALPHABET, k=size * size))
        if not any(all(cells[tile] == letter for tile, letter in zip(path, word))
                   for path in candidates):
            return size, cells, placed
    # A filler outside the word guarantees a single solution even after unlucky draws.
    filler = next(letter for letter in ALPHABET if letter not in word)
    return size, plant([filler] * (size * size)), placed
