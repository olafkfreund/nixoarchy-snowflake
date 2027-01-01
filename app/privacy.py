# Vendored from ai-mirror 704616b, src/ai_mirror/privacy.py
# MIT License
#
# Copyright (c) 2026 itchyfeetleech
# Copyright (c) 2026 Olaf K-Freund
#
# Permission is hereby granted, free of charge, to any person obtaining a copy
# of this software and associated documentation files (the "Software"), to deal
# in the Software without restriction, including without limitation the rights
# to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
# copies of the Software, and to permit persons to whom the Software is
# furnished to do so, subject to the following conditions:
#
# The above copyright notice and this permission notice shall be included in all
# copies or substantial portions of the Software.
#
# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
# IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
# FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
# AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
# LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
# OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
# SOFTWARE.
"""Windows whose contents must never reach a capture.

Seeded from omarchy-hermes-companion (MIT, Philippe Sthely),
daemon/perception.py, which solves the same problem for an always-on
screen-watcher. Its lists are a good floor; the rectangle logic here is not
its, because it only ever captures the focused window and `screenshot` takes a
region or a whole output.

**This is a heuristic.** It matches on window class and title, so it misses
things and it misfires. Nothing here makes a screen safe to photograph.
"""
from __future__ import annotations

import re

# (category, pattern). The category is what a refusal is allowed to say. The
# pattern is never reported: on this desktop window titles carry an inbox
# count, an email address and what is being watched, so quoting the thing we
# refused would leak it.
#
# Class and title are both tested because neither alone is enough. Measured
# here, a Gmail window reports class `chrome-<extension id>-Profile_4`, which
# identifies nothing; `pinentry` and `gcr-prompter` have generic titles and are
# identified only by class.
SENSITIVE = (
    ('a password manager',
     r'1password|bitwarden|keepass|keepassxc|proton.?pass|gnome-keyring|seahorse'),
    ('a credential prompt',
     r'polkit|pinentry|gcr-prompter|kwalletd|hyprlock|omarchy-lock|swaylock'),
    ('a private browsing window',
     r'private browsing|incognito|inprivate|private window|navigation priv'),
    ('a credential or one-time code',
     r'password|passcode|2fa|one-time|\botp\b'),
    ('a banking or payment page',
     r'\bbank\b|banque|revolut|paypal|stripe dashboard|credit card|carte bancaire'),
)


PROMPT = SENSITIVE[1][0]


def kind(cls: str, title: str) -> str | None:
    """What kind of private thing this window is, or None.

    Returns a category from SENSITIVE and never the text it matched on.
    """
    haystack = f'{cls}\n{title}'
    for category, pattern in SENSITIVE:
        if re.search(pattern, haystack, re.I):
            return category
    return None


def of(win: dict) -> str | None:
    """The verdict host.windows() took on the full title, which the row may no longer hold."""
    if 'private' in win:
        return win['private']
    return kind(str(win.get('class') or ''), str(win.get('title') or ''))


def covering(rect, windows, visible) -> list[dict]:
    """Windows from `windows` that lie inside `rect` and are on screen.

    `rect` is (x, y, w, h) in global layout pixels. The unit is the rectangle,
    not the focused window: `screenshot` takes a region or a whole output, so a
    password manager BESIDE the thing being captured is inside the frame and is
    exactly the case worth catching.

    Pure, so it can be tested without a compositor.
    """
    x, y, w, h = rect
    found = []
    for win in windows:
        if win.get('workspace') is not None and str(win['workspace']) not in visible:
            continue
        try:
            wx, wy = win['at']
            ww, wh = win['size']
        except (KeyError, TypeError, ValueError):
            continue
        if wx < x + w and x < wx + ww and wy < y + h and y < wy + wh:
            found.append(win)
    return found


def refuse(rect, windows, visible) -> str | None:
    """Why this rectangle must not be captured, or None."""
    for win in covering(rect, windows, visible):
        found = of(win)
        if found:
            return (f'{found} is visible in that area, so nothing was captured. Capture a '
                    'specific region that excludes it, or ask the user to close it. This '
                    'matches on window class and title, so it misses things and it misfires.')
    return None


def overlaps(a, b):
    x, y, w, h = a
    u, v, s, t = b
    return x < u+s and u < x+w and y < v+t and v < y+h


