#!/usr/bin/env python3
"""List accounts you follow that do not follow you back.

Offline only. Reads an Instagram "Followers and following" JSON export
(zip or folder) in memory, never extracts it, never uses the network,
and never clicks or unfollows anything. Output is one self contained
HTML page and a CSV file. You unfollow by hand.

Usage:
    python3 -I compare.py <zip or folder> [--keep keep.txt] [--out out.html] [--force] [--batches]
"""

import argparse
import csv
import datetime as dt
import html
import io
import json
import os
import re
import sys
import zipfile

# Editable list. A username that contains any of these words goes to "Check first".
CHECK_FIRST_WORDS = [
    "tawf", "ethjkt", "ethereum", "eth", "avax", "avalanche",
    "team1", "binus", "itb", "lisk", "arbitrum", "baznas",
]

# Whole-word topic words (matched on letter runs, so "deen" does not hit "madeen").
TOPIC_WORDS = {
    "muslim", "muslima", "muslimah", "muslimin", "muslimat", "mualaf", "islam", "islami",
    "islamic", "halal", "haram", "sharia", "shariah", "syariah", "syariat", "zakat", "waqf",
    "wakaf", "infaq", "sedekah", "masjid", "mosque", "ummah", "deen", "quran", "hadith",
    "hadis", "sunnah", "fiqh", "tafsir", "ramadan", "umrah", "hajj", "haji", "pesantren",
    "ustadz", "ustad", "ustadzah", "kajian", "dakwah", "hijrah", "muamalah", "founder",
    "founders", "cofounder", "cofounders", "startup", "startups",
}

# Whole-word page and brand words. Also a last part of ".id" or ".co" after a dot or underscore.
PAGE_WORDS = {
    "store", "shop", "toko", "news", "berita", "media", "magazine",
    "majalah", "quotes", "quote", "memes", "meme", "fashion", "university", "univ", "uni",
    "event", "events", "app", "apps", "studio", "daily", "tv", "fm", "radio", "club",
    "community", "hq", "org", "gov", "foundation", "institute", "academy", "network",
    "labs", "lab", "press", "channel", "journal", "agency", "company", "inc", "corp",
    "school", "sekolah", "kampus", "yayasan", "lembaga", "komunitas",
}
# Shorter topic words that are also safe inside a longer name.
SUBSTRING_TOPIC_WORDS = {"quran", "halal", "zakat", "ummah", "islam"}
PAGE_SUFFIX_RE = re.compile(r"[._](id|co)$")

MAX_ENTRY_BYTES = 200 * 1024 * 1024
MIN_SPAN_DAYS = 180
MIN_FOLLOWERS_FOR_SPAN_CHECK = 50
MAX_TIMESTAMP = 4102444800  # 2100-01-01, anything later is treated as missing

USERNAME_RE = re.compile(r"^[a-z0-9._]{1,30}$")
HREF_RE = re.compile(r"instagram\.com/(?:_u/)?([^/?#\s\"'<>]+)", re.IGNORECASE)
FOLLOWERS_RE = re.compile(r"^followers_(\d+)\.json$", re.IGNORECASE)
HTML_RE = re.compile(r"^(followers_\d+|followers|following)\.html$", re.IGNORECASE)
OTHER_FILES = {
    "following.json": "following",
    "recently_unfollowed_profiles.json": "recent",
    "close_friends.json": "close",
    "pending_follow_requests.json": "pending",
}
DEFAULT_OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "out.html")


class ExportError(Exception):
    """A problem the user can fix. Printed as a plain message, exit code 1."""


def base_name(path):
    """Return the last part of an archive or folder path. Never used as a file path."""
    return path.replace("\\", "/").rsplit("/", 1)[-1]


def read_limited(stream, name):
    data = stream.read(MAX_ENTRY_BYTES + 1)
    if len(data) > MAX_ENTRY_BYTES:
        raise ExportError(f"{name} is larger than the size limit, refusing to read it.")
    return data


def read_from(opener, name):
    with opener() as stream:
        return read_limited(stream, name)


def load_export(source):
    """Read the wanted files into memory.

    Returns (followers, others, html_seen) where followers maps the file
    number to bytes, others maps a short kind to bytes, and html_seen is
    True if HTML copies of the export were found.
    """
    followers = {}
    others = {}
    html_seen = False

    def take(name, opener):
        nonlocal html_seen
        if HTML_RE.match(name):
            html_seen = True
            return
        match = FOLLOWERS_RE.match(name)
        if match:
            number = int(match.group(1))
            if number not in followers:
                followers[number] = read_from(opener, name)
            return
        kind = OTHER_FILES.get(name.lower())
        if kind and kind not in others:
            others[kind] = read_from(opener, name)

    if os.path.isdir(source):
        for root, _dirs, files in os.walk(source):
            for fname in files:
                path = os.path.join(root, fname)
                if os.path.islink(path):
                    continue
                take(fname, lambda p=path: open(p, "rb"))
    elif zipfile.is_zipfile(source):
        try:
            with zipfile.ZipFile(source) as archive:
                for info in archive.infolist():
                    if info.is_dir():
                        continue
                    name = base_name(info.filename)
                    take(name, lambda i=info: archive.open(i))
        except (RuntimeError, zipfile.BadZipFile) as exc:
            raise ExportError(f"Could not read the zip file ({exc}).")
    else:
        raise ExportError(f"Export not found or not a zip or folder: {source}")
    return followers, others, html_seen


