import json
import os
import re
import secrets
import sqlite3
from contextlib import closing
from pathlib import Path


ROOT = Path(__file__).resolve().parent
DEFAULT_DATABASE = ROOT / "instance" / "game.sqlite3"
ROUNDS_PER_MISSION = 8


def load_json(name):
    return json.loads((ROOT / name).read_text(encoding="utf-8"))


def database_path():
    return os.getenv("RUDZYNG_DATABASE") or str(DEFAULT_DATABASE)


class Catalog:
    def __init__(self, database):
        self.database = database
        rounds = load_json("words.json")
        self.built_in = {
            item["MissionId"]: (item, rounds[str(item["MissionId"])]) for item in load_json("missions.json")
        }
        Path(database).parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(database)) as db, db:
            db.execute("PRAGMA journal_mode = WAL")
            db.execute("CREATE TABLE IF NOT EXISTS custom_missions ("
                       "id INTEGER PRIMARY KEY, name TEXT NOT NULL, description TEXT NOT NULL, "
                       "rounds TEXT NOT NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS app_settings (name TEXT PRIMARY KEY, value TEXT NOT NULL)")

    def session_secret(self, app_name):
        # Gunicorn workers need the same signing key even when no key is supplied at deployment.
        name = f"{app_name}_session_secret"
        with closing(sqlite3.connect(self.database)) as db, db:
            db.execute("INSERT OR IGNORE INTO app_settings (name, value) VALUES (?, ?)",
                       (name, secrets.token_hex(32)))
            return db.execute("SELECT value FROM app_settings WHERE name = ?", (name,)).fetchone()[0]

    @staticmethod
    def _mission(row):
        number, name, description, rounds = row
        return ({"MissionId": number, "NameMission": name, "DescriptionMission": description},
                json.loads(rounds))

    def all(self):
        with closing(sqlite3.connect(self.database)) as db:
            rows = db.execute("SELECT id, name, description, rounds FROM custom_missions ORDER BY id").fetchall()
        return list(self.built_in.values()) + [self._mission(row) for row in rows]

    def get(self, mission_id):
        if mission_id in self.built_in:
            return self.built_in[mission_id]
        with closing(sqlite3.connect(self.database)) as db:
            row = db.execute("SELECT id, name, description, rounds FROM custom_missions WHERE id = ?",
                             (mission_id,)).fetchone()
        return self._mission(row) if row else None

    def add(self, name, description, puzzles):
        if not (0 < len(name) <= 100 and 0 < len(description) <= 300):
            raise ValueError("Укажи название до 100 знаков и описание до 300 знаков.")
        if not isinstance(puzzles, list) or len(puzzles) != ROUNDS_PER_MISSION:
            raise ValueError(f"Миссия должна содержать {ROUNDS_PER_MISSION} раундов.")
        for index, puzzle in enumerate(puzzles, start=1):
            self._validate_puzzle(puzzle, index)

        with closing(sqlite3.connect(self.database)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            rows = db.execute("SELECT id, name FROM custom_missions").fetchall()
            names = [entry["NameMission"] for entry, _ in self.built_in.values()] + [name for _, name in rows]
            if name.casefold() in {entry.casefold() for entry in names}:
                raise ValueError("Миссия с таким названием уже есть.")
            number = max([*self.built_in, *(number for number, _ in rows)]) + 1
            db.execute("INSERT INTO custom_missions (id, name, description, rounds) VALUES (?, ?, ?, ?)",
                       (number, name, description, json.dumps(puzzles, ensure_ascii=False)))
        return number

    @staticmethod
    def _validate_puzzle(puzzle, index):
        if not isinstance(puzzle, dict):
            raise ValueError(f"Раунд {index} должен быть объектом JSON.")
        clue = puzzle.get("clue")
        word = puzzle.get("word")
        if not isinstance(clue, str) or not 1 <= len(clue.strip()) <= 120:
            raise ValueError(f"Укажи русский перевод раунда {index} длиной до 120 знаков.")
        if not isinstance(word, str) or not re.fullmatch(r"[а-яёӕ]{4,9}", word):
            raise ValueError(f"Слово раунда {index} должно содержать от 4 до 9 строчных кириллических букв.")
