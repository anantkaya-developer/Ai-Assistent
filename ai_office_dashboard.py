"""AI Office dashboard -- the assistant drawn as an office, in one window.

The manager is the brain, every group of skills is an employee at a desk, and
a request is a job that walks from the door to a desk and back out again.

Run it with a Python that has Tk (on macOS that is the system one):

    /usr/bin/python3 ai_office_dashboard.py

Every panel redraws from its own measured size, so the whole thing survives a
small screen or a dragged window edge. Nothing here talks to the server yet:
the floor runs on its own clock so the layout can be judged with something
moving on it.
"""

import random
import tkinter as tk
from datetime import datetime

# ------------------------------------------------------------------ palette
BG = "#06101b"
PANEL = "#0a1725"
BORDER = "#1d3b56"
TEXT = "#e7f3ff"
MUTED = "#8fa8bd"
BLUE = "#16b9ff"
GREEN = "#00d084"
ORANGE = "#ff9f1c"
RED = "#ff3344"
PURPLE = "#a96cff"
CYAN = "#22d3ee"
GREY = "#80909e"

IDLE, WORKING, REVIEW, FAILED = "Idle", "Working", "Review", "Failed"
STATUS_COLOUR = {IDLE: GREY, WORKING: GREEN, REVIEW: ORANGE, FAILED: RED}

# key, label, icon, accent -- the accent is the agent's own colour, which is
# what it shows when nothing is happening to it.
AGENTS = [
    ("FILES", "Files Agent", "▣", BLUE),
    ("MUSIC", "Music Agent", "♫", PURPLE),
    ("SYSTEM", "System Agent", "⚙", GREEN),
    ("WEB", "Web Agent", "◎", CYAN),
    ("REMINDERS", "Reminders Agent", "♟", ORANGE),
    ("SCREEN", "Screen Agent", "▤", BLUE),
]

DEVICES = [
    ("Mac mini (Local)", "6 Skills", BLUE),
    ("iPhone 15 Pro", "5 Skills", CYAN),
    ("HomePod mini", "4 Skills", PURPLE),
]

TASKS = [
    ("Scan system logs & generate report",
     ["System Commands", "Diagnostics", "File Management", "Automation"]),
    ("Sort downloads into folders",
     ["File Management", "Spotlight Search", "Cleanup", "Reporting"]),
    ("Fetch the forecast and summarise",
     ["Web Search", "Parsing", "Summarising", "Caching"]),
    ("Queue tonight's playlist",
     ["Music Library", "Playback", "Queueing", "Volume"]),
    ("Read the last three messages",
     ["Messages", "Contacts", "Summarising", "Notifications"]),
]

FAILURES = [
    ("Failed to fetch data", "Connection timeout"),
    ("Skill did not answer", "Device went offline"),
    ("Permission refused", "Full Disk Access not granted"),
]