def maskable(area, windows, focus, cursor):
    """Visible private boxes in global pixels, or a title-free refusal."""
    boxes = []
    for win in windows:
        if not of(win):
            continue
        try:
            x, y = win['at']
            w, h = win['size']
            box = [x, y, w, h]
            if any(type(n) is not int for n in box) or min(w, h) <= 0:
                raise ValueError
        except (KeyError, TypeError, ValueError):
            return 'private window geometry is unknown'
        if not overlaps(area, box):
            continue
        if (win.get('floating') is not False or win.get('pinned') is not False
                or win.get('fullscreen') != 0 or not win.get('address') or focus == win['address']
                or cursor is None or overlaps(box, [*cursor, 1, 1])):
            return 'private window cannot be safely masked'
        boxes.append(box)
    return sorted(boxes)


# Only what follows is local additions to the vendored body.
def visible(clients, monitors):
    """Normalise compositor data before allowing a rectangle to be captured."""
    if not isinstance(monitors, list) or not monitors or not isinstance(clients, list):
        raise ValueError('unknown desktop')
    names = set()
    for monitor in monitors:
        active = monitor['activeWorkspace']['name']
        special = monitor['specialWorkspace']['name']
        if not isinstance(active, str) or not active or not isinstance(special, str):
            raise ValueError('unknown workspace')
        names.add(active)
        if special:
            names.add(special)
    rows = []
    for w in clients:
        if type(w['mapped']) is not bool or type(w['pinned']) is not bool:
            raise ValueError('unknown window visibility')
        if not w['mapped']:
            continue
        workspace = w['workspace']['name']
        if not isinstance(workspace, str) or not workspace:
            raise ValueError('unknown workspace')
        if workspace not in names and not w['pinned']:
            continue
        x, y = w['at']
        width, height = w['size']
        if (any(type(v) is not int for v in (x, y, width, height)) or min(width, height) <= 0
                or not all(isinstance(w[k], str) for k in ('class', 'title', 'initialClass', 'initialTitle', 'address'))
                or not w['address']):
            raise ValueError('unknown window')
        private = kind(w['class'], w['title']) or kind(w['initialClass'], w['initialTitle'])
        rows.append(dict(at=[x, y], size=[width, height], address=w['address'], private=private))
    return rows, names


def private_windows(clients):
    """{address: kind} of every open private window, on any workspace. A prompt is a prompt, also one that names a password manager."""
    found = {}
    for w in clients:
        names = [str(w.get(k)) for k in ('class', 'title', 'initialClass', 'initialTitle')]
        what = PROMPT if re.search(SENSITIVE[1][1], '\n'.join(names), re.I) else kind(*names[:2]) or kind(*names[2:])
        if what and w.get('mapped'):
            found[str(w.get('address'))] = what
    return found


def hidden_enough(rect, win, what):
    """May this window, drawn black by Hyprland, be in the picture? Not a prompt you are typing in, nor a picture that is all black."""
    x, y, w, h = rect
    (u, v), (s, t) = win['at'], win['size']
    return what != PROMPT and not (u <= x and v <= y and x + w <= u + s and y + h <= v + t)


# The shell's own chrome (checked on the nixarchy desk with `hyprctl layers -j`) and Nixi.
# shortcut: namespaces are self-declared and the bar's xdg popups (tray menus) are not layers,
# so a client naming itself omarchy-bar, or an open tray menu, is not caught; upgrade by
# matching the shell's pid if that matters.
SHELL_LAYERS = {'omarchy-bar', 'omarchy-dock', 'omarchy-ai-mirror-frame', 'accent-hold',
                'waybar', 'nixi-companion', 'nixi-ghost'}


def visible_layers(rect, layers, monitors, toasts_clear=False):
    """Top and overlay layers over rect. The shell's notification surface is always mapped,
    so it counts as clear only when the shell says no toast or history is showing."""
    namespaces = set()
    if not isinstance(layers, dict) or not set(layers) >= {m['name'] for m in monitors}:
        raise ValueError('unknown layers')
    for output in layers.values():
        levels = output['levels']
        if not isinstance(levels, dict) or set(levels) != {'0', '1', '2', '3'}:
            raise ValueError('unknown layer levels')
        for level, surfaces in levels.items():
            if not isinstance(surfaces, list):
                raise ValueError('unknown layer level')
            for layer in surfaces:
                ns = layer['namespace']
                box = tuple(layer[k] for k in ('x', 'y', 'w', 'h'))
                if (not isinstance(ns, str) or not ns or any(type(v) is not int for v in box)
                        or min(box[2:]) <= 0):
                    raise ValueError('unknown layer')
                if level in ('2', '3') and overlaps(rect, box):
                    if ns not in SHELL_LAYERS and not (ns == 'omarchy-notifications' and toasts_clear):
                        raise RuntimeError('a notification or overlay')
                    namespaces.add(ns)
    return namespaces
