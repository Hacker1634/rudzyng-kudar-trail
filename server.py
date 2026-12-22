import json
import os
import secrets
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path

from flask import Flask, abort, flash, redirect, render_template, request, session, url_for

from board import next_board
from catalog import Catalog, database_path
from portal import PORTAL_URL, Portal, PortalError, valid_session_id


HINT_LIMIT = 3


def new_game(mission, rounds):
    game = {
        "id": secrets.token_hex(16),
        "mission": mission,
        "round": 0,
        "mistakes": 0,
        "hints": 0,
        "reveals": 0,
        "revision": 0,
        "started": time.time(),
        "seconds": None,
        "sync": None,
    }
    reset_round(game, rounds[0])
    return game


def reset_round(game, puzzle):
    size, cells, path = next_board(puzzle["word"], game["mission"])
    game.update(size=size, cells=cells, path=path, found=0, answer=False, revealed=False, notice=None, wrong_tile=None)


def found_count(game):
    if "found" in game:
        return game["found"]
    return len(game["path"]) if game["answer"] else int(game.get("hinted", False))


def advance_letter(game, notice):
    game["found"] = found_count(game) + 1
    game["answer"] = game["found"] == len(game["path"])
    game["notice"] = "correct" if game["answer"] else notice


def select_letter(game):
    raw = request.form.get("tile", "")
    if not (raw.isascii() and raw.isdecimal() and len(raw) <= 2):
        abort(400)
    tile = int(raw)
    if tile >= len(game["cells"]):
        abort(400)
    found = found_count(game)
    if tile == game["path"][found]:
        advance_letter(game, "letter")
    elif tile not in game["path"][:found]:
        game["mistakes"] += 1
        game.update(notice="wrong", wrong_tile=tile)


def score(game):
    if game.get("reveals", 0):
        return 1
    return (3, 2, 2, 1)[game["hints"]]