class AIOffice(tk.Tk):
    # ---------------------------------------------------------------- setup
    def __init__(self):
        tk.Tk.__init__(self)
        self.title("AI Office Control Center")
        # Ask for a big window, but never one the screen cannot show: a Dock
        # down one side takes a couple of hundred pixels with it.
        width = min(1440, self.winfo_screenwidth() - 200)
        height = min(900, self.winfo_screenheight() - 130)
        self.geometry("%dx%d" % (width, height))
        self.minsize(940, 600)
        self.configure(bg=BG)

        self.status = dict((a[0], IDLE) for a in AGENTS)
        self.status["SYSTEM"] = WORKING
        self.status["REMINDERS"] = REVIEW
        self.busy = "SYSTEM"
        self.task, self.skills = TASKS[0]
        self.progress = 63
        self.elapsed = 96
        self.jobs_done = 14
        self.failed_agent = "WEB"
        self.failure = ("Failed to fetch data", "Connection timeout", "10:20:11")
        self.log = ["10:22:01  System Agent started working",
                    "10:21:55  System scan in progress..."]

        self.build()
        self.tick()
        self.update_clock()
        # Launched from a script rather than from the Dock, the window can end
        # up behind whatever started it, or minimised. Ask for the front once.
        self.after(200, self.come_forward)

    def come_forward(self):
        self.deiconify()
        self.lift()
        self.attributes("-topmost", True)
        self.after(400, lambda: self.attributes("-topmost", False))

    # -------------------------------------------------------- drawing bits
    def card(self, parent, x, y, w, h, draw, title=None, accent=None,
             stretch=False):
        """A panel that knows how to redraw itself at whatever size it ends up.

        `draw(canvas, width, height)` is called on every resize, so nothing in
        here depends on the window being a particular size.
        """
        c = tk.Canvas(parent, bg=PANEL, highlightthickness=1,
                      highlightbackground=BORDER, bd=0)
        if stretch:
            c.place(x=x, y=y, width=w, relheight=1.0, height=-y)
        else:
            c.place(x=x, y=y, width=w, height=h)
        c.title_text, c.title_accent, c.draw = title, accent, draw
        c.bind("<Configure>", lambda e, cv=c: self.repaint(cv))
        return c

    def repaint(self, c):
        c.delete("all")
        w, h = c.winfo_width(), c.winfo_height()
        if w < 20 or h < 20:
            return
        if c.title_text:
            c.create_text(13, 16, text=c.title_text, anchor="w",
                          fill=c.title_accent or TEXT,
                          font=("Arial", 10, "bold"))
            c.create_line(0, 31, w, 31, fill=BORDER)
        c.draw(c, w, h)

    def text(self, c, x, y, s, colour=TEXT, size=10, bold=False, anchor="w"):
        return c.create_text(x, y, text=s, anchor=anchor, fill=colour,
                             font=("Arial", size, "bold" if bold else "normal"))

    def bar(self, c, x, y, w, pct, colour=GREEN, h=7):
        c.create_rectangle(x, y, x + w, y + h, fill="#11293b", outline="")
        if pct > 0:
            c.create_rectangle(x, y, x + w * pct / 100.0, y + h,
                               fill=colour, outline="")

    def label_of(self, key):
        for k, label, _icon, _accent in AGENTS:
            if k == key:
                return label
        return "Manager (Brain)"

    def icon_of(self, key):
        for k, _label, icon, _accent in AGENTS:
            if k == key:
                return icon
        return "◈"

    # --------------------------------------------------------------- layout
    def build(self):
        main = tk.Frame(self, bg=BG)
        main.pack(fill="both", expand=True, padx=10, pady=10)

        header = tk.Frame(main, bg=BG, height=34)
        header.pack(fill="x")
        header.pack_propagate(False)
        tk.Label(header, text="AI OFFICE CONTROL CENTER", bg=BG, fg=TEXT,
                 font=("Arial", 15, "bold")).pack(side="left")
        tk.Label(header, text="● Live", bg=BG, fg=GREEN,
                 font=("Arial", 10, "bold")).pack(side="right")
        self.clock = tk.Label(header, bg=BG, fg=MUTED, font=("Arial", 9))
        self.clock.pack(side="right", padx=16)

        board = tk.Frame(main, bg=BG)
        board.pack(fill="both", expand=True, pady=(7, 0))

        # The rails are packed before the middle, so the middle takes what is
        # left rather than swallowing the right-hand rail.
        self.left = tk.Frame(board, bg=BG, width=272)
        self.left.pack(side="left", fill="y", padx=(0, 7))
        self.right = tk.Frame(board, bg=BG, width=262)
        self.right.pack(side="right", fill="y", padx=(7, 0))
        self.centre = tk.Frame(board, bg=BG)
        self.centre.pack(side="left", fill="both", expand=True)

        self.build_left()
        self.build_centre()
        self.build_right()

    # ------------------------------------------------------------ left rail
    def build_left(self):
        self.mini = self.card(self.left, 0, 0, 272, 150, self.draw_overview)
        self.flow_card = self.card(self.left, 0, 156, 272, 160, self.draw_flow,
                                   "FLOW (LIVE)")
        self.staff_card = self.card(self.left, 0, 322, 272, 150,
                                    self.draw_staff, "EMPLOYEES (AGENTS)")
        self.floors_card = self.card(self.left, 0, 478, 272, 0,
                                     self.draw_floors,
                                     "OFFICE – DEVICE FLOORS", stretch=True)

    def draw_overview(self, c, w, h):
        self.text(c, 13, 16, "LIVE OFFICE (OVERVIEW)", TEXT, 10, True)
        self.text(c, w - 13, 16, "● Live", GREEN, 8, True, "e")
        c.create_line(0, 31, w, 31, fill=BORDER)
        c.create_rectangle(12, 38, w - 12, h - 46, fill="#081421",
                           outline="#23455f")
        self.draw_mini_office(c, 12, 38, w - 24, h - 84)
        self.text(c, 14, h - 34, "Task in Progress", MUTED, 9)
        self.text(c, w - 14, h - 34, "%d%%" % self.progress, TEXT, 10,
                  True, "e")
        self.bar(c, 14, h - 23, w - 28, self.progress, GREEN)
        self.text(c, w / 2.0, h - 8, "Click to open full office →", BLUE, 8,
                  True, "c")

    def draw_flow(self, c, w, h):
        steps = [
            ("1", "You", "Send Request", BLUE),
            ("2", "Manager (Brain)", "Planning & Assigning", ORANGE),
            ("3", self.label_of(self.busy), "Working on task...", GREEN),
            ("4", "Returned to Manager", "Reviewing result", TEXT),
            ("5", "Response to You", "Delivered via Main Server", CYAN),
        ]
        top = 44
        step = max(20, (h - top - 8) / 5.0)
        for i, (n, title, sub, colour) in enumerate(steps):
            y = top + i * step
            c.create_oval(12, y - 9, 30, y + 9, fill=colour, outline="")
            self.text(c, 21, y, n, BG, 8, True, "c")
            self.text(c, 40, y - 6, title, colour if n == "3" else TEXT, 9,
                      True)
            self.text(c, 40, y + 8, sub, MUTED, 8)
            if i < 4:
                c.create_line(21, y + 11, 21, y + step - 11, fill=BORDER,
                              width=2)

    def draw_staff(self, c, w, h):
        top = 46
        step = max(16, (h - top - 6) / float(len(AGENTS)))
        for i, (key, label, icon, accent) in enumerate(AGENTS):
            y = top + i * step
            state = self.status[key]
            colour = STATUS_COLOUR[state]
            self.text(c, 15, y, icon, accent if state == IDLE else colour, 11,
                      True)
            self.text(c, 38, y, label, TEXT, 9)
            self.text(c, w - 26, y, state, colour, 8, True, "e")
            c.create_oval(w - 21, y - 3, w - 15, y + 3, fill=colour,
                          outline="")

    def draw_floors(self, c, w, h):
        y = 50
        for name, skills, colour in DEVICES:
            c.create_rectangle(13, y - 12, 49, y + 18, fill="#102335",
                               outline=colour)
            self.text(c, 31, y + 3, "▦", colour, 11, True, "c")
            self.text(c, 59, y - 3, name, TEXT, 9, True)
            self.text(c, 59, y + 12, skills, MUTED, 8)
            y += 38
        c.create_rectangle(13, y - 8, w - 13, y + 12, outline=BORDER)
        self.text(c, w / 2.0, y + 2, "+ Add Device / Floor", MUTED, 8,
                  False, "c")

    # --------------------------------------------------------------- centre
    def build_centre(self):
        bar = tk.Frame(self.centre, bg=PANEL, highlightbackground=BORDER,
                       highlightthickness=1, height=30)
        bar.pack(fill="x")
        bar.pack_propagate(False)
        tk.Label(bar, text="OFFICE – FULL VIEW", bg=PANEL, fg=TEXT,
                 font=("Arial", 11, "bold")).pack(side="left", padx=10)
        for label, colour in [("● Failed", RED), ("● Review", ORANGE),
                              ("● Working", GREEN), ("● Idle", GREY)]:
            tk.Label(bar, text=label, bg=PANEL, fg=colour,
                     font=("Arial", 8, "bold")).pack(side="right", padx=6)

        self.office = tk.Canvas(self.centre, bg="#07111d", highlightthickness=1,
                                highlightbackground=BORDER)
        self.office.pack(fill="both", expand=True, pady=(6, 0))
        self.office.bind("<Configure>", lambda e: self.draw_office())

        bottom = tk.Frame(self.centre, bg=BG, height=150)
        bottom.pack(fill="x", pady=(6, 0))
        bottom.pack_propagate(False)
        self.floor_panel = self.panel(bottom, "MAC MINI – FLOOR VIEW",
                                      TEXT, self.draw_floor_panel)
        self.work_panel = self.panel(bottom, "SYSTEM AGENT – WORKING",
                                     GREEN, self.draw_work_panel)
        self.fail_panel = self.panel(bottom, "WEB AGENT – FAILED",
                                     RED, self.draw_fail_panel)

    def panel(self, parent, title, accent, draw):
        f = tk.Frame(parent, bg=PANEL, highlightbackground=BORDER,
                     highlightthickness=1)
        f.pack(side="left", fill="both", expand=True, padx=3)
        head = tk.Label(f, text=title, bg=PANEL, fg=accent,
                        font=("Arial", 9, "bold"), anchor="w")
        head.pack(fill="x", padx=8, pady=(5, 3))
        c = tk.Canvas(f, bg="#07121e", highlightthickness=0)
        c.pack(fill="both", expand=True, padx=6, pady=(0, 6))
        c.head, c.draw = head, draw
        c.bind("<Configure>", lambda e, cv=c: self.repaint_panel(cv))
        return c

    def repaint_panel(self, c):
        c.delete("all")
        w, h = c.winfo_width(), c.winfo_height()
        if w < 20 or h < 20:
            return
        c.draw(c, w, h)

    def draw_floor_panel(self, c, w, h):
        self.draw_mini_office(c, 2, 2, w - 4, h - 4)

    def draw_work_panel(self, c, w, h):
        c.head.config(text="%s – WORKING" % self.label_of(self.busy).upper(),
                      fg=GREEN)
        self.text(c, 10, 12, "CURRENT TASK", MUTED, 8, True)
        self.text(c, 10, 30, self.clip(c, self.task, w - 20, 9), TEXT, 9, True)
        self.text(c, 10, 54, "PROGRESS", MUTED, 8, True)
        self.bar(c, 10, 66, max(40, w - 60), self.progress, GREEN)
        self.text(c, w - 8, 70, "%d%%" % self.progress, GREEN, 9, True, "e")
        self.text(c, 10, 92, "TIME ELAPSED", MUTED, 8, True)
        self.text(c, 10, 110, self.clock_of(self.elapsed), TEXT, 11, True)
        self.text(c, w * 0.58, 92, "STATUS", MUTED, 8, True)
        self.text(c, w * 0.58, 110, "Working", GREEN, 10, True)

    def draw_fail_panel(self, c, w, h):
        what, why, when = self.failure
        c.head.config(text="%s – FAILED"
                           % self.label_of(self.failed_agent).upper(), fg=RED)
        self.text(c, 10, 12, "ERROR", RED, 8, True)
        self.text(c, 10, 30, self.clip(c, what, w - 20, 9), TEXT, 9, True)
        self.text(c, 10, 54, "REASON", RED, 8, True)
        self.text(c, 10, 71, self.clip(c, why, w - 20, 9), TEXT, 9)
        self.text(c, 10, 92, "TIME", RED, 8, True)
        self.text(c, 10, 110, when, TEXT, 9)
        self.text(c, w * 0.58, 92, "STATUS", RED, 8, True)
        self.text(c, w * 0.58, 110, "Failed", RED, 10, True)

    def clip(self, c, s, width, size):
        """Trim a line to whatever room the panel actually has."""
        probe = c.create_text(-999, -999, text=s, font=("Arial", size))
        while len(s) > 4:
            x1, _y1, x2, _y2 = c.bbox(probe)
            if x2 - x1 <= width:
                break
            s = s[:-2]
            c.itemconfig(probe, text=s + "…")
        out = c.itemcget(probe, "text")
        c.delete(probe)
        return out

    # -------------------------------------------------------- the office art
    def draw_mini_office(self, c, x, y, w, h):
        """The same floor as the big view, small enough to glance at."""
        if w < 40 or h < 30:
            return
        c.create_rectangle(x + 8, y + 6, x + w - 8, y + h - 6, fill="#0b1723",
                           outline="#2b4a63")
        c.create_rectangle(x + w * 0.40, y + 11, x + w * 0.60, y + h * 0.33,
                           fill="#111c27", outline=BLUE)
        span = (w - 32) / float(len(AGENTS))
        for i, (key, _label, _icon, accent) in enumerate(AGENTS):
            state = self.status[key]
            colour = STATUS_COLOUR[state] if state != IDLE else accent
            bx = x + 16 + i * span
            c.create_rectangle(bx, y + h * 0.46, bx + span - 4, y + h - 12,
                               fill="#0a151f", outline=colour,
                               width=2 if state != IDLE else 1)
            c.create_rectangle(bx + 3, y + h * 0.52, bx + span - 7,
                               y + h * 0.70, fill=colour, outline="")
        c.create_line(x + 8, y + h * 0.40, x + w - 8, y + h * 0.40,
                      fill="#22405a")

    def draw_office(self):
        c = self.office
        c.delete("all")
        w, h = c.winfo_width(), c.winfo_height()
        if w < 60 or h < 60:
            return

        c.create_polygon(24, 30, w - 24, 30, w - 10, h - 18, 10, h - 18,
                         fill="#0c1a28", outline="#39536b", width=2)
        wall = min(150, h * 0.34)
        c.create_rectangle(48, 44, w - 48, wall, fill="#101c29",
                           outline="#29465e")

        # the manager at the back
        mx, my = w / 2.0, (44 + wall) / 2.0
        half = min(105, w * 0.16)
        c.create_rectangle(mx - half, my - 26, mx + half, my + 26,
                           fill="#151e27", outline=BLUE, width=2)
        c.create_text(mx, my - 8, text="MANAGER (BRAIN)", fill=CYAN,
                      font=("Arial", 12, "bold"))
        c.create_text(mx, my + 12, text="Planning • Thinking • Assigning",
                      fill=TEXT, font=("Arial", 8))

        # server rack on the right
        sx = w - 116
        c.create_rectangle(sx, 50, sx + 58, wall - 10, fill="#071019",
                           outline="#1b6c9c", width=2)
        yy = 60
        while yy < wall - 24:
            c.create_rectangle(sx + 8, yy, sx + 50, yy + 7, fill="#0a2537",
                               outline="")
            c.create_oval(sx + 40, yy + 1, sx + 46, yy + 7, fill=BLUE,
                          outline="")
            yy += 13
        c.create_text(sx + 29, wall + 2, text="MAIN SERVER", fill=CYAN,
                      font=("Arial", 8, "bold"))

        # the numbered flow, around the room
        self.text(c, 34, 18, "①  YOU → REQUEST", BLUE, 8, True)
        c.create_line(40, 30, mx - half - 8, my - 10, fill=BLUE, width=2,
                      arrow=tk.LAST, dash=(5, 4))
        self.text(c, w - 34, 18, "⑤  RESPONSE", CYAN, 8, True, "e")
        c.create_line(mx + half + 8, my - 10, w - 60, 30, fill=CYAN, width=2,
                      arrow=tk.LAST, dash=(5, 4))

        row = wall + 52
        c.create_line(mx - 22, my + 30, mx - 22, row - 34, fill=GREEN,
                      width=3, arrow=tk.LAST, dash=(6, 4))
        self.text(c, mx - 28, (my + row) / 2.0 - 14, "ASSIGN", GREEN, 8,
                  True, "e")
        c.create_line(mx + 22, row - 34, mx + 22, my + 30, fill=ORANGE,
                      width=3, arrow=tk.LAST, dash=(6, 4))
        self.text(c, mx + 28, (my + row) / 2.0 - 14, "RETURN", ORANGE, 8,
                  True)

        # the cubicle row
        floor = h - 22
        gap = (w - 84) / float(len(AGENTS))
        wide = gap > 78
        for i, (key, _label, icon, accent) in enumerate(AGENTS):
            state = self.status[key]
            colour = STATUS_COLOUR[state]
            active = state != IDLE
            x1 = 42 + i * gap
            x2 = x1 + gap - 8
            mid = (x1 + x2) / 2.0

            c.create_rectangle(x1, row, x2, floor - 26, fill="#0b1622",
                               outline=colour if active else "#263e52",
                               width=3 if active else 1)
            if active:
                c.create_rectangle(x1 + 4, row + 4, x2 - 4, floor - 30,
                                   outline=colour)

            c.create_rectangle(x1 + 6, row - 30, x2 - 6, row - 4, fill=PANEL,
                               outline=colour if active else accent)
            c.create_text(mid, row - 22, text="%s %s" % (icon, key),
                          fill=colour if active else accent,
                          font=("Arial", 8, "bold"))
            c.create_text(mid, row - 10, text="AGENT", fill=MUTED,
                          font=("Arial", 7, "bold"))

            screens = (-1, 1) if wide else (0,)
            for side in screens:
                sw = gap * (0.30 if wide else 0.44)
                cx = mid + side * sw * 0.62
                c.create_rectangle(cx - sw / 2, row + 18, cx + sw / 2,
                                   row + 48, fill="#07111a", outline=colour)
                c.create_rectangle(cx - sw / 2 + 3, row + 21, cx + sw / 2 - 3,
                                   row + 45,
                                   fill=colour if active else "#10202d",
                                   outline="")
            c.create_rectangle(x1 + 10, row + 54, x2 - 10, row + 62,
                               fill="#0e1c28", outline="#22405a")

            c.create_oval(mid - 10, row + 72, mid + 10, row + 92,
                          fill="#202b34", outline=colour)
            c.create_rectangle(mid - 15, row + 90, mid + 15, row + 118,
                               fill="#151f28", outline=colour)

            c.create_rectangle(mid - 27, floor - 22, mid + 27, floor - 4,
                               fill="#0a1622", outline=colour)
            c.create_text(mid, floor - 13, text=state, fill=colour,
                          font=("Arial", 8, "bold"))

    # ----------------------------------------------------------- right rail
    def build_right(self):
        self.detail = self.card(self.right, 0, 0, 262, 250, self.draw_detail,
                                "TASK DETAIL (CURRENT)")
        self.card(self.right, 0, 256, 262, 92, self.draw_failure,
                  "LAST FAILURE", RED)
        self.card(self.right, 0, 354, 262, 92, self.draw_server,
                  "SERVER STATUS", CYAN)
        self.log_card = self.card(self.right, 0, 452, 262, 0, self.draw_log,
                                  "ACTIVITY LOG (LIVE)", stretch=True)

    def draw_detail(self, c, w, h):
        colour = STATUS_COLOUR[self.status[self.busy]]
        self.text(c, 16, 50, self.label_of(self.busy).upper(), colour, 11, True)
        self.text(c, 16, 70, "● %s" % self.status[self.busy], colour, 9)
        self.text(c, 16, 96, "CURRENT TASK", MUTED, 8, True)
        self.text(c, 16, 114, self.clip(c, self.task, w - 32, 9), TEXT, 9, True)
        self.bar(c, 16, 134, w - 32, self.progress, colour)
        self.text(c, w - 16, 154, "%d%%" % self.progress, colour, 9, True, "e")
        self.text(c, 16, 178, "SKILLS USED", MUTED, 8, True)
        for i, skill in enumerate(self.skills[:4]):
            self.text(c, 20, 198 + i * 17, "○  %s" % skill, TEXT, 8)
        self.text(c, 16, h - 14, "Success Rate", MUTED, 8)
        self.text(c, w - 16, h - 14, "98%", GREEN, 8, True, "e")

    def draw_failure(self, c, w, h):
        what, why, when = self.failure
        self.text(c, 16, 48, self.label_of(self.failed_agent).upper(), RED,
                  10, True)
        self.text(c, 16, 66, self.clip(c, "Reason: %s" % why, w - 50, 8),
                  MUTED, 8)
        self.text(c, 16, 82, "Time: %s" % when, MUTED, 8)
        self.text(c, w - 16, 60, "⚠", RED, 18, True, "e")

    def draw_server(self, c, w, h):
        self.text(c, 16, 48, "MAIN SERVER", GREEN, 10, True)
        self.text(c, 16, 66, "● Online", GREEN, 9)
        self.text(c, 16, 84, "Uptime: 7d 14h 22m", MUTED, 8)
        self.text(c, w - 16, 66, "CPU 32%", MUTED, 8, False, "e")
        self.text(c, w - 16, 84, "RAM 48%", MUTED, 8, False, "e")

    def draw_log(self, c, w, h):
        y = 48
        for line in self.log:
            if y > h - 10:
                break
            colour = GREEN if "finished" in line or "completed" in line \
                else RED if "failed" in line else MUTED
            self.text(c, 12, y, "•  %s" % self.clip(c, line, w - 30, 8),
                      colour, 8)
            y += 21

    # ---------------------------------------------------------------- clock
    def clock_of(self, seconds):
        return "%02d:%02d:%02d" % (seconds // 3600, seconds // 60 % 60,
                                   seconds % 60)

    def note(self, line):
        self.log.insert(0, "%s  %s" % (datetime.now().strftime("%H:%M:%S"),
                                       line))
        del self.log[12:]

    def update_clock(self):
        self.clock.config(text=datetime.now().strftime("%d %b %Y  •  %H:%M:%S"))
        self.after(1000, self.update_clock)

    def tick(self):
        """One second of office life: the job advances, and now and then it
        finishes and the next one lands on a different desk."""
        self.elapsed += 1
        self.progress = min(100, self.progress + random.randint(2, 6))

        for c in (self.mini, self.detail, self.work_panel):
            self.repaint(c) if hasattr(c, "title_text") else self.repaint_panel(c)

        if self.progress >= 100:
            self.hand_over()

        self.after(1000, self.tick)

    def hand_over(self):
        """The desk finishes, the manager reviews, the next job goes out."""
        self.jobs_done += 1
        self.note("%s finished — returned to Manager"
                  % self.label_of(self.busy))
        previous = self.busy
        self.status[previous] = REVIEW

        self.busy = random.choice([a[0] for a in AGENTS if a[0] != previous])
        for key in self.status:
            if key not in (previous, self.busy):
                self.status[key] = IDLE

        # every so often a desk fails instead, which is worth showing
        if random.random() < 0.25:
            self.failed_agent = random.choice(
                [a[0] for a in AGENTS if a[0] not in (previous, self.busy)])
            what, why = random.choice(FAILURES)
            self.failure = (what, why, datetime.now().strftime("%H:%M:%S"))
            self.status[self.failed_agent] = FAILED
            self.note("%s failed — %s" % (self.label_of(self.failed_agent),
                                          why.lower()))

        self.status[self.busy] = WORKING
        self.task, self.skills = random.choice(TASKS)
        self.progress = random.randint(4, 12)
        self.elapsed = 0
        self.note("Manager assigned → %s" % self.label_of(self.busy))

        for c in (self.mini, self.flow_card, self.staff_card, self.detail,
                  self.log_card):
            self.repaint(c)
        for c in (self.floor_panel, self.work_panel, self.fail_panel):
            self.repaint_panel(c)
        self.draw_office()


if __name__ == "__main__":
    AIOffice().mainloop()