def decode_json(name, data):
    text = data.decode("utf-8-sig", errors="replace")
    if text.lstrip().startswith("<"):
        raise ExportError(
            f"{name} is HTML, not JSON. Request the export again and choose JSON format."
        )
    try:
        return json.loads(text)
    except ValueError:
        raise ExportError(f"{name} is not valid JSON.")


def entry_list(data, key):
    """Return the list of dict entries, or None if no list can be found."""
    if isinstance(data, list):
        items = data
    elif isinstance(data, dict):
        if isinstance(data.get(key), list):
            items = data[key]
        else:
            items = next((v for v in data.values() if isinstance(v, list)), None)
            if items is None:
                return None
    else:
        return None
    return [item for item in items if isinstance(item, dict)]


def to_timestamp(value):
    if isinstance(value, bool):
        return None
    if isinstance(value, str) and value.strip().isdigit():
        value = int(value.strip())
    if isinstance(value, float):
        value = int(value)
    if isinstance(value, int) and 0 < value < MAX_TIMESTAMP:
        return value
    return None


def clean_username(value):
    if not isinstance(value, str):
        return None
    candidate = value.strip().lstrip("@").lower()
    return candidate if USERNAME_RE.match(candidate) else None


def username_from_href(href):
    if not isinstance(href, str):
        return None
    match = HREF_RE.search(href)
    return clean_username(match.group(1)) if match else None


def parse_entry(item):
    """Return (username or None, follow timestamp or None) for one export entry."""
    raw = item.get("string_list_data")
    sld = [d for d in raw if isinstance(d, dict)] if isinstance(raw, list) else []

    ts = None
    for d in sld:
        ts = to_timestamp(d.get("timestamp"))
        if ts is not None:
            break
    if ts is None:
        ts = to_timestamp(item.get("timestamp"))

    for candidate in [d.get("value") for d in sld] + [item.get("title"), item.get("value")]:
        user = clean_username(candidate)
        if user:
            return user, ts
    for href in [d.get("href") for d in sld] + [item.get("href")]:
        user = username_from_href(href)
        if user:
            return user, ts
    return None, ts


def parse_people(data, key):
    """Return (dict username -> timestamp, count of entries with no valid username)."""
    items = entry_list(data, key)
    if items is None:
        return None, 0
    people = {}
    skipped = 0
    for item in items:
        user, ts = parse_entry(item)
        if user is None:
            skipped += 1
            continue
        if user not in people or (ts is not None and (people[user] is None or ts < people[user])):
            people[user] = ts
    return people, skipped


def read_keep_file(path):
    if not os.path.isfile(path):
        raise ExportError(f"Keep file not found: {path}")
    names = set()
    ignored = 0
    with open(path, encoding="utf-8", errors="replace") as fh:
        for line in fh:
            line = line.split("#", 1)[0].strip()
            if not line:
                continue
            user = clean_username(line)
            if user:
                names.add(user)
            else:
                ignored += 1
    return names, ignored


def fmt_date(ts):
    if ts is None:
        return "unknown"
    return dt.datetime.fromtimestamp(ts, dt.timezone.utc).strftime("%Y-%m-%d")


def sort_key(item):
    user, ts = item
    return (ts is None, ts or 0, user)


def safe_link(user):
    if not USERNAME_RE.match(user):
        raise ExportError("Internal error: refusing to build a link for an invalid name.")
    return f"https://www.instagram.com/{user}/"


def check_completeness(followers_files, followers, following, force):
    numbers = sorted(followers_files)
    if not numbers:
        raise ExportError("No followers_1.json (or similar) file found in the export.")
    expected = list(range(1, numbers[-1] + 1))
    missing = [n for n in expected if n not in followers_files]
    if missing:
        raise ExportError(
            "The followers files look incomplete. Missing followers_"
            + ", followers_".join(str(n) for n in missing)
            + ".json. Request the export again."
        )
    if not followers and following:
        raise ExportError(
            "The followers list is empty but the following list is not. The export looks cut off."
        )
    stamps = [ts for ts in followers.values() if ts is not None]
    if (
        not force
        and len(followers) >= MIN_FOLLOWERS_FOR_SPAN_CHECK
        and stamps
    ):
        span_days = (max(stamps) - min(stamps)) / 86400
        if span_days < MIN_SPAN_DAYS:
            raise ExportError(
                f"Follower dates only cover {int(span_days)} days, which looks cut off. "
                "Request the export again with the date range set to All time. "
                "To run anyway, add --force."
            )


def letter_words(user):
    return [part for part in re.split(r"[^a-z]+", user.lower()) if part]


def is_topic(user):
    """Long topic words match inside a name (samplequranclass). Short ones must be a whole word."""
    letters = re.sub(r"[^a-z]", "", user.lower())
    words = letter_words(user)
    return any(word in TOPIC_WORDS for word in words) or any(
        word in letters for word in TOPIC_WORDS
        if len(word) >= 6 or word in SUBSTRING_TOPIC_WORDS)


def is_page_or_brand(user):
    return any(word in PAGE_WORDS for word in letter_words(user)) or bool(
        PAGE_SUFFIX_RE.search(user.lower()))


