#!/usr/bin/env python3
"""Tests for compare.py. Uses invented usernames only. Run: python3 -I test_compare.py"""

import csv
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile

TOOL_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, TOOL_DIR)

import compare  # noqa: E402

DAY = 86400
NOW = 1767000000  # fixed reference time inside 2025 or 2026
SCRIPT = os.path.join(TOOL_DIR, "compare.py")


def follower_entry(value=None, href=None, ts=NOW, title=None):
    sld = {}
    if value is not None:
        sld["value"] = value
    if href is not None:
        sld["href"] = href
    if ts is not None:
        sld["timestamp"] = ts
    entry = {"string_list_data": [sld]}
    if title is not None:
        entry["title"] = title
    return entry


def spread_entries(count, base=NOW - 900 * DAY, prefix="spread"):
    """Make followers spread over about 900 days so the span check passes."""
    return [
        follower_entry(value=f"{prefix}.{i:03d}", ts=base + i * 15 * DAY)
        for i in range(count)
    ]


def make_zip(files):
    """files: dict path -> bytes or str. Returns zip bytes in memory."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for path, data in files.items():
            if isinstance(data, str):
                data = data.encode("utf-8")
            zf.writestr(path, data)
    return buf.getvalue()


def json_bytes(obj):
    return json.dumps(obj).encode("utf-8")


def standard_followers(entries_list, part=1):
    return json_bytes(entries_list)


def run_main(source, extra=None, out_dir=None):
    """Run compare.main in process, capturing stdout and stderr. Returns (code, out, err, out_html)."""
    import contextlib

    out_html = os.path.join(out_dir, "out.html")
    argv = [source, "--out", out_html] + (extra or [])
    so, se = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(so), contextlib.redirect_stderr(se):
        code = compare.main(argv)
    return code, so.getvalue(), se.getvalue(), out_html


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(dir=TOOL_DIR, prefix=".testrun-")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def write_zip(self, files, name="export.zip"):
        path = os.path.join(self.tmp, name)
        with open(path, "wb") as fh:
            fh.write(make_zip(files))
        return path

    def page(self):
        with open(os.path.join(self.tmp, "out.html"), encoding="utf-8") as fh:
            return fh.read()

    def csv_rows(self):
        with open(os.path.join(self.tmp, "out.csv"), encoding="utf-8", newline="") as fh:
            return list(csv.reader(fh))

    def rows_in(self, html_text, section_title):
        """Return usernames listed under a section heading."""
        start = html_text.index(f"<h3>{section_title}</h3>")
        end = html_text.find("</section>", start)
        block = html_text[start:end]
        return re.findall(r'data-user="([^"]*)"', block)


class FormatAndCountTests(Base):
    def test_format_a_list_of_objects_with_value_and_title(self):
        followers = spread_entries(60)
        followers.append(follower_entry(value="alice.test", ts=NOW - 500 * DAY))
        followers.append(follower_entry(title="bob.example", ts=NOW - 400 * DAY))
        following = {
            "relationships_following": [
                {"title": "", "string_list_data": [
                    {"href": "https://www.instagram.com/alice.test", "value": "alice.test", "timestamp": NOW - 600 * DAY}]},
                {"title": "carol.quiet", "string_list_data": [
                    {"href": "https://www.instagram.com/carol.quiet", "timestamp": NOW - 300 * DAY}]},
                {"title": "bob.example", "string_list_data": [
                    {"href": "https://www.instagram.com/bob.example", "timestamp": NOW - 200 * DAY}]},
            ]
        }
        path = self.write_zip({
            "connections/followers_and_following/followers_1.json": json_bytes(followers),
            "connections/followers_and_following/following.json": json_bytes(following),
        })
        code, out, err, out_html = run_main(path, out_dir=self.tmp)
        self.assertEqual(code, 0, err)
        self.assertIn("Followers in export:        62", out)
        self.assertIn("Following in export:        3", out)
        self.assertIn("Not following you back:     1", out)
        self.assertEqual(self.rows_in(self.page(), "Probably unfollow"), ["carol.quiet"])

    def test_format_b_object_holding_list_with_href_only_and_string_timestamps(self):
        followers = {"relationships_followers": spread_entries(55)}
        followers["relationships_followers"].append(
            follower_entry(href="https://www.instagram.com/_u/dave.hrefonly", value=None, ts=str(NOW - 450 * DAY)))
        following = {
            "relationships_following": [
                {"string_list_data": [{"href": "https://www.instagram.com/_u/dave.hrefonly", "timestamp": str(NOW - 100 * DAY)}]},
                {"string_list_data": [{"href": "https://www.instagram.com/erin.only.href/", "timestamp": NOW - 50 * DAY}]},
            ]
        }
        path = self.write_zip({
            "followers_1.json": json_bytes(followers),
            "following.json": json_bytes(following),
        })
        code, out, err, out_html = run_main(path, out_dir=self.tmp)
        self.assertEqual(code, 0, err)
        page = self.page()
        self.assertEqual(self.rows_in(page, "Probably unfollow"), ["erin.only.href"])
        self.assertNotIn("dave.hrefonly", page)

    def test_several_followers_files_are_merged(self):
        part1 = spread_entries(30, prefix="partone")
        part2 = spread_entries(30, prefix="parttwo")
        following = {"relationships_following": [
            {"title": "frank.split", "string_list_data": [{"timestamp": NOW - 10 * DAY}]},
            {"title": "partone.000", "string_list_data": [{"timestamp": NOW - 20 * DAY}]},
            {"title": "parttwo.029", "string_list_data": [{"timestamp": NOW - 30 * DAY}]},
        ]}
        path = self.write_zip({
            "followers_1.json": json_bytes(part1),
            "followers_2.json": json_bytes(part2),
            "following.json": json_bytes(following),
        })
        code, out, err, _ = run_main(path, out_dir=self.tmp)
        self.assertEqual(code, 0, err)
        self.assertIn("Followers in export:        60", out)
        self.assertEqual(self.rows_in(self.page(), "Probably unfollow"), ["frank.split"])

    def test_mixed_case_matches_as_same_account(self):
        followers = spread_entries(55)
        followers.append(follower_entry(value="Gina.Mixed", ts=NOW - 80 * DAY))
        following = {"relationships_following": [
            {"title": "gina.mixed", "string_list_data": [{"timestamp": NOW - 90 * DAY}]},
            {"title": "HANK.Upper", "string_list_data": [{"timestamp": NOW - 70 * DAY}]},
        ]}
        path = self.write_zip({"followers_1.json": json_bytes(followers), "following.json": json_bytes(following)})
        code, out, err, _ = run_main(path, out_dir=self.tmp)
        self.assertEqual(code, 0, err)
        self.assertIn("Not following you back:     1", out)
        self.assertEqual(self.rows_in(self.page(), "Probably unfollow"), ["hank.upper"])

    def test_sorted_oldest_first_and_unknown_dates_last(self):
        followers = spread_entries(55)
        following = {"relationships_following": [
            {"title": "new.follow", "string_list_data": [{"timestamp": NOW - 5 * DAY}]},
            {"title": "no.date", "string_list_data": [{}]},
            {"title": "old.follow", "string_list_data": [{"timestamp": NOW - 800 * DAY}]},
        ]}
        path = self.write_zip({"followers_1.json": json_bytes(followers), "following.json": json_bytes(following)})
        code, _, err, _ = run_main(path, out_dir=self.tmp)
        self.assertEqual(code, 0, err)
        self.assertEqual(self.rows_in(self.page(), "Probably unfollow"),
                         ["old.follow", "new.follow", "no.date"])


class GroupTests(Base):
    def test_check_first_from_keep_close_friends_and_words(self):
        followers = spread_entries(55)
        following = {"relationships_following": [
            {"title": "kept.person", "string_list_data": [{"timestamp": NOW - 9 * DAY}]},
            {"title": "close.friend", "string_list_data": [{"timestamp": NOW - 8 * DAY}]},
            {"title": "tawf_dev", "string_list_data": [{"timestamp": NOW - 7 * DAY}]},
            {"title": "ETHjkt.fan", "string_list_data": [{"timestamp": NOW - 6 * DAY}]},
            {"title": "plain.account", "string_list_data": [{"timestamp": NOW - 5 * DAY}]},
        ]}
        close = {"relationships_close_friends": [
            {"string_list_data": [{"value": "close.friend", "timestamp": NOW}]}]}
        keep_path = os.path.join(self.tmp, "keep.txt")
        with open(keep_path, "w", encoding="utf-8") as fh:
            fh.write("# keep list\n@Kept.Person\n\nnot a name with spaces\n")
        path = self.write_zip({
            "followers_1.json": json_bytes(followers),
            "following.json": json_bytes(following),
            "close_friends.json": json_bytes(close),
        })
        code, out, err, out_html = run_main(path, extra=["--keep", keep_path], out_dir=self.tmp)
        self.assertEqual(code, 0, err)
        page = self.page()
        self.assertEqual(self.rows_in(page, "Check first"),
                         ["kept.person", "close.friend", "tawf_dev", "ethjkt.fan"])
        self.assertEqual(self.rows_in(page, "Probably unfollow"), ["plain.account"])
        self.assertIn("Keep file lines ignored (not usernames): 1", out)

    def test_recent_unfollow_and_pending_are_left_out(self):
        followers = spread_entries(55)
        following = {"relationships_following": [
            {"title": "pending.one", "string_list_data": [{"timestamp": NOW}]},
            {"title": "recent.one", "string_list_data": [{"timestamp": NOW}]},
            {"title": "stays.here", "string_list_data": [{"timestamp": NOW}]},
        ]}
        pending = {"relationships_follow_requests_sent": [{"string_list_data": [{"value": "pending.one"}]}]}
        recent = {"relationships_recently_unfollowed_profiles": [{"string_list_data": [{"value": "recent.one"}]}]}
        path = self.write_zip({
            "followers_1.json": json_bytes(followers),
            "following.json": json_bytes(following),
            "pending_follow_requests.json": json_bytes(pending),
            "recently_unfollowed_profiles.json": json_bytes(recent),
        })
        code, out, err, _ = run_main(path, out_dir=self.tmp)
        self.assertEqual(code, 0, err)
        self.assertIn("Left out (recent or pending): 2", out)
        self.assertEqual(self.rows_in(self.page(), "Probably unfollow"), ["stays.here"])


class SafetyAndErrorTests(Base):
    def test_html_export_is_refused(self):
        path = self.write_zip({
            "followers_1.html": "<html><body>followers</body></html>",
            "following.html": "<html><body>following</body></html>",
        })
        code, _, err, _ = run_main(path, out_dir=self.tmp)
        self.assertEqual(code, 1)
        self.assertIn("HTML", err)

    def test_html_content_under_json_name_is_refused(self):
        path = self.write_zip({
            "followers_1.json": "<!DOCTYPE html><html></html>",
            "following.json": "<!DOCTYPE html><html></html>",
        })
        code, _, err, _ = run_main(path, out_dir=self.tmp)
        self.assertEqual(code, 1)
        self.assertIn("HTML", err)

    def test_missing_following_file_is_refused(self):
        path = self.write_zip({"followers_1.json": json_bytes(spread_entries(55))})
        code, _, err, _ = run_main(path, out_dir=self.tmp)
        self.assertEqual(code, 1)
        self.assertIn("following.json not found", err)

    def test_missing_followers_part_is_refused_as_cut_off(self):
        path = self.write_zip({
            "followers_1.json": json_bytes(spread_entries(30, prefix="a")),
            "followers_3.json": json_bytes(spread_entries(30, prefix="b")),
            "following.json": json_bytes({"relationships_following": []}),
        })
        code, _, err, _ = run_main(path, out_dir=self.tmp)
        self.assertEqual(code, 1)
        self.assertIn("followers_2.json", err)
        self.assertIn("incomplete", err)

    def test_short_date_range_is_refused_unless_forced(self):
        short = [follower_entry(value=f"short.{i:03d}", ts=NOW - i * 60) for i in range(60)]
        path = self.write_zip({
            "followers_1.json": json_bytes(short),
            "following.json": json_bytes({"relationships_following": [
                {"title": "someone.x", "string_list_data": [{"timestamp": NOW - 10 * DAY}]}]}),
        })
        code, _, err, _ = run_main(path, out_dir=self.tmp)
        self.assertEqual(code, 1)
        self.assertIn("cut off", err)
        code, out, err, _ = run_main(path, extra=["--force"], out_dir=self.tmp)
        self.assertEqual(code, 0, err)

    def test_empty_followers_with_following_is_refused(self):
        path = self.write_zip({
            "followers_1.json": json_bytes([]),
            "following.json": json_bytes({"relationships_following": [
                {"title": "someone.y", "string_list_data": [{"timestamp": NOW}]}]}),
        })
        code, _, err, _ = run_main(path, out_dir=self.tmp)
        self.assertEqual(code, 1)
        self.assertIn("cut off", err)

    def test_hostile_username_is_skipped_and_escaped_nowhere(self):
        followers = spread_entries(55)
        following = {"relationships_following": [
            {"title": "<script>alert(1)</script>", "string_list_data": [
                {"href": "https://www.instagram.com/<script>alert(1)</script>", "timestamp": NOW}]},
            {"title": "safe.one", "string_list_data": [{"timestamp": NOW}]},
            {"title": "\"><img src=x onerror=alert(1)>", "string_list_data": [{"timestamp": NOW}]},
        ]}
        path = self.write_zip({"followers_1.json": json_bytes(followers), "following.json": json_bytes(following)})
        code, out, err, _ = run_main(path, out_dir=self.tmp)
        self.assertEqual(code, 0, err)
        self.assertIn("skipped): 2", out)
        page = self.page()
        self.assertNotIn("<script>alert", page)
        self.assertNotIn("onerror", page)
        self.assertEqual(self.rows_in(page, "Probably unfollow"), ["safe.one"])
        for href in re.findall(r'href="([^"]*)"', page):
            self.assertRegex(href, r"^https://www\.instagram\.com/[a-z0-9._]{1,30}/$")

    def test_path_traversal_names_are_read_in_memory_only(self):
        escape_dir = os.path.join(self.tmp, "escape-target")
        os.makedirs(escape_dir)
        followers = spread_entries(55)
        following = {"relationships_following": [
            {"title": "trav.one", "string_list_data": [{"timestamp": NOW}]}]}
        path = self.write_zip({
            "../../escape-target/followers_1.json": json_bytes(followers),
            "/abs/path/following.json": json_bytes(following),
            "..\\..\\escape-target\\evil.txt": "should never be written",
            "../escape-target/out.html": "<p>not ours</p>",
        })
        code, out, err, _ = run_main(path, out_dir=self.tmp)
        self.assertEqual(code, 0, err)
        self.assertEqual(os.listdir(escape_dir), [])
        self.assertEqual(self.rows_in(self.page(), "Probably unfollow"), ["trav.one"])

    def test_missing_source_is_refused(self):
        code, _, err, _ = run_main(os.path.join(self.tmp, "nope.zip"), out_dir=self.tmp)
        self.assertEqual(code, 1)
        self.assertIn("Export not found", err)

    def test_oversized_entry_is_refused(self):
        original = compare.MAX_ENTRY_BYTES
        compare.MAX_ENTRY_BYTES = 100
        try:
            path = self.write_zip({"followers_1.json": "x" * 500,
                                   "following.json": json_bytes({"relationships_following": []})})
            code, _, err, _ = run_main(path, out_dir=self.tmp)
        finally:
            compare.MAX_ENTRY_BYTES = original
        self.assertEqual(code, 1)
        self.assertIn("size limit", err)


class OutputTests(Base):
    def test_page_is_self_contained_and_has_required_controls(self):
        followers = spread_entries(55)
        following = {"relationships_following": [
            {"title": "page.check", "string_list_data": [{"timestamp": NOW - 9 * DAY}]},
            {"title": "page.plain", "string_list_data": [{"timestamp": NOW - 7 * DAY}]},
        ]}
        path = self.write_zip({"followers_1.json": json_bytes(followers), "following.json": json_bytes(following)})
        code, _, err, _ = run_main(path, out_dir=self.tmp)
        self.assertEqual(code, 0, err)
        page = self.page()
        self.assertIn("<h2>Does not follow you back</h2>", page)
        self.assertIn("Check first", page)
        self.assertIn("Probably unfollow", page)
        self.assertIn("Looks inactive", page)
        self.assertIn('id="filter"', page)
        self.assertIn('value="inactive"', page)
        self.assertIn("width=device-width", page)
        self.assertIn('target="_blank"', page)
        self.assertIn("localStorage", page)
        self.assertNotRegex(page, r"<script[^>]*\bsrc=")
        self.assertNotRegex(page, r"<link[^>]*href=")
        self.assertNotRegex(page, r"<img")
        self.assertNotIn("\u2014", page)
        self.assertNotIn("\u2013", page)
        self.assertIn("cannot know who is inactive", page)
        self.assertIn('href="https://www.instagram.com/page.plain/"', page)

    def test_csv_has_four_columns_and_groups(self):
        followers = spread_entries(55)
        following = {"relationships_following": [
            {"title": "csv.check", "string_list_data": [{"timestamp": NOW - 9 * DAY}]},
            {"title": "csv.plain", "string_list_data": [{"timestamp": NOW - 7 * DAY}]},
        ]}
        path = self.write_zip({"followers_1.json": json_bytes(followers), "following.json": json_bytes(following)})
        keep_path = os.path.join(self.tmp, "keep.txt")
        with open(keep_path, "w", encoding="utf-8") as fh:
            fh.write("csv.check\n")
        code, _, err, _ = run_main(path, extra=["--keep", keep_path], out_dir=self.tmp)
        self.assertEqual(code, 0, err)
        rows = self.csv_rows()
        self.assertEqual(rows[0], ["username", "link", "followed_date", "group"])
        self.assertEqual(rows[1][0], "csv.check")
        self.assertEqual(rows[1][1], "https://www.instagram.com/csv.check/")
        self.assertEqual(rows[1][3], "check first")
        self.assertEqual(rows[2][0], "csv.plain")
        self.assertEqual(rows[2][3], "probably unfollow")
        self.assertEqual(len(rows[1]), 4)

    def test_folder_input_works_like_zip(self):
        folder = os.path.join(self.tmp, "export")
        os.makedirs(os.path.join(folder, "connections", "followers_and_following"))
        base = os.path.join(folder, "connections", "followers_and_following")
        with open(os.path.join(base, "followers_1.json"), "wb") as fh:
            fh.write(json_bytes(spread_entries(55)))
        with open(os.path.join(base, "following.json"), "wb") as fh:
            fh.write(json_bytes({"relationships_following": [
                {"title": "folder.user", "string_list_data": [{"timestamp": NOW}]}]}))
        code, out, err, _ = run_main(folder, out_dir=self.tmp)
        self.assertEqual(code, 0, err)
        self.assertEqual(self.rows_in(self.page(), "Probably unfollow"), ["folder.user"])


class CommandLineTests(Base):
    def test_command_line_isolated_mode_runs_and_reports_missing_file(self):
        path = self.write_zip({"followers_1.json": json_bytes(spread_entries(55))})
        result = subprocess.run(
            [sys.executable, "-I", SCRIPT, path, "--out", os.path.join(self.tmp, "cli.html")],
            capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, 1)
        self.assertIn("following.json not found", result.stderr)

    def test_command_line_success_writes_both_files(self):
        path = self.write_zip({
            "followers_1.json": json_bytes(spread_entries(55)),
            "following.json": json_bytes({"relationships_following": [
                {"title": "cli.user", "string_list_data": [{"timestamp": NOW}]}]}),
        })
        out_html = os.path.join(self.tmp, "cli.html")
        result = subprocess.run(
            [sys.executable, "-I", SCRIPT, path, "--out", out_html],
            capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(os.path.isfile(out_html))
        self.assertTrue(os.path.isfile(os.path.join(self.tmp, "cli.csv")))
        self.assertIn("Not following you back:     1", result.stdout)


class BatchPageTests(Base):
    FORBIDDEN_IN_PAGE = [
        "setTimeout", "setInterval", "requestAnimationFrame", "fetch(", "XMLHttpRequest",
        "window.open", "sendBeacon", "WebSocket", "EventSource", "importScripts", "new Worker",
        "<iframe", "<img", "<link", "<embed", "<object", "http-equiv", "<form", "src=",
    ]

    def make_export(self, probable=55, extra_following=None):
        followers = spread_entries(probable)
        following = [{"title": f"batch.{i:03d}", "string_list_data": [{"timestamp": NOW - (i + 10) * DAY}]}
                     for i in range(probable)]
        following.extend(extra_following or [])
        return self.write_zip({
            "followers_1.json": json_bytes(followers),
            "following.json": json_bytes({"relationships_following": following}),
        })

    def batch_page(self):
        with open(os.path.join(self.tmp, "out-batches.html"), encoding="utf-8") as fh:
            return fh.read()

    def batch_data(self, page):
        match = re.search(r'<script type="application/json" id="data">([^<]*)</script>', page)
        self.assertIsNotNone(match)
        return json.loads(match.group(1))

    def test_batches_flag_writes_batch_page_and_keeps_other_outputs(self):
        path = self.make_export()
        code, out, err, _ = run_main(path, extra=["--batches"], out_dir=self.tmp)
        self.assertEqual(code, 0, err)
        batch_path = os.path.join(self.tmp, "out-batches.html")
        self.assertTrue(os.path.isfile(batch_path))
        self.assertTrue(os.path.isfile(os.path.join(self.tmp, "out.html")))
        self.assertTrue(os.path.isfile(os.path.join(self.tmp, "out.csv")))
        self.assertEqual(os.stat(batch_path).st_mode & 0o777, 0o600)
        self.assertIn("Wrote: " + batch_path, out)

    def test_batch_page_is_not_written_without_flag(self):
        path = self.make_export()
        code, _, err, _ = run_main(path, out_dir=self.tmp)
        self.assertEqual(code, 0, err)
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "out-batches.html")))

    def test_batch_page_is_offline_and_has_no_timers_or_scripts_that_open_tabs(self):
        path = self.make_export()
        code, _, err, _ = run_main(path, extra=["--batches"], out_dir=self.tmp)
        self.assertEqual(code, 0, err)
        page = self.batch_page()
        for token in self.FORBIDDEN_IN_PAGE:
            self.assertNotIn(token, page, token)
        self.assertNotRegex(page, r"<script[^>]*\bsrc=")
        for url in re.findall(r"https?://[^\"'\s<>)]+", page):
            self.assertTrue(url.startswith("https://www.instagram.com/"), url)
        self.assertNotIn("\u2014", page)
        self.assertNotIn("\u2013", page)

    def test_batch_page_has_required_controls_and_storage_key(self):
        path = self.make_export()
        code, _, err, _ = run_main(path, extra=["--batches"], out_dir=self.tmp)
        self.assertEqual(code, 0, err)
        page = self.batch_page()
        self.assertIn('<select id="size">', page)
        self.assertIn('<option value="10">10</option>', page)
        self.assertIn('<option value="25" selected>25</option>', page)
        self.assertIn('<option value="50">50</option>', page)
        self.assertIn('<input id="search" type="search"', page)
        self.assertIn('id="tab-1"', page)
        self.assertIn('id="tab-2"', page)
        self.assertLess(page.index("Pages and brands</button>"), page.index("Could be a person</button>"))
        self.assertLess(page.index("Could be a person</button>"), page.index("Check first</button>"))
        self.assertIn("Look at the name first. Tap Keep if you know this person.", page)
        self.assertIn("never mixed into the batches", page)
        self.assertIn("Open profile", page)
        self.assertIn('link.target = "_blank";', page)
        self.assertIn('link.rel = "noopener";', page)
        self.assertIn('"Done"', page)
        self.assertIn('"Keep"', page)
        self.assertIn('"Skip"', page)
        self.assertIn("Undo last change", page)
        self.assertIn("Copy progress", page)
        self.assertIn("Paste progress", page)
        self.assertIn('var KEY = "igc-batches-v1";', page)
        self.assertIn("Your browser does not allow saving here", page)
        self.assertIn("width=device-width", page)
        self.assertIn("prefers-color-scheme: dark", page)

    def test_batch_data_has_only_valid_names_and_check_first_is_flagged(self):
        extra = [
            {"title": "tawf_team", "string_list_data": [{"timestamp": NOW - 5 * DAY}]},
            {"title": "<script>alert(1)</script>", "string_list_data": [{"timestamp": NOW}]},
        ]
        path = self.make_export(probable=55, extra_following=extra)
        code, out, err, _ = run_main(path, extra=["--batches"], out_dir=self.tmp)
        self.assertEqual(code, 0, err)
        page = self.batch_page()
        self.assertNotIn("<script>alert", page)
        self.assertNotIn("alert(1)", page)
        data = self.batch_data(page)
        self.assertEqual(len(data), 56)
        check = [item["u"] for item in data if item["g"] == 1]
        self.assertEqual(check, ["tawf_team"])
        self.assertEqual(sum(1 for item in data if item["g"] == 2), 55)
        for item in data:
            self.assertRegex(item["u"], r"^[a-z0-9._]{1,30}$")
            self.assertIn(item["g"], (0, 1, 2))

    def test_batch_page_renders_no_rows_in_static_html(self):
        path = self.make_export()
        code, _, err, _ = run_main(path, extra=["--batches"], out_dir=self.tmp)
        self.assertEqual(code, 0, err)
        page = self.batch_page()
        self.assertNotIn('class="row"', page)
        self.assertNotIn("batch.000", re.sub(r'<script type="application/json".*?</script>', "", page, flags=re.S))

    def test_visible_text_has_no_semicolons_or_long_dashes(self):
        path = self.make_export()
        code, _, err, _ = run_main(path, extra=["--batches"], out_dir=self.tmp)
        self.assertEqual(code, 0, err)
        page = self.batch_page()
        visible = re.sub(r"<(script|style)\b.*?</\1>", " ", page, flags=re.S | re.I)
        visible = re.sub(r"<[^>]+>", " ", visible)
        self.assertNotIn(";", visible)
        self.assertNotIn("\u2014", visible)
        self.assertNotIn("\u2013", visible)
        self.assertNotIn("&", visible)

    def test_batch_data_refuses_a_name_that_is_not_a_username(self):
        with self.assertRaises(compare.ExportError):
            compare.batch_data_json([("<b>bad</b>", None)], [])

    def test_batch_page_json_cannot_close_its_script_tag(self):
        text = compare.batch_data_json([], [("safe.name", NOW)])
        self.assertNotIn("<", text)
        self.assertNotIn(">", text)
        self.assertNotIn("&", text)
        self.assertEqual(json.loads(text), [{"u": "safe.name", "t": NOW, "g": 2}])

    def test_command_line_batches_flag_writes_file(self):
        path = self.make_export()
        out_html = os.path.join(self.tmp, "out.html")
        result = subprocess.run(
            [sys.executable, "-I", SCRIPT, path, "--out", out_html, "--batches"],
            capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(os.path.isfile(os.path.join(self.tmp, "out-batches.html")))
        self.assertIn("Wrote:", result.stdout)


class SplitGroupTests(unittest.TestCase):
    """Classification by username only. Groups: 0 pages and brands, 1 check first, 2 could be a person."""

    def group_of(self, user, keep=frozenset()):
        check, probably = [], []
        if user in keep or compare.is_topic(user) or any(w in user for w in compare.CHECK_FIRST_WORDS):
            check.append((user, NOW))
        else:
            probably.append((user, NOW))
        return json.loads(compare.batch_data_json(check, probably))[0]["g"]

    def test_topic_words_go_to_check_first(self):
        for user in ["muslim.sample", "sample.halal", "sample.umrah", "samplequranclass",
                     "sample_muslim_page", "startup.sample", "founder.sample", "xsample_deen",
                     "sample.hijrah", "ummah_sample"]:
            self.assertTrue(compare.is_topic(user), user)
            self.assertEqual(self.group_of(user), 1, user)

    def test_short_topic_words_do_not_hit_inside_other_words(self):
        for user in ["madeen.x", "deenagers", "waqfield", "fiqhtech", "hajjdesign", "hadistic"]:
            self.assertFalse(compare.is_topic(user), user)
            self.assertEqual(self.group_of(user), 2, user)

    def test_page_words_and_company_suffixes_go_to_pages(self):
        for user in ["sample_uni", "radio.sample", "samplea.id", "sampleb.co",
                     "sample.page.co", "sample_daily", "sample_tv", "sample.fm", "sample_club",
                     "sample.community", "samplec.org", "sampled.labs", "sample.events"]:
            self.assertTrue(compare.is_page_or_brand(user), user)
            self.assertEqual(self.group_of(user), 0, user)

    def test_plain_names_stay_in_could_be_a_person(self):
        for user in ["samplepersona", "samplee.remote", "samplef.studioo_", "coder.sample", "sa.mplex"]:
            self.assertFalse(compare.is_page_or_brand(user), user)
            self.assertEqual(self.group_of(user), 2, user)

    def test_name_that_only_contains_a_page_word_inside_a_word_is_not_a_page(self):
        for user in ["unique.name", "minnie.mouse", "bluestar"]:
            self.assertFalse(compare.is_page_or_brand(user), user)

    def test_keep_names_always_check_first(self):
        self.assertEqual(self.group_of("sampleg.official", keep={"sampleg.official"}), 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