def create_app(config=None, portal=None):
    app = Flask(__name__)
    app.config.from_mapping(
        SECRET_KEY=os.getenv("RUDZYNG_SECRET_KEY"),
        DATABASE=database_path(),
        API_KEY=os.getenv("RUDZYNG_API_KEY", ""),
        API_URL=os.getenv("RUDZYNG_API_URL", PORTAL_URL),
        SESSION_COOKIE_NAME="kudar_trail",
        SESSION_COOKIE_HTTPONLY=True,
        MAX_CONTENT_LENGTH=16 * 1024,
    )
    if config:
        app.config.update(config)
    app.config.update(
        SESSION_COOKIE_SECURE=bool(app.config["API_KEY"]),
        SESSION_COOKIE_SAMESITE="None" if app.config["API_KEY"] else "Lax",
    )
    portal = portal if portal is not None else Portal(app.config["API_URL"], app.config["API_KEY"])
    database = Path(app.config["DATABASE"])
    catalog = Catalog(database)

    @contextmanager
    def transaction():
        db = sqlite3.connect(database, isolation_level=None)
        try:
            db.execute("BEGIN IMMEDIATE")
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    with transaction() as db:
        db.execute("CREATE TABLE IF NOT EXISTS browsers (id TEXT PRIMARY KEY, state TEXT NOT NULL)")
    if not app.config["SECRET_KEY"]:
        app.config["SECRET_KEY"] = catalog.session_secret("game")

    def load(db):
        browser_id = session.get("browser")
        if browser_id:
            row = db.execute("SELECT state FROM browsers WHERE id=?", (browser_id,)).fetchone()
            if row:
                return json.loads(row[0])
        session["browser"] = secrets.token_hex(24)
        state = {"csrf": secrets.token_hex(24), "portal": None, "player": None, "game": None, "best": {}}
        save(db, state)
        return state

    def save(db, state):
        db.execute(
            "INSERT INTO browsers (id, state) VALUES (?, ?) ON CONFLICT(id) DO UPDATE SET state=excluded.state",
            (session["browser"], json.dumps(state, ensure_ascii=False)),
        )

    def verify(state):
        token = request.form.get("csrf", "")
        if not token.isascii() or not secrets.compare_digest(state["csrf"], token):
            abort(400)

    def game_matches(game):
        return game and game["id"] == request.form.get("game") and str(game["revision"]) == request.form.get("revision")

    def submit_score():
        with transaction() as db:
            state = load(db)
            game = state["game"]
            if not (game and game["sync"] == "pending" and state["portal"] and state["player"]):
                return
            game["sync"] = "sending"
            save(db, state)
            portal_session = state["portal"]
            game_id = game["id"]
        try:
            portal.points(portal_session, game["mission"], score(game), game["seconds"])
            status = "saved"
        except PortalError as error:
            app.logger.warning("Rudzyng score: %s", error)
            status = "unknown"
        player = None
        if status == "saved":
            try:
                player = portal.player(portal_session)
            except PortalError as error:
                app.logger.warning("Rudzyng profile: %s", error)
        with transaction() as db:
            state = load(db)
            if state["game"] and state["game"]["id"] == game_id:
                state["game"]["sync"] = status
            if player and state["portal"] == portal_session and state["player"] and player["user_id"] == state["player"]["user_id"]:
                state["player"] = player
            save(db, state)

    @app.after_request
    def headers(response):
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; object-src 'none'; base-uri 'none'; form-action 'self'; "
            f"frame-ancestors 'self' {PORTAL_URL}"
        )
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Content-Type-Options"] = "nosniff"
        if request.endpoint not in {"static", "mission_list"}:
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/missions.json")
    def mission_list():
        return [mission for mission, _ in catalog.all()]

    @app.get("/start")
    def start():
        portal_session = request.args.get("sessionId", "")
        if not portal_session:
            return redirect(url_for("home"), 303)
        if not valid_session_id(portal_session):
            return render_template("game.html", error="Откройте игру из «Рудзынга» или сыграйте локально."), 400
        try:
            player = portal.player(portal_session)
        except PortalError as error:
            app.logger.warning("Rudzyng start: %s", error)
            flash("«Рудзынг» пока недоступен. Можно сыграть в гостевом режиме.")
            portal_session, player = None, None
        with transaction() as db:
            state = load(db)
            if state["portal"] != portal_session:
                state["game"] = None
            state.update(portal=portal_session, player=player)
            save(db, state)
        if player:
            submit_score()
        return redirect(url_for("home"), 303)

    @app.get("/")
    def home():
        with transaction() as db:
            state = load(db)
        game = state["game"]
        entries = catalog.all()
        mission, rounds = catalog.get(game["mission"]) if game else (None, [])
        puzzle = rounds[game["round"]] if game else None
        next_mission = next((entry for entry, _ in entries if game and entry["MissionId"] > game["mission"]), None)
        return render_template(
            "game.html", state=state, game=game, mission=mission, entries=entries, puzzle=puzzle,
            found=found_count(game) if game else 0,
            round_count=len(rounds), next_mission=next_mission,
            hint_limit=HINT_LIMIT, points=score(game) if game else None, login_error=request.args.get("login") == "error",
            register_url=PORTAL_URL + "/Account/Register",
        )

    @app.post("/missions/<int:mission_id>")
    def start_game(mission_id):
        entry = catalog.get(mission_id)
        if not entry:
            abort(404)
        with transaction() as db:
            state = load(db)
            verify(state)
            state["game"] = new_game(mission_id, entry[1])
            save(db, state)
        return redirect(url_for("home"), 303)

    @app.post("/sets")
    def sets():
        with transaction() as db:
            state = load(db)
            verify(state)
            if game_matches(state["game"]):
                state["game"] = None
                save(db, state)
        return redirect(url_for("home"), 303)

    @app.post("/move")
    def move():
        finished = False
        letter_request = "tile" in request.form
        stream_letter = letter_request and request.headers.get("Accept") == "application/json"
        with transaction() as db:
            state = load(db)
            verify(state)
            game = state["game"]
            if not game_matches(game) or game["seconds"] is not None or (letter_request and game["answer"]):
                if stream_letter:
                    return {"reload": True}, 409
                return redirect(url_for("home"), 303)
            _, rounds = catalog.get(game["mission"])
            puzzle = rounds[game["round"]]
            action = request.form.get("action")
            game["notice"] = None
            game["wrong_tile"] = None
            if action == "next" and game["answer"]:
                if game["round"] + 1 == len(rounds):
                    game["seconds"] = max(0, round(time.time() - game["started"]))
                    game["sync"] = "pending" if state["portal"] else None
                    key = str(game["mission"])
                    state["best"][key] = max(score(game), state["best"].get(key, 0))
                    finished = True
                else:
                    game["round"] += 1
                    reset_round(game, rounds[game["round"]])
            elif action == "hint" and not game["answer"] and game["hints"] < HINT_LIMIT:
                game["hints"] += 1
                advance_letter(game, "hint")
            elif action == "reveal" and not game["answer"]:
                game["reveals"] = game.get("reveals", 0) + 1
                game.update(found=len(game["path"]), answer=True, revealed=True)
            elif letter_request and not game["answer"]:
                select_letter(game)
            else:
                abort(400)
            game["revision"] += 1
            save(db, state)
        if finished:
            submit_score()
        if stream_letter:
            return {
                "revision": game["revision"],
                "found": found_count(game),
                "wrong": game["notice"] == "wrong",
                "word": puzzle["word"] if game["answer"] else None,
            }
        return redirect(url_for("home"), 303)

    @app.post("/login")
    def login():
        with transaction() as db:
            state = load(db)
            verify(state)
            portal_session = state["portal"]
            if not portal_session or state["player"]:
                abort(400)
        username = request.form.get("login", "").strip()
        password = request.form.get("password", "")
        if not (0 < len(username) <= 256 and 0 < len(password) <= 1024):
            return redirect(url_for("home", login="error"), 303)
        try:
            player = portal.login(portal_session, username, password) or portal.player(portal_session)
        except PortalError:
            player = None
        if not player:
            return redirect(url_for("home", login="error"), 303)
        with transaction() as db:
            state = load(db)
            if state["portal"] != portal_session:
                abort(409)
            state["player"] = player
            save(db, state)
        submit_score()
        return redirect(url_for("home"), 303)

    return app


app = create_app()

if __name__ == "__main__":
    app.run(port=8086)
