"""
Python Chess - phone edition (Pygame)

Portrait layout that scales to any screen. Works on Android (built with
Buildozer) and on a desktop for testing.

You play White, the computer plays Black.
Tap a piece, then tap a highlighted square.
Android back button / Esc: game -> menu, menu -> quit.

Desktop:  pip install pygame chess   then   python main.py
"""

import json
import math
import os
import random
import sys
import threading
import time
from array import array
from pathlib import Path
from types import SimpleNamespace

import chess
import pygame

pygame.mixer.pre_init(22050, -16, 1, 512)
pygame.init()

IS_ANDROID = "ANDROID_ARGUMENT" in os.environ or hasattr(sys, "getandroidapilevel")

# ----------------------------------------------------------------------------
# Constants (logical units: the game is drawn on a 540-wide canvas, then scaled)
# ----------------------------------------------------------------------------
W = 540
SQ = 60
START_TIME = 600

LIGHT = (244, 186, 48)
DARK = (34, 34, 34)
GOLD = (214, 150, 20)
WHITE_C = (255, 255, 255)
GREY = (150, 145, 142)
DIM = (110, 104, 100)
BG_COLOR = (20, 18, 19)

try:
    from android.storage import app_storage_path
    STATS_FILE = Path(app_storage_path()) / "chess_stats.json"
except Exception:
    STATS_FILE = Path(__file__).with_name("chess_stats.json")

FONT_NAMES = "segoeui,helveticaneue,arial,dejavusans,liberationsans"


def font(size, bold=False):
    try:
        return pygame.font.SysFont(FONT_NAMES, size, bold=bold)
    except Exception:
        return pygame.font.Font(None, int(size * 1.3))


F_TAB = font(24)
F_BIG = font(22, True)
F_MED = font(20)
F_TXT = font(17)
F_SMALL = font(14)
F_CLOCK = font(30, True)
F_STATUS = font(20, True)
F_TITLE = font(38, True)


# ----------------------------------------------------------------------------
# Display: draws on a logical canvas and scales it to the real screen
# ----------------------------------------------------------------------------
class Display:
    def __init__(self):
        info = pygame.display.Info()
        if IS_ANDROID:
            self.win = pygame.display.set_mode((info.current_w, info.current_h))
        else:
            dh = max(600, min(880, info.current_h - 120))
            self.win = pygame.display.set_mode((int(dh * 0.54), dh), pygame.RESIZABLE)
        pygame.display.set_caption("Python Chess")
        self.setup()

    def setup(self):
        self.win = pygame.display.get_surface()
        sw, sh = self.win.get_size()
        sw, sh = max(1, sw), max(1, sh)
        self.H = int(max(860, min(1080, W * sh / sw)))
        self.canvas = pygame.Surface((W, self.H))
        self.scale = min(sw / W, sh / self.H)
        self.ox = (sw - W * self.scale) / 2
        self.oy = (sh - self.H * self.scale) / 2

    def present(self):
        size = (max(1, int(W * self.scale)), max(1, int(self.H * self.scale)))
        scaled = pygame.transform.smoothscale(self.canvas, size)
        self.win.fill(BG_COLOR)
        self.win.blit(scaled, (int(self.ox), int(self.oy)))
        pygame.display.flip()

    def to_logical(self, pos):
        return ((pos[0] - self.ox) / self.scale, (pos[1] - self.oy) / self.scale)


# ----------------------------------------------------------------------------
# Piece drawing (vector shapes, anti-aliased by supersampling)
# ----------------------------------------------------------------------------
_piece_cache = {}