def build_row(user, ts, group):
    link = html.escape(safe_link(user), quote=True)
    name = html.escape(user, quote=True)
    date_text = html.escape("Followed: " + fmt_date(ts), quote=True)
    return (
        f'<li class="row" data-user="{name}">'
        f'<div class="who"><a href="{link}" target="_blank" rel="noopener noreferrer">{name}</a>'
        f'<span class="date">{date_text}</span></div>'
        '<div class="ticks">'
        '<label><input type="checkbox" class="done"> Done</label>'
        '<label><input type="checkbox" class="inactive"> Looks inactive</label>'
        "</div></li>"
    )


def build_section(title, intro, rows, group):
    if not rows:
        body = '<p class="empty">Nothing in this group.</p>'
    else:
        body = '<ul class="rows">' + "".join(build_row(u, ts, group) for u, ts in rows) + "</ul>"
    return f'<section><h3>{html.escape(title)}</h3><p class="intro">{html.escape(intro)}</p>{body}</section>'


PAGE_CSS = """
*{box-sizing:border-box}
body{margin:0;font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;color:#1d1d1f;background:#f5f5f7;line-height:1.45}
main{max-width:760px;margin:0 auto;padding:16px}
h1{font-size:1.4rem;margin:8px 0 12px}
h2{font-size:1.3rem;margin:24px 0 0}
h3{font-size:1.05rem;margin:18px 0 4px}
.stats{display:grid;grid-template-columns:repeat(2,1fr);gap:8px;margin:12px 0}
.stat{background:#fff;border-radius:10px;padding:10px 12px}
.stat b{display:block;font-size:1.2rem}
.note{background:#fff8e1;border-radius:10px;padding:12px;font-size:.92rem}
.progress{background:#fff;border-radius:10px;padding:12px;margin:12px 0;position:sticky;top:0;z-index:2;box-shadow:0 1px 3px rgba(0,0,0,.08)}
.bar{height:10px;background:#e5e5ea;border-radius:6px;overflow:hidden;margin-top:6px}
.bar span{display:block;height:100%;width:0;background:#2e7d32}
.controls{margin:8px 0}
select{font-size:1rem;padding:10px;border-radius:8px;border:1px solid #c7c7cc;width:100%;max-width:320px}
.intro{margin:0 0 8px;color:#555;font-size:.92rem}
.rows{list-style:none;padding:0;margin:0}
.row{background:#fff;border-radius:10px;padding:10px 12px;margin-bottom:8px;display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:8px}
.row.is-done{opacity:.55}
.who a{font-weight:600;color:#0a58ca;word-break:break-all;display:inline-block;min-height:44px;line-height:44px}
.date{display:block;font-size:.85rem;color:#666}
.ticks{display:flex;flex-wrap:wrap;gap:12px}
.ticks label{display:inline-flex;align-items:center;gap:6px;min-height:44px;font-size:.95rem}
.ticks input{width:22px;height:22px}
.empty{color:#666}
[hidden]{display:none !important}
footer{margin:24px 0;color:#666;font-size:.85rem}
@media (max-width:380px){.stats{grid-template-columns:1fr}.who a{font-size:.95rem}}
"""

PAGE_JS = """
(function () {
  var rows = Array.prototype.slice.call(document.querySelectorAll('.row'));
  var filter = document.getElementById('filter');
  var bar = document.getElementById('bar');
  var text = document.getElementById('progress-text');
  var total = rows.length;
  function load(key) {
    try { return localStorage.getItem(key) === '1'; } catch (e) { return false; }
  }
  function save(key, on) {
    try {
      if (on) { localStorage.setItem(key, '1'); } else { localStorage.removeItem(key); }
    } catch (e) { /* storage blocked, the tick still works for this visit */ }
  }
  function applyFilter() {
    var mode = filter.value;
    rows.forEach(function (row) {
      var done = row.querySelector('.done').checked;
      var inactive = row.querySelector('.inactive').checked;
      var show = true;
      if (mode === 'inactive') { show = inactive; }
      if (mode === 'notdone') { show = !done; }
      row.hidden = !show;
    });
  }
  function refresh() {
    var done = 0;
    rows.forEach(function (row) {
      var on = row.querySelector('.done').checked;
      if (on) { done += 1; }
      row.classList.toggle('is-done', on);
    });
    text.textContent = done + ' of ' + total + ' done';
    bar.style.width = total ? Math.round(done / total * 100) + '%' : '0%';
    applyFilter();
  }
  rows.forEach(function (row) {
    var user = row.getAttribute('data-user');
    var done = row.querySelector('.done');
    var inactive = row.querySelector('.inactive');
    done.checked = load('igc:done:' + user);
    inactive.checked = load('igc:inactive:' + user);
    done.addEventListener('change', function () {
      save('igc:done:' + user, done.checked);
      refresh();
    });
    inactive.addEventListener('change', function () {
      save('igc:inactive:' + user, inactive.checked);
      applyFilter();
    });
  });
  filter.addEventListener('change', applyFilter);
  refresh();
})();
"""


