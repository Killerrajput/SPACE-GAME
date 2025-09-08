import pygame
import time
import random
import os
import json

# ------------- Setup -------------
pygame.init()
pygame.mixer.init()

WIDTH, HEIGHT = 800, 800
WIN = pygame.display.set_mode((WIDTH, HEIGHT))
pygame.display.set_caption("Space BAR")

FONT = pygame.font.SysFont("Comic Sans MS", 36)
SMALL = pygame.font.SysFont("Comic Sans MS", 24)
BIG = pygame.font.SysFont("Comic Sans MS", 64)

CLOCK = pygame.time.Clock()
FPS = 60

# ------------- Helpers -------------
ASSET_DIR = "."
SETTINGS_FILE = "settings.json"
HIGHSCORE_FILE = "highscore.txt"

def safe_image(name, size=None, color=(40,40,40)):
    path = os.path.join(ASSET_DIR, name)
    if os.path.exists(path):
        img = pygame.image.load(path).convert_alpha()
        if size: img = pygame.transform.smoothscale(img, size)
        return img
    # fallback placeholder
    surf = pygame.Surface(size or (64,64), pygame.SRCALPHA)
    surf.fill(color)
    pygame.draw.rect(surf, (100,100,100), surf.get_rect(), 3)
    return surf

def safe_sound(name):
    path = os.path.join(ASSET_DIR, name)
    if os.path.exists(path):
        try:
            return pygame.mixer.Sound(path)
        except pygame.error:
            return None
    return None

def load_music(name):
    path = os.path.join(ASSET_DIR, name)
    if os.path.exists(path):
        try:
            pygame.mixer.music.load(path)
            return True
        except pygame.error:
            return False
    return False

def load_settings():
    if os.path.exists(SETTINGS_FILE):
        with open(SETTINGS_FILE, "r") as f:
            return json.load(f)
    # defaults
    return {
        "music_volume": 0.5,
        "controls": {
            "left": "K_LEFT",
            "right": "K_RIGHT",
            "fire": "K_SPACE"
        }
    }

def save_settings(s):
    with open(SETTINGS_FILE, "w") as f:
        json.dump(s, f, indent=2)

def key_from_name(name):
    return getattr(pygame, name, pygame.K_SPACE)

def key_to_name(k):
    for attr in dir(pygame):
        if attr.startswith("K_") and getattr(pygame, attr) == k:
            return attr
    return "K_SPACE"

def load_highscore():
    if os.path.exists(HIGHSCORE_FILE):
        with open(HIGHSCORE_FILE, "r") as f:
            try:
                return int(f.read().strip())
            except:
                return 0
    return 0

def save_highscore(score):
    with open(HIGHSCORE_FILE, "w") as f:
        f.write(str(score))

# ------------- Assets -------------
BG = safe_image("space.png", (WIDTH, HEIGHT))
SPACESHIP = safe_image("spaceship.png", (50, 50))
ASTEROID_IMG = safe_image("asteroid.png", (50, 50))

SND_LASER = safe_sound("laser.wav")
SND_HIT = safe_sound("hit.wav")
SND_DAMAGE = safe_sound("damage.wav")

SETTINGS = load_settings()
MUSIC_LOADED = load_music("music.mp3")
pygame.mixer.music.set_volume(SETTINGS["music_volume"])
if MUSIC_LOADED:
    pygame.mixer.music.play(-1)