def render_piece(ptype, fill, outline, size):
    S = 4
    big = size * S
    surf = pygame.Surface((big, big), pygame.SRCALPHA)
    k = big / 100.0
    lw = max(2, int(3.4 * k))

    def P(pts):
        return [(x * k, y * k) for x, y in pts]

    def poly(pts):
        pts = P(pts)
        pygame.draw.polygon(surf, fill, pts)
        pygame.draw.polygon(surf, outline, pts, lw)
        for p in pts:
            pygame.draw.circle(surf, outline, p, max(1, lw // 2))

    def circle(c, r):
        pygame.draw.circle(surf, fill, (c[0] * k, c[1] * k), r * k)
        pygame.draw.circle(surf, outline, (c[0] * k, c[1] * k), r * k, lw)

    def ellipse(x, y, w, h):
        rect = pygame.Rect(x * k, y * k, w * k, h * k)
        pygame.draw.ellipse(surf, fill, rect)
        pygame.draw.ellipse(surf, outline, rect, lw)

    def line(a, b):
        pygame.draw.line(surf, outline, (a[0] * k, a[1] * k), (b[0] * k, b[1] * k), lw)

    base = [(22, 92), (78, 92), (75, 82), (25, 82)]

    if ptype == chess.PAWN:
        poly([(42, 42), (58, 42), (62, 56), (70, 82), (30, 82), (38, 56)])
        circle((50, 30), 13)
        poly(base)
    elif ptype == chess.ROOK:
        poly([(33, 36), (67, 36), (64, 82), (36, 82)])
        poly([(28, 16), (39, 16), (39, 24), (44, 24), (44, 16), (56, 16), (56, 24),
              (61, 24), (61, 16), (72, 16), (72, 38), (28, 38)])
        poly(base)
    elif ptype == chess.KNIGHT:
        poly([(26, 82), (31, 58), (43, 42), (34, 36), (38, 24), (47, 14), (51, 21),
              (58, 20), (71, 34), (75, 58), (72, 82)])
        pygame.draw.circle(surf, outline, (52 * k, 31 * k), 3 * k)
        poly(base)
    elif ptype == chess.BISHOP:
        poly([(37, 82), (42, 56), (58, 56), (63, 82)])
        ellipse(35, 24, 30, 40)
        circle((50, 19), 5.5)
        line((47, 32), (56, 42))
        poly([(34, 60), (66, 60), (66, 67), (34, 67)])
        poly(base)
    elif ptype == chess.QUEEN:
        poly([(33, 82), (38, 50), (62, 50), (67, 82)])
        poly([(30, 58), (24, 30), (37, 48), (37, 24), (46, 46), (50, 20), (54, 46),
              (63, 24), (63, 48), (76, 30), (70, 58)])
        for cx, cy in [(24, 28), (37, 21), (50, 17), (63, 21), (76, 28)]:
            circle((cx, cy), 4.5)
        poly(base)
    elif ptype == chess.KING:
        poly([(32, 82), (37, 46), (63, 46), (68, 82)])
        ellipse(31, 32, 38, 20)
        poly([(46, 4), (54, 4), (54, 11), (60, 11), (60, 18), (54, 18), (54, 34),
              (46, 34), (46, 18), (40, 18), (40, 11), (46, 11)])
        poly(base)

    return pygame.transform.smoothscale(surf, (size, size))


def piece_surface(ptype, color, size):
    key = (ptype, color, size)
    if key not in _piece_cache:
        if color == chess.WHITE:
            _piece_cache[key] = render_piece(ptype, (248, 248, 248), (40, 40, 40), size)
        else:
            _piece_cache[key] = render_piece(ptype, (22, 22, 22), (215, 215, 215), size)
    return _piece_cache[key]


def line_piece(ptype, size):
    key = ("line", ptype, size)
    if key not in _piece_cache:
        _piece_cache[key] = render_piece(ptype, (255, 255, 255, 28), (245, 245, 245), size)
    return _piece_cache[key]


# ----------------------------------------------------------------------------
# Sound
# ----------------------------------------------------------------------------
SOUNDS = {}


def make_tone(freq, ms, vol=0.35):
    rate = 22050
    n = int(rate * ms / 1000)
    buf = array("h")
    for i in range(n):
        env = (1 - i / n) ** 2
        buf.append(int(32767 * vol * env * math.sin(2 * math.pi * freq * i / rate)))
    return pygame.mixer.Sound(buffer=buf.tobytes())


def init_sounds():
    if not pygame.mixer.get_init():
        return
    try:
        SOUNDS["move"] = make_tone(300, 90)
        SOUNDS["capture"] = make_tone(180, 160, 0.5)
        SOUNDS["check"] = make_tone(660, 220)
        SOUNDS["end"] = make_tone(220, 500, 0.45)
        SOUNDS["click"] = make_tone(520, 40, 0.2)
    except Exception:
        SOUNDS.clear()


# ----------------------------------------------------------------------------
# Computer opponent
# ----------------------------------------------------------------------------
VALUES = {chess.PAWN: 100, chess.KNIGHT: 320, chess.BISHOP: 330,
          chess.ROOK: 500, chess.QUEEN: 900, chess.KING: 0}
INF = 10 ** 9

CENTER_BONUS = []
for _sq in range(64):
    _d = max(abs(chess.square_file(_sq) - 3.5), abs(chess.square_rank(_sq) - 3.5))
    CENTER_BONUS.append(int((3.5 - _d) * 6))


def evaluate(board):
    score = 0
    for sq, piece in board.piece_map().items():
        v = VALUES[piece.piece_type]
        if piece.piece_type not in (chess.KING, chess.ROOK):
            v += CENTER_BONUS[sq]
        score += v if piece.color == chess.WHITE else -v
    return score if board.turn == chess.WHITE else -score


def order_moves(board, moves):
    def key(m):
        s = 0
        if board.is_capture(m):
            victim = board.piece_type_at(m.to_square) or chess.PAWN
            attacker = board.piece_type_at(m.from_square)
            s += 10 * VALUES[victim] - VALUES[attacker]
        if m.promotion:
            s += 800
        return -s
    return sorted(moves, key=key)


def negamax(board, depth, alpha, beta):
    moves = list(board.legal_moves)
    if not moves:
        return -(100000 + depth) if board.is_check() else 0
    if depth == 0:
        return evaluate(board)
    best = -INF
    for m in order_moves(board, moves):
        board.push(m)
        score = -negamax(board, depth - 1, -beta, -alpha)
        board.pop()
        best = max(best, score)
        alpha = max(alpha, best)
        if alpha >= beta:
            break
    return best


def choose_move(board, level):
    moves = list(board.legal_moves)
    if level == "Easy":
        caps = [m for m in moves if board.is_capture(m)]
        if caps and random.random() < 0.4:
            return random.choice(caps)
        return random.choice(moves)

    depth = 2 if level == "Medium" else 3
    best_score, best_move = -INF, moves[0]
    alpha = -INF
    for m in order_moves(board, moves):
        board.push(m)
        score = -negamax(board, depth - 1, -INF, -alpha)
        board.pop()
        score += random.random() * 4
        if score > best_score:
            best_score, best_move = score, m
        alpha = max(alpha, best_score)
    return best_move


# ----------------------------------------------------------------------------
# Game state
# ----------------------------------------------------------------------------
class Game:
    def __init__(self, level, timed):
        self.board = chess.Board()
        self.level = level
        self.timed = timed
        self.selected = None
        self.targets = []
        self.last_move = None
        self.clocks = {chess.WHITE: START_TIME, chess.BLACK: START_TIME}
        self.elapsed = 0.0
        self.paused = False
        self.over = False
        self.result_text = ""
        self.result_code = None
        self.ai_holder = None

    def find_move(self, frm, to):
        move = chess.Move(frm, to)
        piece = self.board.piece_at(frm)
        if piece and piece.piece_type == chess.PAWN and chess.square_rank(to) in (0, 7):
            move.promotion = chess.QUEEN
        return move if move in self.board.legal_moves else None

    def play(self, move):
        captured = self.board.is_capture(move)
        self.board.push(move)
        self.last_move = move
        self.selected, self.targets = None, []
        self.check_over()
        if self.over:
            return "end"
        if self.board.is_check():
            return "check"
        return "capture" if captured else "move"

    def click(self, sq):
        if self.over or self.paused or self.board.turn != chess.WHITE:
            return None
        if self.selected is not None:
            move = self.find_move(self.selected, sq)
            if move:
                return self.play(move)
        piece = self.board.piece_at(sq)
        if piece and piece.color == chess.WHITE:
            self.selected = sq
            self.targets = [m.to_square for m in self.board.legal_moves if m.from_square == sq]
            return "click"
        self.selected, self.targets = None, []
        return None

    def check_over(self):
        outcome = self.board.outcome()
        if outcome is None:
            return
        self.over = True
        if outcome.termination == chess.Termination.CHECKMATE:
            if outcome.winner == chess.WHITE:
                self.result_text, self.result_code = "Checkmate! You win!", "win"
            else:
                self.result_text, self.result_code = "Checkmate! You lose", "loss"
        elif outcome.termination == chess.Termination.STALEMATE:
            self.result_text, self.result_code = "Stalemate - Draw", "draw"
        else:
            self.result_text, self.result_code = "Draw", "draw"

    def update(self, dt):
        if self.over or self.paused:
            return None
        self.elapsed += dt
        if self.timed:
            turn = self.board.turn
            self.clocks[turn] -= dt
            if self.clocks[turn] <= 0:
                self.clocks[turn] = 0
                self.over = True
                if turn == chess.WHITE:
                    self.result_text, self.result_code = "Time out! You lose", "loss"
                else:
                    self.result_text, self.result_code = "Time out! You win!", "win"
                return "end"

        if self.board.turn == chess.BLACK:
            if self.ai_holder is None:
                self.start_ai()
            elif self.ai_holder["done"]:
                move = self.ai_holder["move"]
                self.ai_holder = None
                if move is not None and move in self.board.legal_moves:
                    return self.play(move)
        return None

    def start_ai(self):
        holder = {"move": None, "done": False}
        self.ai_holder = holder
        board = self.board.copy(stack=False)
        level = self.level

        def work():
            started = time.time()
            try:
                move = choose_move(board, level)
            except Exception:
                move = random.choice(list(board.legal_moves))
            wait = 0.45 - (time.time() - started)
            if wait > 0:
                time.sleep(wait)
            holder["move"] = move
            holder["done"] = True

        threading.Thread(target=work, daemon=True).start()

    def captured(self, color):
        start = {chess.QUEEN: 1, chess.ROOK: 2, chess.BISHOP: 2, chess.KNIGHT: 2, chess.PAWN: 8}
        out = []
        for ptype, n in start.items():
            have = len(self.board.pieces(ptype, color))
            out += [ptype] * max(0, n - have)
        return out


# ----------------------------------------------------------------------------
# Stats + openings
# ----------------------------------------------------------------------------
def load_stats():
    try:
        return json.loads(STATS_FILE.read_text())
    except Exception:
        return {"win": 0, "loss": 0, "draw": 0}


def save_stats(stats):
    try:
        STATS_FILE.write_text(json.dumps(stats))
    except Exception:
        pass


OPENINGS = [
    ("Italian Game", "1.e4 e5 2.Nf3 Nc6 3.Bc4", "Quick development, pressure on f7."),
    ("Ruy Lopez", "1.e4 e5 2.Nf3 Nc6 3.Bb5", "A classic fight for the centre."),
    ("Queen's Gambit", "1.d4 d5 2.c4", "Offer a pawn to take the centre."),
    ("Sicilian Defence", "1.e4 c5", "Black's sharpest reply to 1.e4."),
    ("French Defence", "1.e4 e6 2.d4 d5", "Solid, with a strong pawn chain."),
    ("King's Indian", "1.d4 Nf6 2.c4 g6", "Let White build a centre, then strike."),
]


# ----------------------------------------------------------------------------
# UI helpers
# ----------------------------------------------------------------------------
def make_background(h):
    small = pygame.Surface((W // 10, h // 10), pygame.SRCALPHA)
    small.fill((20, 18, 19, 255))
    sw, sh = small.get_size()
    blobs = [((int(sw * .2), int(sh * .08)), 16, (120, 60, 30)),
             ((int(sw * .85), int(sh * .15)), 14, (95, 50, 28)),
             ((int(sw * .5), int(sh * .75)), 15, (35, 60, 100)),
             ((int(sw * .1), int(sh * .6)), 12, (90, 35, 40)),
             ((int(sw * .9), int(sh * .5)), 12, (60, 40, 30))]
    for c, r, col in blobs:
        pygame.draw.circle(small, col, c, r)
    bg = pygame.transform.smoothscale(small, (max(2, W // 30), max(2, h // 30)))
    bg = pygame.transform.smoothscale(bg, (W, h))
    shade = pygame.Surface((W, h), pygame.SRCALPHA)
    shade.fill((0, 0, 0, 120))
    bg.blit(shade, (0, 0))
    return bg


def text(surf, s, f, color, pos, anchor="topleft"):
    img = f.render(s, True, color)
    rect = img.get_rect()
    setattr(rect, anchor, pos)
    surf.blit(img, rect)
    return rect


def glass(surf, rect, alpha=28, border=None, width=2, radius=0):
    layer = pygame.Surface(rect.size, pygame.SRCALPHA)
    pygame.draw.rect(layer, (255, 255, 255, alpha), layer.get_rect(), border_radius=radius)
    surf.blit(layer, rect.topleft)
    if border:
        pygame.draw.rect(surf, border, rect, width, border_radius=radius)


def fmt_time(seconds):
    seconds = max(0, int(math.ceil(seconds)))
    return f"{seconds // 60:02d}:{seconds % 60:02d}"


def icon_home(surf, cx, cy, col):
    pygame.draw.polygon(surf, col, [(cx - 13, cy), (cx, cy - 12), (cx + 13, cy)])
    pygame.draw.rect(surf, col, (cx - 9, cy, 18, 12))
    pygame.draw.rect(surf, (40, 38, 38), (cx - 3, cy + 4, 6, 8))


def icon_restart(surf, cx, cy, col):
    pygame.draw.arc(surf, col, (cx - 11, cy - 11, 22, 22), 0.5, 5.6, 3)
    pygame.draw.polygon(surf, col, [(cx + 2, cy - 17), (cx + 2, cy - 5), (cx + 12, cy - 11)])


def icon_play(surf, cx, cy, col):
    pygame.draw.polygon(surf, col, [(cx - 8, cy - 12), (cx - 8, cy + 12), (cx + 12, cy)])


def icon_pause(surf, cx, cy, col):
    pygame.draw.rect(surf, col, (cx - 9, cy - 11, 7, 22))
    pygame.draw.rect(surf, col, (cx + 3, cy - 11, 7, 22))


# overlay surfaces
OV_SELECT = pygame.Surface((SQ, SQ), pygame.SRCALPHA)
OV_SELECT.fill((80, 200, 90, 130))
OV_LAST = pygame.Surface((SQ, SQ), pygame.SRCALPHA)
OV_LAST.fill((90, 160, 255, 85))
OV_CHECK = pygame.Surface((SQ, SQ), pygame.SRCALPHA)
OV_CHECK.fill((230, 50, 50, 150))
DOT = pygame.Surface((SQ, SQ), pygame.SRCALPHA)
pygame.draw.circle(DOT, (60, 190, 90, 200), (SQ // 2, SQ // 2), 9)
RING = pygame.Surface((SQ, SQ), pygame.SRCALPHA)
pygame.draw.circle(RING, (60, 190, 90, 220), (SQ // 2, SQ // 2), SQ // 2 - 3, 5)


# ----------------------------------------------------------------------------
# Layout (recomputed from the canvas height so it fits tall and short phones)
# ----------------------------------------------------------------------------
LEVELS = [("Easy", chess.PAWN), ("Medium", chess.KNIGHT), ("Hard", chess.QUEEN)]
TABS = ["Settings", "Book", "Statistics"]


def compute_layout(H):
    L = SimpleNamespace()
    # --- menu ---
    oy = max(0, int((H - 860) * 0.4))
    L.m_oy = oy
    L.tabs = [pygame.Rect(i * 180, 40 + oy, 180, 50) for i in range(3)]
    L.cards = [pygame.Rect(20 + i * 175, 130 + oy, 160, 230) for i in range(3)]
    L.time = pygame.Rect(150, 400 + oy, 260, 52)
    L.sound = pygame.Rect(150, 462 + oy, 260, 52)
    L.start = pygame.Rect(120, 560 + oy, 300, 68)
    L.resume = pygame.Rect(120, 644 + oy, 300, 54)
    # --- game ---
    extra = max(0, H - 880)
    L.opp_y = 40 + int(extra * 0.35)
    L.board_x = (W - 8 * SQ) // 2 + 6
    L.board_y = L.opp_y + 92
    L.me_y = L.board_y + 8 * SQ + 34
    L.status_y = L.me_y + 76 + 24
    btn_y = H - 76 - 26
    L.buttons = [pygame.Rect(20 + i * 170, btn_y, 160, 76) for i in range(3)]
    L.newgame = pygame.Rect(W // 2 - 100, L.board_y + 4 * SQ + 40, 200, 56)
    return L


# ----------------------------------------------------------------------------
# Application
# ----------------------------------------------------------------------------
class App:
    def __init__(self, display):
        self.display = display
        self.state = "menu"
        self.tab = 0
        self.level = "Medium"
        self.timed = True
        self.sound = True
        self.game = None
        self.stats = load_stats()
        self.recorded = False
        self.mouse = (-1, -1)
        self.relayout()
        init_sounds()

    def relayout(self):
        self.H = self.display.H
        self.L = compute_layout(self.H)
        self.bg = make_background(self.H)

    # --- helpers ---
    def play_sound(self, name):
        if self.sound and name in SOUNDS:
            SOUNDS[name].play()

    def new_game(self):
        self.game = Game(self.level, self.timed)
        self.recorded = False
        self.state = "game"

    def record_result(self):
        g = self.game
        if g and g.over and not self.recorded and g.result_code:
            self.stats[g.result_code] += 1
            save_stats(self.stats)
            self.recorded = True

    # --- input ---
    def handle_event(self, e):
        if e.type == pygame.QUIT:
            return False
        if e.type == pygame.VIDEORESIZE:
            self.display.setup()
            self.relayout()
        elif e.type == pygame.MOUSEMOTION:
            self.mouse = self.display.to_logical(e.pos)
        elif e.type == pygame.KEYDOWN:
            back = (pygame.K_ESCAPE, getattr(pygame, "K_AC_BACK", -999))
            if e.key in back:
                if self.state == "game":
                    self.state = "menu"
                else:
                    return False
            elif self.state == "game" and e.key == pygame.K_r:
                self.new_game()
            elif self.state == "game" and e.key == pygame.K_SPACE:
                self.game.paused = not self.game.paused
        elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
            pos = self.display.to_logical(e.pos)
            self.mouse = pos
            if self.state == "menu":
                self.click_menu(pos)
            else:
                self.click_game(pos)
        return True

    def click_menu(self, pos):
        L = self.L
        for i, r in enumerate(L.tabs):
            if r.collidepoint(pos):
                self.tab = i
                self.play_sound("click")
        if self.tab != 0:
            return
        for (name, _), r in zip(LEVELS, L.cards):
            if r.collidepoint(pos):
                self.level = name
                self.play_sound("click")
        if L.time.collidepoint(pos):
            self.timed = not self.timed
            self.play_sound("click")
        if L.sound.collidepoint(pos):
            self.sound = not self.sound
            self.play_sound("click")
        if L.start.collidepoint(pos):
            self.play_sound("click")
            self.new_game()
        elif self.game and L.resume.collidepoint(pos):
            self.play_sound("click")
            self.state = "game"

    def click_game(self, pos):
        g, L = self.game, self.L
        home, restart, pause = L.buttons
        if home.collidepoint(pos):
            self.state = "menu"
            self.play_sound("click")
            return
        if restart.collidepoint(pos):
            self.new_game()
            self.play_sound("click")
            return
        if pause.collidepoint(pos):
            if not g.over:
                g.paused = not g.paused
            self.play_sound("click")
            return
        if g.over and L.newgame.collidepoint(pos):
            self.new_game()
            return
        x, y = pos
        if L.board_x <= x < L.board_x + 8 * SQ and L.board_y <= y < L.board_y + 8 * SQ:
            col = int((x - L.board_x) // SQ)
            row = int((y - L.board_y) // SQ)
            result = g.click(chess.square(col, 7 - row))
            if result:
                self.play_sound(result)

    def update(self, dt):
        if self.state == "game" and self.game:
            result = self.game.update(dt)
            if result:
                self.play_sound(result)
            self.record_result()

    # --- drawing ---
    def draw(self):
        self.surf = self.display.canvas
        self.surf.blit(self.bg, (0, 0))
        if self.state == "menu":
            self.draw_menu()
        else:
            self.draw_game()
        self.display.present()

    # menu
    def draw_menu(self):
        L, s = self.L, self.surf
        for i, (name, r) in enumerate(zip(TABS, L.tabs)):
            col = WHITE_C if i == self.tab else (125, 108, 98)
            text(s, name, F_TAB, col, r.center, "center")
        if self.tab == 0:
            self.draw_settings()
        elif self.tab == 1:
            self.draw_book()
        else:
            self.draw_stats()

    def draw_settings(self):
        L, s = self.L, self.surf
        for (name, ptype), r in zip(LEVELS, L.cards):
            glass(s, r, 30)
            if name == self.level:
                pygame.draw.rect(s, WHITE_C, r, 3)
            icon = line_piece(ptype, 130)
            s.blit(icon, icon.get_rect(center=(r.centerx, r.y + 98)))
            text(s, name, F_BIG, WHITE_C, (r.centerx, r.bottom - 26), "center")

        for rect, label, on in ((L.time, "Time", self.timed), (L.sound, "Sound", self.sound)):
            box = pygame.Rect(rect.x, rect.y + 8, 36, 36)
            pygame.draw.rect(s, WHITE_C, box, 3, border_radius=3)
            if on:
                pygame.draw.rect(s, WHITE_C, box.inflate(-8, -8), border_radius=2)
                pygame.draw.lines(s, (30, 30, 30), False,
                                  [(box.x + 9, box.y + 19), (box.x + 16, box.y + 26),
                                   (box.x + 28, box.y + 10)], 4)
            text(s, label, F_BIG, WHITE_C, (rect.x + 54, rect.centery), "midleft")
        text(s, "10 min per side" if self.timed else "No clock",
             F_SMALL, GREY, (L.time.x + 150, L.time.centery), "midleft")

        pygame.draw.rect(s, LIGHT, L.start, border_radius=8)
        icon_play(s, L.start.x + 62, L.start.centery, (30, 30, 30))
        text(s, "New Game", F_BIG, (25, 25, 25), (L.start.x + 98, L.start.centery), "midleft")

        if self.game:
            glass(s, L.resume, 28, WHITE_C, 2, 8)
            text(s, "Resume current game", F_MED, WHITE_C, L.resume.center, "center")

    def draw_book(self):
        s, y = self.surf, 120 + self.L.m_oy
        for name, moves, note in OPENINGS:
            r = pygame.Rect(20, y, 500, 96)
            glass(s, r, 26, radius=6)
            text(s, name, F_BIG, WHITE_C, (r.x + 16, r.y + 10))
            text(s, moves, F_TXT, LIGHT, (r.x + 16, r.y + 42))
            text(s, note, F_SMALL, GREY, (r.x + 16, r.y + 68))
            y += 106

    def draw_stats(self):
        s, st, oy = self.surf, self.stats, self.L.m_oy
        total = st["win"] + st["loss"] + st["draw"]
        rate = round(100 * st["win"] / total) if total else 0
        items = [("Games", total), ("Wins", st["win"]), ("Draws", st["draw"]), ("Losses", st["loss"])]
        for i, (label, val) in enumerate(items):
            r = pygame.Rect(20 + (i % 2) * 255, 130 + oy + (i // 2) * 200, 245, 185)
            glass(s, r, 28, radius=6)
            text(s, str(val), F_TITLE, WHITE_C, (r.centerx, r.y + 78), "center")
            text(s, label, F_MED, GREY, (r.centerx, r.y + 135), "center")
        text(s, f"Win rate: {rate}%", F_BIG, LIGHT, (W // 2, 580 + oy), "center")
        text(s, "Results are saved on this device", F_SMALL, DIM, (W // 2, 616 + oy), "center")

    # game
    def draw_game(self):
        g, L, s = self.game, self.L, self.surf
        self.draw_board(g)
        black_to_move = g.board.turn == chess.BLACK and not g.over
        self.draw_row(L.opp_y, f"Computer ({g.level})", g.captured(chess.WHITE), chess.WHITE,
                      g.clocks[chess.BLACK] if g.timed else None, black_to_move)
        self.draw_row(L.me_y, "You", g.captured(chess.BLACK), chess.BLACK,
                      g.clocks[chess.WHITE] if g.timed else g.elapsed,
                      (not black_to_move) and not g.over and g.timed)

        if g.over:
            status = g.result_text
        elif g.paused:
            status = "Paused"
        elif g.board.turn == chess.BLACK:
            status = "Computer is thinking..."
        elif g.board.is_check():
            status = "Check! Your move"
        else:
            status = "Your turn"
        text(s, status, F_STATUS, LIGHT, (W // 2, L.status_y), "center")

        pause_label = "Resume" if g.paused else "Pause"
        specs = [("Home", icon_home), ("Restart", icon_restart),
                 (pause_label, icon_play if g.paused else icon_pause)]
        for rect, (label, icon) in zip(L.buttons, specs):
            glass(s, rect, 30, radius=10)
            icon(s, rect.x + 34, rect.centery, WHITE_C)
            text(s, label, F_MED, WHITE_C, (rect.x + 62, rect.centery), "midleft")

        if g.paused or g.over:
            layer = pygame.Surface((8 * SQ, 8 * SQ), pygame.SRCALPHA)
            layer.fill((0, 0, 0, 170))
            s.blit(layer, (L.board_x, L.board_y))
            cx, cy = L.board_x + 4 * SQ, L.board_y + 4 * SQ
            title = "Paused" if g.paused and not g.over else g.result_text
            f = F_TITLE if F_TITLE.size(title)[0] < 8 * SQ - 20 else F_BIG
            text(s, title, f, WHITE_C, (cx, cy - 30), "center")
            if g.over:
                pygame.draw.rect(s, LIGHT, L.newgame, border_radius=8)
                text(s, "New Game", F_BIG, (25, 25, 25), L.newgame.center, "center")
            else:
                text(s, "Tap Resume to continue", F_TXT, GREY, (cx, cy + 20), "center")

    def draw_row(self, y, name, captured, cap_color, clock_value, active):
        s = self.surf
        rect = pygame.Rect(20, y, 500, 76)
        glass(s, rect, 24, radius=8)
        text(s, name, F_BIG, WHITE_C, (rect.x + 14, rect.y + 8))
        for i, ptype in enumerate(captured):
            s.blit(piece_surface(ptype, cap_color, 24), (rect.x + 12 + i * 19, rect.y + 42))
        if clock_value is not None:
            box = pygame.Rect(rect.right - 134, rect.y + 10, 124, 56)
            if active:
                pygame.draw.rect(s, LIGHT, box, border_radius=8)
                col = (25, 25, 25)
            else:
                glass(s, box, 30, radius=8)
                col = GREY
            text(s, fmt_time(clock_value), F_CLOCK, col, box.center, "center")

    def draw_board(self, g):
        L, s = self.L, self.surf
        bx, by = L.board_x, L.board_y
        pygame.draw.rect(s, GOLD, (bx - 5, by - 5, 8 * SQ + 10, 8 * SQ + 10), border_radius=3)
        king_sq = g.board.king(g.board.turn) if g.board.is_check() else None
        for row in range(8):
            for col in range(8):
                sq = chess.square(col, 7 - row)
                x, y = bx + col * SQ, by + row * SQ
                pygame.draw.rect(s, LIGHT if (row + col) % 2 == 0 else DARK, (x, y, SQ, SQ))
                if g.last_move and sq in (g.last_move.from_square, g.last_move.to_square):
                    s.blit(OV_LAST, (x, y))
                if sq == g.selected:
                    s.blit(OV_SELECT, (x, y))
                if sq == king_sq:
                    s.blit(OV_CHECK, (x, y))
                piece = g.board.piece_at(sq)
                if piece:
                    s.blit(piece_surface(piece.piece_type, piece.color, SQ - 6), (x + 3, y + 3))
                if sq in g.targets:
                    s.blit(RING if piece else DOT, (x, y))
        for i in range(8):
            text(s, "ABCDEFGH"[i], F_SMALL, LIGHT, (bx + i * SQ + SQ // 2, by + 8 * SQ + 14), "center")
            text(s, str(8 - i), F_SMALL, LIGHT, (bx - 13, by + i * SQ + SQ // 2), "center")


# ----------------------------------------------------------------------------
def main():
    display = Display()
    app = App(display)
    clock = pygame.time.Clock()
    running = True
    while running:
        dt = clock.tick(60) / 1000.0
        for event in pygame.event.get():
            if not app.handle_event(event):
                running = False
        app.update(min(dt, 0.25))
        app.draw()
    pygame.quit()
    sys.exit()


if __name__ == "__main__":
    main()