def build_page(stats, check_rows, probably_rows, notes):
    stat_html = "".join(
        f'<div class="stat"><b>{html.escape(str(value))}</b>{html.escape(label)}</div>'
        for label, value in stats
    )
    note_html = "".join(f"<p>{html.escape(n)}</p>" for n in notes)
    sections = '<h2>Does not follow you back</h2>' + build_section(
        "Check first",
        "Names on your keep list, close friends, and names with words from the editable list. "
        "Look at these before you unfollow anyone.",
        check_rows,
        "check first",
    ) + build_section(
        "Probably unfollow",
        "Accounts that do not follow you back and are not in the check first group. "
        "Oldest follows are listed first.",
        probably_rows,
        "probably unfollow",
    )
    total = len(check_rows) + len(probably_rows)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<title>Instagram unfollow check</title>
<style>{PAGE_CSS}</style>
</head>
<body>
<main>
<h1>Instagram unfollow check</h1>
<div class="stats">{stat_html}</div>
<div class="note">
<p>This page only lists accounts. It does not open Instagram or unfollow anyone. Use the links and unfollow by hand.</p>
<p><b>Looks inactive</b> is a note you make yourself. The Instagram export does not say when other accounts last posted, so this tool cannot know who is inactive. Tick it only after you saw it on the profile.</p>
{note_html}
</div>
<div class="progress">
<div id="progress-text">0 of {total} done</div>
<div class="bar"><span id="bar"></span></div>
</div>
<div class="controls">
<label for="filter">Show</label>
<select id="filter">
<option value="all">All accounts</option>
<option value="inactive">Looks inactive only</option>
<option value="notdone">Not done yet</option>
</select>
</div>
{sections}
<footer>Progress and ticks are saved in this browser only.</footer>
</main>
<script>{PAGE_JS}</script>
</body>
</html>
"""


def write_private(path, text):
    """Write a file readable only by the owner."""
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8", newline="") as fh:
        fh.write(text)


BATCH_STORAGE_KEY = "igc-batches-v1"
BATCH_FILE_SUFFIX = "-batches.html"

BATCH_CSS = """
:root{--bg:#f5f5f7;--card:#fff;--ink:#1d1d1f;--muted:#5f5f66;--line:#c7c7cc;--link:#0a58ca;--done:#1b6e2c;--keep:#0a58ca;--skip:#5f5f66;--warn:#fff3cd;--warn-ink:#4a3800;--on:#1d1d1f;--on-ink:#fff}
@media (prefers-color-scheme: dark){:root{--bg:#000;--card:#1c1c1e;--ink:#f2f2f7;--muted:#aeaeb2;--line:#48484a;--link:#2f6fd0;--done:#237a3a;--keep:#2f6fd0;--skip:#56565c;--warn:#3a3000;--warn-ink:#ffe89a;--on:#f2f2f7;--on-ink:#1c1c1e}}
*{box-sizing:border-box}
body{margin:0;font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;font-size:16px;color:var(--ink);background:var(--bg);line-height:1.45}
main{max-width:720px;margin:0 auto;padding:12px}
h1{font-size:1.35rem;margin:6px 0 8px}
h2{font-size:1.1rem;margin:0 0 6px}
p{margin:6px 0}
.note,.warn{border-radius:10px;padding:10px 12px;font-size:.95rem}
.note{background:var(--card)}
.warn{background:var(--warn);color:var(--warn-ink)}
.stats{display:grid;grid-template-columns:repeat(2,1fr);gap:8px;margin:10px 0}
.stat{background:var(--card);border-radius:10px;padding:8px 10px;font-size:.9rem;color:var(--muted)}
.stat b{display:block;font-size:1.25rem;color:var(--ink)}
.tabs{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin:10px 0}
.tab{min-height:48px;border:1px solid var(--line);border-radius:10px;background:var(--card);color:var(--ink);font:inherit;font-size:.95rem;font-weight:600;padding:8px;cursor:pointer}
.tab.is-on{background:var(--on);color:var(--on-ink);border-color:var(--on)}
.controls{display:grid;gap:10px}
label{display:grid;gap:4px;font-size:.92rem;color:var(--muted)}
select,input[type=search],textarea{font:inherit;font-size:16px;min-height:44px;padding:8px 10px;border:1px solid var(--line);border-radius:8px;background:var(--card);color:var(--ink);width:100%}
textarea{min-height:90px}
.intro{color:var(--muted);font-size:.92rem}
.batch{list-style:none;padding:0;margin:8px 0}
.row{background:var(--card);border-radius:12px;padding:12px;margin-bottom:10px}
.open{display:flex;align-items:center;justify-content:center;min-height:52px;border-radius:10px;background:var(--link);color:#fff;font-size:1.1rem;font-weight:700;text-decoration:none;margin-bottom:8px}
.who{font-size:1.05rem;font-weight:700;word-break:break-all;margin:0}
.date{font-size:.88rem;color:var(--muted);margin:2px 0 8px}
.actions{display:grid;grid-template-columns:repeat(3,1fr);gap:8px}
.actions button{min-height:48px;border:0;border-radius:10px;color:#fff;font:inherit;font-size:1rem;font-weight:700;cursor:pointer}
.b-done{background:var(--done)}
.b-keep{background:var(--keep)}
.b-skip{background:var(--skip)}
.btn-wide{display:block;width:100%;min-height:48px;margin:8px 0;border:1px solid var(--line);border-radius:10px;background:var(--card);color:var(--ink);font:inherit;font-size:1rem;font-weight:600;cursor:pointer}
.btn-wide:disabled{opacity:.5}
.quick,.progress-tools{background:var(--card);border-radius:12px;padding:12px;margin:12px 0}
summary{min-height:44px;line-height:44px;font-weight:600;cursor:pointer}
.empty{text-align:center;color:var(--muted);padding:16px}
[hidden]{display:none !important}
footer{color:var(--muted);font-size:.85rem;margin:16px 0}
"""

BATCH_JS = """
(function () {
  "use strict";
  var KEY = "igc-batches-v1";
  var MAX_UNDO = 50;
  var USER_RE = /^[a-z0-9._]{1,30}$/;
  var DATA = [];
  var byUser = Object.create(null);
  var state = Object.create(null);
  var undoStack = [];
  var storageOk = true;
  var pool = 0;
  var TAB_POOLS = [0, 2, 1];
  var POOL_NOTES = {
    0: "Pages, brands and companies. Tap Keep if you know any of them.",
    1: "Check first accounts have their own list. They are never mixed into the batches. Look at each one before you decide.",
    2: "Look at the name first. Tap Keep if you know this person."
  };
  var batchSize = 25;
  var order = "oldest";
  var query = "";
  var el = {};

  function has(map, key) { return Object.prototype.hasOwnProperty.call(map, key); }

  function storageWorks() {
    try {
      window.localStorage.setItem("igc-probe", "1");
      window.localStorage.removeItem("igc-probe");
      return true;
    } catch (e) {
      return false;
    }
  }

  function cleanState(obj) {
    if (!obj || typeof obj !== "object") { return null; }
    var out = Object.create(null);
    Object.keys(obj).forEach(function (u) {
      var rec = obj[u];
      if (!has(byUser, u) || !rec || typeof rec !== "object") { return; }
      if (rec.s !== "done" && rec.s !== "keep" && rec.s !== "skip") { return; }
      var at = Number(rec.at);
      out[u] = { s: rec.s, at: isFinite(at) ? at : 0 };
    });
    return out;
  }

  function parseProgress(text) {
    var obj = null;
    try { obj = JSON.parse(text); } catch (e) { return null; }
    if (!obj || obj.app !== "igc-batches" || obj.v !== 1) { return null; }
    return cleanState(obj.state);
  }

  function progressText() {
    var plain = {};
    Object.keys(state).forEach(function (u) { plain[u] = state[u]; });
    return JSON.stringify({ app: "igc-batches", v: 1, state: plain });
  }

  function showNotice() {
    el.notice.textContent = "Your browser does not allow saving here. Progress lasts only until you reload this page. Tap Copy progress before you leave, and paste it back next time.";
    el.notice.hidden = false;
  }

  function save() {
    if (!storageOk) { return; }
    try {
      window.localStorage.setItem(KEY, progressText());
    } catch (e) {
      storageOk = false;
      showNotice();
    }
  }

  function applyChanges(changes, noHistory) {
    var undo = [];
    changes.forEach(function (c) {
      var prev = state[c.u];
      undo.push({ u: c.u, prev: prev ? { s: prev.s, at: prev.at } : null });
      if (c.rec) { state[c.u] = c.rec; } else { delete state[c.u]; }
    });
    if (!noHistory && undo.length) {
      undoStack.push(undo);
      if (undoStack.length > MAX_UNDO) { undoStack.shift(); }
    }
    save();
    render();
  }

  function mark(u, s) {
    applyChanges([{ u: u, rec: { s: s, at: Date.now() } }], false);
  }

  function undoLast() {
    var undo = undoStack.pop();
    if (!undo) { return; }
    var changes = undo.slice().reverse().map(function (c) {
      return { u: c.u, rec: c.prev };
    });
    applyChanges(changes, true);
  }

  function isLeft(u) {
    var s = state[u];
    return !s || s.s === "skip";
  }

  function compareName(a, b) {
    return a.u < b.u ? -1 : (a.u > b.u ? 1 : 0);
  }

  function compareRows(a, b) {
    var sa = state[a.u] && state[a.u].s === "skip" ? 1 : 0;
    var sb = state[b.u] && state[b.u].s === "skip" ? 1 : 0;
    if (sa !== sb) { return sa - sb; }
    if (a.t === null || b.t === null) {
      if (a.t === null && b.t === null) { return compareName(a, b); }
      return a.t === null ? 1 : -1;
    }
    if (a.t !== b.t) { return order === "newest" ? b.t - a.t : a.t - b.t; }
    return compareName(a, b);
  }

  function visibleRows() {
    return DATA.filter(function (r) {
      return r.g === pool && isLeft(r.u) && (!query || r.u.indexOf(query) !== -1);
    }).sort(compareRows);
  }

  function counts() {
    var start = new Date();
    start.setHours(0, 0, 0, 0);
    var startMs = start.getTime();
    var c = { done: 0, keep: 0, left: 0, today: 0, poolLeft: [0, 0, 0] };
    DATA.forEach(function (r) {
      var s = state[r.u];
      if (s && s.s === "done") {
        c.done += 1;
        if (s.at >= startMs) { c.today += 1; }
      } else if (s && s.s === "keep") {
        c.keep += 1;
      } else {
        c.left += 1;
        c.poolLeft[r.g] += 1;
      }
    });
    return c;
  }

  function fmtDate(t) {
    if (t === null) { return "unknown"; }
    return new Date(t * 1000).toISOString().slice(0, 10);
  }

  function profileUrl(u) {
    return USER_RE.test(u) ? "https://www.instagram.com/" + u + "/" : "#";
  }

  function actionButton(label, cls, onTap) {
    var b = document.createElement("button");
    b.type = "button";
    b.className = cls;
    b.textContent = label;
    b.addEventListener("click", onTap);
    return b;
  }

  function rowNode(r) {
    var li = document.createElement("li");
    li.className = "row";
    var link = document.createElement("a");
    link.className = "open";
    link.href = profileUrl(r.u);
    link.target = "_blank";
    link.rel = "noopener";
    link.textContent = "Open profile";
    var who = document.createElement("p");
    who.className = "who";
    who.textContent = "@" + r.u;
    var date = document.createElement("p");
    date.className = "date";
    date.textContent = "Followed: " + fmtDate(r.t);
    var actions = document.createElement("div");
    actions.className = "actions";
    actions.appendChild(actionButton("Done", "b-done", function () { mark(r.u, "done"); }));
    actions.appendChild(actionButton("Keep", "b-keep", function () { mark(r.u, "keep"); }));
    actions.appendChild(actionButton("Skip", "b-skip", function () { mark(r.u, "skip"); }));
    li.appendChild(link);
    li.appendChild(who);
    li.appendChild(date);
    li.appendChild(actions);
    return li;
  }

  function render() {
    var c = counts();
    el.stDone.textContent = String(c.done);
    el.stKeep.textContent = String(c.keep);
    el.stLeft.textContent = String(c.left);
    el.stToday.textContent = String(c.today);
    el.tabs[0].textContent = "Pages and brands: " + c.poolLeft[0] + " left";
    el.tabs[1].textContent = "Could be a person: " + c.poolLeft[2] + " left";
    el.tabs[2].textContent = "Check first: " + c.poolLeft[1] + " left";
    [0, 1, 2].forEach(function (i) {
      var on = pool === TAB_POOLS[i];
      el.tabs[i].className = "tab" + (on ? " is-on" : "");
      el.tabs[i].setAttribute("aria-pressed", on ? "true" : "false");
    });
    el.poolNote.textContent = POOL_NOTES[pool];
    var rows = visibleRows();
    var batch = rows.slice(0, batchSize);
    while (el.list.firstChild) { el.list.removeChild(el.list.firstChild); }
    batch.forEach(function (r) { el.list.appendChild(rowNode(r)); });
    el.showing.textContent = rows.length
      ? "Showing " + batch.length + " of " + rows.length + " left in this list."
      : "";
    el.empty.textContent = query
      ? "No account in this list matches your search."
      : "Nothing left in this list.";
    el.empty.hidden = rows.length > 0;
    el.undo.disabled = undoStack.length === 0;
  }

  function quickKeep() {
    var tokens = el.quick.value.split(/[\\s,]+/);
    var seen = Object.create(null);
    var changes = [];
    var already = 0;
    var notFound = 0;
    tokens.forEach(function (t) {
      var u = t.replace(/^@+/, "").toLowerCase();
      if (!u) { return; }
      if (seen[u]) { return; }
      seen[u] = true;
      if (!USER_RE.test(u) || !has(byUser, u)) { notFound += 1; return; }
      var s = state[u];
      if (s && (s.s === "done" || s.s === "keep")) { already += 1; return; }
      changes.push({ u: u, rec: { s: "keep", at: Date.now() } });
    });
    if (changes.length) { applyChanges(changes, false); }
    el.quickMsg.textContent = "Kept " + changes.length + ". Already done or kept: " + already
      + ". Not in your list: " + notFound + ".";
  }

  function copyProgress() {
    el.progressBox.value = progressText();
    el.progressBox.select();
    var copied = false;
    try { copied = document.execCommand("copy"); } catch (e) { copied = false; }
    el.copyMsg.textContent = copied
      ? "Copied. Keep it somewhere safe."
      : "The text is selected. Copy it by hand.";
  }

  function pasteProgress() {
    var incoming = parseProgress(el.pasteBox.value.trim());
    if (!incoming) {
      el.pasteMsg.textContent = "That text is not saved progress from this page. Nothing changed.";
      return;
    }
    var changes = [];
    Object.keys(incoming).forEach(function (u) {
      var mine = state[u];
      if (!mine || incoming[u].at > mine.at) { changes.push({ u: u, rec: incoming[u] }); }
    });
    if (!changes.length) {
      el.pasteMsg.textContent = "Nothing new in that progress.";
      return;
    }
    applyChanges(changes, false);
    el.pasteMsg.textContent = "Loaded progress. " + changes.length + " accounts updated.";
  }

  function init() {
    ["st-done", "st-keep", "st-left", "st-today", "notice", "showing", "list", "empty",
      "pool-note", "undo", "quick", "quick-go", "quick-msg", "progress-box", "copy-go",
      "copy-msg", "paste-box", "paste-go", "paste-msg", "size", "order", "search"].forEach(function (id) {
      el[id.replace(/-([a-z])/g, function (m, c) { return c.toUpperCase(); })] = document.getElementById(id);
    });
    el.tabs = [document.getElementById("tab-0"), document.getElementById("tab-1"), document.getElementById("tab-2")];
    DATA = JSON.parse(document.getElementById("data").textContent);
    DATA.forEach(function (r) { byUser[r.u] = r; });

    storageOk = storageWorks();
    if (storageOk) {
      var raw = null;
      try { raw = window.localStorage.getItem(KEY); } catch (e) { raw = null; }
      var saved = raw ? parseProgress(raw) : null;
      if (saved) { state = saved; }
    } else {
      showNotice();
    }

    el.tabs.forEach(function (tab, i) {
      tab.addEventListener("click", function () { pool = TAB_POOLS[i]; render(); });
    });
    el.size.addEventListener("change", function () {
      batchSize = parseInt(el.size.value, 10) || 25;
      render();
    });
    el.order.addEventListener("change", function () {
      order = el.order.value === "newest" ? "newest" : "oldest";
      render();
    });
    el.search.addEventListener("input", function () {
      query = el.search.value.trim().toLowerCase();
      render();
    });
    el.undo.addEventListener("click", undoLast);
    el.quickGo.addEventListener("click", quickKeep);
    el.copyGo.addEventListener("click", copyProgress);
    el.pasteGo.addEventListener("click", pasteProgress);
    render();
  }

  init();
})();
"""

BATCH_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<title>Instagram unfollow batches</title>
<style>__CSS__</style>
</head>
<body>
<main>
<h1>Instagram unfollow batches</h1>
<p class="note">Everything runs in this page only. It never opens Instagram for you and never unfollows anyone. Tap Open profile yourself, unfollow on Instagram, then come back and tap Done. Tap Keep for accounts that stay. Tap Skip to see an account again later.</p>
<noscript><p class="warn">This page needs JavaScript to show the batches.</p></noscript>
<p id="notice" class="warn" role="alert" hidden></p>
<div class="stats">
<div class="stat"><b id="st-done">0</b>Done</div>
<div class="stat"><b id="st-keep">0</b>Kept</div>
<div class="stat"><b id="st-left">0</b>Left</div>
<div class="stat"><b id="st-today">0</b>Done today</div>
</div>
<div class="tabs" role="group" aria-label="Which list">
<button type="button" id="tab-0" class="tab is-on" aria-pressed="true">Pages and brands</button>
<button type="button" id="tab-1" class="tab" aria-pressed="false">Could be a person</button>
<button type="button" id="tab-2" class="tab" aria-pressed="false">Check first</button>
</div>
<p id="pool-note" class="intro"></p>
<div class="controls">
<label>Accounts per batch
<select id="size"><option value="10">10</option><option value="25" selected>25</option><option value="50">50</option></select>
</label>
<label>Order
<select id="order"><option value="oldest">Oldest followed first</option><option value="newest">Newest followed first</option></select>
</label>
<label>Search username
<input id="search" type="search" autocomplete="off" autocapitalize="off" spellcheck="false">
</label>
</div>
<p id="showing" class="intro"></p>
<ul id="list" class="batch"></ul>
<p id="empty" class="empty" hidden></p>
<button type="button" id="undo" class="btn-wide" disabled>Undo last change</button>
<section class="quick">
<h2>Quick keep</h2>
<p>Paste usernames that must stay. They leave the batches. Commas, spaces or new lines are fine, and @ is optional.</p>
<textarea id="quick" rows="4" autocomplete="off" autocapitalize="off" spellcheck="false" aria-label="Usernames to keep"></textarea>
<button type="button" id="quick-go" class="btn-wide">Keep these</button>
<p id="quick-msg" class="intro" role="status"></p>
</section>
<details class="progress-tools">
<summary>Save or move progress</summary>
<p>Progress is saved in this browser. To move it to another browser, or keep a backup, tap Copy progress, then paste the text in the other browser.</p>
<button type="button" id="copy-go" class="btn-wide">Copy progress</button>
<textarea id="progress-box" rows="5" readonly aria-label="Progress text"></textarea>
<p id="copy-msg" class="intro" role="status"></p>
<p>To load progress, paste the text in the box below, then tap Paste progress.</p>
<textarea id="paste-box" rows="5" autocomplete="off" autocapitalize="off" spellcheck="false" aria-label="Paste progress here"></textarea>
<button type="button" id="paste-go" class="btn-wide">Paste progress</button>
<p id="paste-msg" class="intro" role="status"></p>
</details>
<footer>Progress is saved in this browser only. Nothing is sent anywhere.</footer>
</main>
<script type="application/json" id="data">__DATA__</script>
<script>__JS__</script>
</body>
</html>
"""


def batch_data_json(check_rows, probably_rows):
    """Usernames and dates as JSON for the batch page. Only valid names reach this point."""
    items = []
    for user, ts in check_rows:
        safe_link(user)
        items.append({"u": user, "t": ts, "g": 1})
    for user, ts in probably_rows:
        safe_link(user)
        group = 0 if is_page_or_brand(user) else 2
        items.append({"u": user, "t": ts, "g": group})
    text = json.dumps(items, separators=(",", ":"))
    # Keep the JSON from closing its script tag or starting markup.
    for char, escaped in (("<", "\\u003c"), (">", "\\u003e"), ("&", "\\u0026")):
        text = text.replace(char, escaped)
    return text


def build_batches_page(check_rows, probably_rows):
    return (
        BATCH_TEMPLATE.replace("__CSS__", BATCH_CSS)
        .replace("__DATA__", batch_data_json(check_rows, probably_rows))
        .replace("__JS__", BATCH_JS)
    )



def run(args):
    followers_files, others, html_seen = load_export(args.source)
    if not followers_files and not any(k in others for k in ("following",)):
        if html_seen:
            raise ExportError(
                "This export is HTML, not JSON. Request the export again and choose JSON format."
            )
        raise ExportError(
            "No followers_N.json or following.json found. "
            "Check that the export included Followers and following in JSON format."
        )
    if "following" not in others:
        if html_seen:
            raise ExportError(
                "This export is HTML, not JSON. Request the export again and choose JSON format."
            )
        raise ExportError("following.json not found in the export.")

    followers = {}
    skipped = 0
    for number in sorted(followers_files):
        name = f"followers_{number}.json"
        data = decode_json(name, followers_files[number])
        people, bad = parse_people(data, "relationships_followers")
        if people is None:
            raise ExportError(f"Could not find the followers list in {name}.")
        skipped += bad
        for user, ts in people.items():
            if user not in followers or (followers[user] is None and ts is not None):
                followers[user] = ts

    following_data = decode_json("following.json", others["following"])
    following, bad = parse_people(following_data, "relationships_following")
    if following is None:
        raise ExportError("Could not find the following list in following.json.")
    skipped += bad

    check_completeness(followers_files, followers, following, args.force)

    def optional(kind, key):
        if kind not in others:
            return None, 0
        people, bad = parse_people(decode_json(kind + ".json", others[kind]), key)
        if people is None:
            raise ExportError(f"Could not find the list in {kind}.json.")
        return people, bad

    close, bad_close = optional("close", "relationships_close_friends")
    recent, _ = optional("recent", "relationships_recently_unfollowed_profiles")
    pending, _ = optional("pending", "relationships_follow_requests_sent")
    skipped += bad_close
    close = close or {}
    recent = recent or {}
    pending = pending or {}

    keep, keep_ignored = (set(), 0)
    if args.keep:
        keep, keep_ignored = read_keep_file(args.keep)

    candidates = []
    excluded = 0
    for user, ts in following.items():
        if user in followers:
            continue
        if user in recent or user in pending:
            excluded += 1
            continue
        candidates.append((user, ts))

    check_rows = []
    probably_rows = []
    for user, ts in candidates:
        flagged = (
            user in keep
            or user in close
            or any(word in user for word in CHECK_FIRST_WORDS)
            or is_topic(user)
        )
        (check_rows if flagged else probably_rows).append((user, ts))
    check_rows.sort(key=sort_key)
    probably_rows.sort(key=sort_key)

    print(f"Followers in export:        {len(followers)}")
    print(f"Following in export:        {len(following)}")
    print(f"Not following you back:     {len(candidates)}")
    print(f"  Check first:              {len(check_rows)}")
    print(f"  Probably unfollow:        {len(probably_rows)}")
    print(f"Left out (recent or pending): {excluded}")
    print(f"Entries without a valid username (skipped): {skipped}")
    if keep_ignored:
        print(f"Keep file lines ignored (not usernames): {keep_ignored}")
    print("Counts above can be compared with your profile counts. Small differences can happen")
    print("if you followed or unfollowed someone after the export was made.")

    stats = [
        ("followers in export", len(followers)),
        ("following in export", len(following)),
        ("not following back", len(candidates)),
        ("check first", len(check_rows)),
        ("probably unfollow", len(probably_rows)),
        ("left out (recent or pending)", excluded),
    ]
    notes = [
        "Accounts are sorted by the date you followed them, oldest first. "
        "Accounts with no date in the export are at the end.",
    ]
    if args.force:
        notes.append("The cut off date check was skipped with --force.")

    page = build_page(stats, check_rows, probably_rows, notes)
    out_html = os.path.abspath(args.out)
    out_csv = os.path.splitext(out_html)[0] + ".csv"

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["username", "link", "followed_date", "group"])
    for group, rows in (("check first", check_rows), ("probably unfollow", probably_rows)):
        for user, ts in rows:
            writer.writerow([user, safe_link(user), fmt_date(ts) if ts else "", group])

    write_private(out_html, page)
    write_private(out_csv, buf.getvalue())
    print(f"Wrote: {out_html}")
    print(f"Wrote: {out_csv}")
    if args.batches:
        out_batches = os.path.splitext(out_html)[0] + BATCH_FILE_SUFFIX
        write_private(out_batches, build_batches_page(check_rows, probably_rows))
        print(f"Wrote: {out_batches}")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="List accounts you follow that do not follow you back (offline)."
    )
    parser.add_argument("source", help="Instagram export zip or an extracted folder")
    parser.add_argument("--keep", help="text file with usernames to put in Check first")
    parser.add_argument("--out", default=DEFAULT_OUT, help="HTML output path (CSV goes beside it)")
    parser.add_argument("--force", action="store_true", help="skip the cut off date check")
    parser.add_argument(
        "--batches", action="store_true",
        help="also write a batch page (out-batches.html) for unfollowing 10, 25 or 50 at a time",
    )
    args = parser.parse_args(argv)
    os.umask(0o077)
    try:
        return run(args)
    except ExportError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