# ------------- UI Widgets -------------
class Button:
    def __init__(self, rect, text, onclick=None):
        self.rect = pygame.Rect(rect)
        self.text = text
        self.onclick = onclick

    def draw(self, surf):
        mouse = pygame.mouse.get_pos()
        hovered = self.rect.collidepoint(mouse)
        pygame.draw.rect(surf, (70,70,90) if hovered else (50,50,70), self.rect, border_radius=10)
        pygame.draw.rect(surf, (160,160,200), self.rect, 2, border_radius=10)
        label = FONT.render(self.text, True, (255,255,255))
        surf.blit(label, (self.rect.centerx - label.get_width()//2,
                          self.rect.centery - label.get_height()//2))

    def handle(self, event):
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self.rect.collidepoint(event.pos) and self.onclick:
                self.onclick()

class Slider:
    def __init__(self, rect, value=0.5):
        self.rect = pygame.Rect(rect)
        self.value = max(0.0, min(1.0, value))

    def draw(self, surf):
        track = self.rect.inflate(0, -self.rect.height//2)
        pygame.draw.rect(surf, (100,100,120), track, border_radius=6)
        knob_x = track.x + int(self.value * (track.width))
        knob = pygame.Rect(0,0,18, self.rect.height)
        knob.center = (knob_x, self.rect.centery)
        pygame.draw.rect(surf, (220,220,255), knob, border_radius=8)

    def handle(self, event):
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and self.rect.collidepoint(event.pos):
            self._update_value(event.pos[0])
        elif event.type == pygame.MOUSEMOTION and event.buttons[0] and self.rect.collidepoint(event.pos):
            self._update_value(event.pos[0])

    def _update_value(self, mx):
        track = self.rect.inflate(0, -self.rect.height//2)
        tmin, tmax = track.left, track.right
        self.value = 0.0 if tmax == tmin else (mx - tmin) / (tmax - tmin)
        self.value = max(0.0, min(1.0, self.value))

# ------------- Game State -------------
STATE_MENU = "menu"
STATE_PLAY = "play"
STATE_PAUSE = "pause"
STATE_SETTINGS = "settings"
STATE_GAMEOVER = "gameover"

state = STATE_MENU

# Controls mapping
controls = SETTINGS["controls"]
KEY_LEFT = key_from_name(controls["left"])
KEY_RIGHT = key_from_name(controls["right"])
KEY_FIRE = key_from_name(controls["fire"])

# Gameplay vars
SPACESHIP_VEL = 6
ASTEROID_BASE_VEL = 4
LASER_VEL = 12
SPAWN_MS = 1100
MAX_ASTEROIDS = 12
LIVES = 3

def new_game():
    global score, lives, asteroids, lasers, spaceship_rect, game_over, start_time
    score = 0
    lives = LIVES
    asteroids = []
    lasers = []
    spaceship_rect = SPACESHIP.get_rect(center=(WIDTH//2, HEIGHT-70))
    game_over = False
    start_time = time.time()

new_game()
high_score = load_highscore()

# UI instances
music_slider = Slider((WIDTH//2 - 150, HEIGHT//2, 300, 28), SETTINGS["music_volume"])

remap_key_waiting = None  # "left" | "right" | "fire" when waiting for a new key

def spawn_asteroid():
    x = random.randint(0, WIDTH - ASTEROID_IMG.get_width())
    return ASTEROID_IMG.get_rect(topleft=(x, -ASTEROID_IMG.get_height()))

asteroids = []
lasers = []
next_spawn = pygame.time.get_ticks() + SPAWN_MS

# Buttons (callbacks change state)
def go_play():
    global state
    if state in (STATE_MENU, STATE_GAMEOVER):
        new_game()
    state = STATE_PLAY

def go_settings():
    global state
    state = STATE_SETTINGS

def go_menu():
    global state
    state = STATE_MENU

btn_play = Button((WIDTH//2 - 120, HEIGHT//2 - 20, 240, 50), "New Game", go_play)
btn_settings = Button((WIDTH//2 - 120, HEIGHT//2 + 50, 240, 50), "Settings", go_settings)
btn_quit = Button((WIDTH//2 - 120, HEIGHT//2 + 120, 240, 50), "Quit", lambda: pygame.event.post(pygame.event.Event(pygame.QUIT)))

btn_resume = Button((WIDTH//2 - 120, HEIGHT//2 - 20, 240, 50), "Continue", lambda: set_state(STATE_PLAY:=STATE_PLAY))  # trick to reuse
# We'll override handler below to avoid Python rebinding confusion

def set_state(new_state):
    global state
    state = new_state

btn_resume = Button((WIDTH//2 - 120, HEIGHT//2 - 20, 240, 50), "Continue", lambda: set_state(STATE_PLAY))
btn_pause_settings = Button((WIDTH//2 - 120, HEIGHT//2 + 50, 240, 50), "Settings", go_settings)
btn_pause_menu = Button((WIDTH//2 - 120, HEIGHT//2 + 120, 240, 50), "Main Menu", go_menu)

btn_back_menu = Button((40, HEIGHT-80, 160, 40), "Back", go_menu)

def fire_laser():
    rect = pygame.Rect(spaceship_rect.centerx - 2, spaceship_rect.top - 16, 4, 22)
    lasers.append(rect)
    if SND_LASER: SND_LASER.play()

# ------------- Draw Screens -------------
def draw_hud(elapsed, asteroid_speed):
    s = FONT.render(f"Score: {score}", True, (255,255,255))
    l = FONT.render(f"Lives: {lives}", True, (255,255,255))
    h = FONT.render(f"High: {high_score}", True, (255,255,255))
    v = SMALL.render(f"Speed: {asteroid_speed:.1f}  Time: {elapsed:.1f}s", True, (200,200,220))
    WIN.blit(s, (12, 10))
    WIN.blit(l, (12, 52))
    WIN.blit(h, (12, 94))
    WIN.blit(v, (12, 140))

def draw_menu():
    WIN.blit(BG, (0,0))
    title = BIG.render("Space BAR", True, (255,255,255))
    WIN.blit(title, (WIDTH//2 - title.get_width()//2, 150))
    btn_play.draw(WIN); btn_settings.draw(WIN); btn_quit.draw(WIN)
    pygame.display.flip()

def draw_pause():
    dark = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
    dark.fill((0,0,0,160))
    WIN.blit(dark, (0,0))
    label = BIG.render("Paused", True, (255,255,255))
    WIN.blit(label, (WIDTH//2 - label.get_width()//2, 180))
    btn_resume.draw(WIN); btn_pause_settings.draw(WIN); btn_pause_menu.draw(WIN)
    pygame.display.flip()

def draw_settings():
    WIN.blit(BG, (0,0))
    label = BIG.render("Settings", True, (255,255,255))
    WIN.blit(label, (WIDTH//2 - label.get_width()//2, 120))

    # Music volume
    WIN.blit(FONT.render("Music Volume", True, (255,255,255)), (WIDTH//2 - 150, HEIGHT//2 - 40))
    music_slider.draw(WIN)
    vol_txt = SMALL.render(f"{int(music_slider.value*100)}%", True, (230,230,230))
    WIN.blit(vol_txt, (WIDTH//2 + 160, HEIGHT//2 - 6))

    # Controls
    WIN.blit(FONT.render("Controls", True, (255,255,255)), (WIDTH//2 - 60, HEIGHT//2 + 60))
    c = SETTINGS["controls"]
    y = HEIGHT//2 + 110
    for action in ("left", "right", "fire"):
        waiting = (remap_key_waiting == action)
        txt = f"{action.capitalize():>5}: {c[action] if not waiting else 'Press a key...'}"
        WIN.blit(SMALL.render(txt, True, (255,255,180) if waiting else (220,220,220)), (WIDTH//2 - 120, y))
        y += 34

    btn_back_menu.draw(WIN)
    pygame.display.flip()

def draw_gameover():
    dark = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
    dark.fill((0,0,0,200))
    WIN.blit(dark, (0,0))
    t1 = BIG.render("Game Over", True, (255,80,80))
    WIN.blit(t1, (WIDTH//2 - t1.get_width()//2, 220))
    t2 = FONT.render(f"Score {score}   High {high_score}", True, (255,255,255))
    WIN.blit(t2, (WIDTH//2 - t2.get_width()//2, 300))
    t3 = SMALL.render("Press N for New Game, M for Menu", True, (230,230,230))
    WIN.blit(t3, (WIDTH//2 - t3.get_width()//2, 360))
    pygame.display.flip()

# ------------- Main Loop -------------
run = True
while run:
    dt = CLOCK.tick(FPS) / 1000.0
    now_ms = pygame.time.get_ticks()

    # ------- Events -------
    for event in pygame.event.get():
        if event.type == pygame.QUIT:
            run = False

        # Global key shortcuts
        if event.type == pygame.KEYDOWN:
            if state == STATE_PLAY and event.key == pygame.K_ESCAPE:
                state = STATE_PAUSE
            elif state in (STATE_MENU, STATE_PAUSE, STATE_SETTINGS, STATE_GAMEOVER) and event.key == pygame.K_ESCAPE:
                state = STATE_MENU

        # Menus
        if state == STATE_MENU:
            btn_play.handle(event); btn_settings.handle(event); btn_quit.handle(event)

        elif state == STATE_PAUSE:
            btn_resume.handle(event); btn_pause_settings.handle(event); btn_pause_menu.handle(event)

        elif state == STATE_SETTINGS:
            # Slider and back
            music_slider.handle(event)
            pygame.mixer.music.set_volume(music_slider.value)
            SETTINGS["music_volume"] = music_slider.value

            btn_back_menu.handle(event)

            # Remap flow
            if remap_key_waiting:
                if event.type == pygame.KEYDOWN:
                    new_name = key_to_name(event.key)
                    SETTINGS["controls"][remap_key_waiting] = new_name
                    # update active keys
                    KEY_LEFT  = key_from_name(SETTINGS["controls"]["left"])
                    KEY_RIGHT = key_from_name(SETTINGS["controls"]["right"])
                    KEY_FIRE  = key_from_name(SETTINGS["controls"]["fire"])
                    remap_key_waiting = None
            else:
                if event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_1: remap_key_waiting = "left"
                    elif event.key == pygame.K_2: remap_key_waiting = "right"
                    elif event.key == pygame.K_3: remap_key_waiting = "fire"

            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                # Click on control lines to remap (simple hit areas)
                y = HEIGHT//2 + 110
                areas = {
                    "left": pygame.Rect(WIDTH//2 - 130, y, 260, 30),
                    "right": pygame.Rect(WIDTH//2 - 130, y+34, 260, 30),
                    "fire": pygame.Rect(WIDTH//2 - 130, y+68, 260, 30),
                }
                for name, rect in areas.items():
                    if rect.collidepoint(event.pos):
                        remap_key_waiting = name

        elif state == STATE_PLAY:
            if event.type == pygame.KEYDOWN and event.key == KEY_FIRE:
                fire_laser()

        # End events

    # ------- Update & Draw -------
    if state == STATE_MENU:
        draw_menu()
        continue

    if state == STATE_SETTINGS:
        draw_settings()
        continue

    if state == STATE_PAUSE:
        draw_pause()
        continue

    # Playing
    if state == STATE_PLAY:
        elapsed = time.time() - start_time
        # Speed grows smoothly with time
        asteroid_speed = ASTEROID_BASE_VEL + 0.05 * elapsed  # tweak growth here

        # Background and player
        WIN.blit(BG, (0,0))
        WIN.blit(SPACESHIP, spaceship_rect.topleft)

        # Input
        keys = pygame.key.get_pressed()
        if keys[KEY_LEFT] and spaceship_rect.left > 0:
            spaceship_rect.x -= int(SPACESHIP_VEL)
        if keys[KEY_RIGHT] and spaceship_rect.right < WIDTH:
            spaceship_rect.x += int(SPACESHIP_VEL)

        # Spawn asteroids
        if now_ms >= next_spawn and len(asteroids) < MAX_ASTEROIDS:
            asteroids.append(spawn_asteroid())
            next_spawn = now_ms + SPAWN_MS

        # Move asteroids
        for a in asteroids[:]:
            a.y += asteroid_speed
            if a.top > HEIGHT:
                asteroids.remove(a)
                score += 1
            elif a.colliderect(spaceship_rect):
                asteroids.remove(a)
                lives -= 1
                if SND_DAMAGE: SND_DAMAGE.play()
                if lives <= 0:
                    # game over
                    if score > high_score:
                        high_score = score
                        save_highscore(high_score)
                    state = STATE_GAMEOVER

        # Move lasers
        for l in lasers[:]:
            l.y -= LASER_VEL
            if l.bottom < 0:
                lasers.remove(l)
                continue
            # collisions
            hit_any = False
            for a in asteroids[:]:
                if l.colliderect(a):
                    if SND_HIT: SND_HIT.play()
                    try:
                        asteroids.remove(a)
                    except ValueError:
                        pass
                    hit_any = True
                    score += 5
                    break
            if hit_any and l in lasers:
                lasers.remove(l)

        # Draw asteroids and lasers
        for a in asteroids:
            WIN.blit(ASTEROID_IMG, a.topleft)
        for l in lasers:
            pygame.draw.rect(WIN, (80,255,120), l)

        draw_hud(elapsed, asteroid_speed)
        pygame.display.flip()
        continue

    if state == STATE_GAMEOVER:
        draw_gameover()
        # simple key shortcuts
        keys = pygame.key.get_pressed()
        if keys[pygame.K_n]:
            new_game()
            state = STATE_PLAY
        elif keys[pygame.K_m]:
            state = STATE_MENU

# on exit
save_settings(SETTINGS)
pygame.quit()
