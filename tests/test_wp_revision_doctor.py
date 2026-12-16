"""Tests for wp_revision_doctor."""

import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout, redirect_stderr
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))

import wp_revision_doctor as wrd

AS_OF = datetime(2026, 12, 3, tzinfo=timezone.utc)

HEADER = ("post_id,title,status,revision_count,autosave_count,"
          "oldest_revision_date,newest_revision_date,"
          "revision_authors,last_editor,word_count\n")

SAMPLE_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "examples", "revisions.csv")
CLEAN_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "examples", "clean.csv")
WARNINGS_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "examples", "warnings-only.csv")


def make_post(**overrides):
    """Build one post dict with sane defaults."""
    post = {"id": "R-1",
            "title": "How to Speed Up WordPress",
            "status": "published",
            "revision_count": 4,
            "autosave_count": 0,
            "oldest_revision_date": datetime(2026, 10, 1,
                                            tzinfo=timezone.utc),
            "newest_revision_date": datetime(2026, 11, 10,
                                            tzinfo=timezone.utc),
            "revision_authors": "amir",
            "last_editor": "amir",
            "word_count": 1450,
            "content_length": None,
            "revision_count_invalid": False,
            "autosave_count_invalid": False,
            "word_count_invalid": False,
            "content_length_invalid": False,
            "oldest_date_invalid": False,
            "newest_date_invalid": False,
            "line": 2}
    post.update(overrides)
    return post


def write_csv(text):
    """Write CSV text to a temp file and return its path."""
    handle = tempfile.NamedTemporaryFile(
        "w", suffix=".csv", delete=False, encoding="utf-8")
    handle.write(text)
    handle.close()
    return handle.name


def run_cli(*argv):
    """Run main() capturing stdout and stderr, return code/out/err."""
    buffer = io.StringIO()
    errors = io.StringIO()
    with redirect_stdout(buffer), redirect_stderr(errors):
        try:
            code = wrd.main(list(argv))
        except SystemExit as exc:
            code = exc.code
    return code, buffer.getvalue(), errors.getvalue()


def rules(findings):
    """Return the set of rule names in a findings list."""
    return {item.rule for item in findings}


def audit_one(post, **kwargs):
    """Audit a single post and return its findings."""
    params = {"as_of": AS_OF, "ratio_source": "word_count"}
    params.update(kwargs)
    return wrd.audit([post], **params)


class TestParseDate(unittest.TestCase):
    def test_iso_date(self):
        self.assertEqual(wrd.parse_date("2026-11-18"),
                         datetime(2026, 11, 18, tzinfo=timezone.utc))

    def test_iso_datetime_z(self):
        self.assertEqual(
            wrd.parse_date("2026-11-18T08:00:00Z"),
            datetime(2026, 11, 18, 8, 0, tzinfo=timezone.utc))

    def test_iso_datetime_space(self):
        self.assertEqual(
            wrd.parse_date("2026-11-18 08:00:00"),
            datetime(2026, 11, 18, 8, 0, tzinfo=timezone.utc))

    def test_day_month_year(self):
        self.assertEqual(wrd.parse_date("18/11/2026"),
                         datetime(2026, 11, 18, tzinfo=timezone.utc))

    def test_empty_and_none(self):
        self.assertIsNone(wrd.parse_date(""))
        self.assertIsNone(wrd.parse_date("   "))
        self.assertIsNone(wrd.parse_date(None))

    def test_invalid(self):
        self.assertIsNone(wrd.parse_date("not-a-date"))
        self.assertIsNone(wrd.parse_date("2026-13-40"))


class TestParseInt(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(wrd.parse_int("42"), (42, True))
        self.assertEqual(wrd.parse_int("1,200"), (1200, True))

    def test_empty_is_valid_none(self):
        self.assertEqual(wrd.parse_int(""), (None, True))
        self.assertEqual(wrd.parse_int(None), (None, True))

    def test_invalid(self):
        self.assertEqual(wrd.parse_int("abc"), (None, False))
        self.assertEqual(wrd.parse_int("3.5"), (None, False))

    def test_negative_invalid(self):
        self.assertEqual(wrd.parse_int("-2"), (None, False))


class TestAuthors(unittest.TestCase):
    def test_split_semicolon_and_pipe(self):
        self.assertEqual(wrd.split_authors("amir; sara|lee"),
                         ["amir", "sara", "lee"])

    def test_split_drops_empty_entries(self):
        self.assertEqual(wrd.split_authors("amir; ; sara;"),
                         ["amir", "sara"])

    def test_split_empty(self):
        self.assertEqual(wrd.split_authors(""), [])
        self.assertEqual(wrd.split_authors(None), [])

    def test_unknown_markers(self):
        for entry in ("deleted user", "(deleted user)",
                      "Deleted User", "unknown", "UNKNOWN",
                      "user 0", "id 0", "guest", "anonymous",
                      "former user", "removed user"):
            self.assertTrue(wrd.is_unknown_author(entry), entry)

    def test_real_names_not_unknown(self):
        for entry in ("amir", "sara", "lee", "guesthouse",
                      "unknownpleasures", "maria"):
            self.assertFalse(wrd.is_unknown_author(entry), entry)


class TestRatio(unittest.TestCase):
    def test_word_count_ratio(self):
        post = make_post(revision_count=5, word_count=100)
        ratio, words = wrd.ratio_for(post, "word_count")
        self.assertEqual(ratio, 5.0)
        self.assertEqual(words, 100)

    def test_word_count_none_skips(self):
        post = make_post(revision_count=5, word_count=None)
        self.assertEqual(wrd.ratio_for(post, "word_count"),
                         (None, None))

    def test_content_length_estimates_words(self):
        post = make_post(revision_count=5, word_count=None,
                         content_length=500)
        ratio, words = wrd.ratio_for(post, "content_length")
        self.assertEqual(ratio, 5.0)
        self.assertEqual(words, 100)

    def test_proxy_is_revision_count(self):
        post = make_post(revision_count=7)
        ratio, words = wrd.ratio_for(post, "proxy")
        self.assertEqual(ratio, 7.0)
        self.assertIsNone(words)

    def test_zero_words_with_revisions_is_infinite(self):
        post = make_post(revision_count=3, word_count=0)
        ratio, _words = wrd.ratio_for(post, "word_count")
        self.assertEqual(ratio, float("inf"))

    def test_zero_words_no_revisions_is_zero(self):
        post = make_post(revision_count=0, word_count=0)
        ratio, _words = wrd.ratio_for(post, "word_count")
        self.assertEqual(ratio, 0.0)

    def test_unknown_revision_count_skips(self):
        post = make_post(revision_count=None)
        self.assertEqual(wrd.ratio_for(post, "word_count"),
                         (None, None))

    def test_fmt_ratio(self):
        self.assertEqual(wrd.fmt_ratio(None), "-")
        self.assertEqual(wrd.fmt_ratio(float("inf")), "inf")
        self.assertEqual(wrd.fmt_ratio(2.5), "2.50")


class TestParseCsv(unittest.TestCase):
    def test_header_aliases(self):
        text = ("post,title,post_status,revisions,autosaves,"
                "oldest_revision,newest_revision,authors,"
                "editor,words\n"
                "R-1,Title,published,3,1,2026-01-01,2026-02-01,"
                "amir,amir,500\n")
        posts, findings, source = wrd.parse_csv(
            write_csv(text), AS_OF)
        self.assertEqual(len(posts), 1)
        self.assertEqual(posts[0]["revision_count"], 3)
        self.assertEqual(posts[0]["autosave_count"], 1)
        self.assertEqual(posts[0]["word_count"], 500)
        self.assertEqual(source, "word_count")
        self.assertEqual(findings, [])

    def test_bom_header(self):
        text = "\ufeff" + HEADER + (
            "R-1,Title,published,2,0,2026-01-01,2026-02-01,"
            "amir,amir,500\n")
        posts, _findings, _source = wrd.parse_csv(
            write_csv(text), AS_OF)
        self.assertEqual(len(posts), 1)
        self.assertEqual(posts[0]["id"], "R-1")

    def test_missing_post_id_column(self):
        text = "title,status\nTitle,published\n"
        with self.assertRaises(ValueError):
            wrd.parse_csv(write_csv(text), AS_OF)

    def test_empty_file(self):
        with self.assertRaises(ValueError):
            wrd.parse_csv(write_csv(""), AS_OF)

    def test_malformed_row_skipped(self):
        text = HEADER + "R-1,Title\n"
        posts, findings, _source = wrd.parse_csv(
            write_csv(text), AS_OF)
        self.assertEqual(posts, [])
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0].rule, "malformed-row")
        self.assertEqual(findings[0].severity, "error")

    def test_invalid_date_reported_row_still_audited(self):
        text = HEADER + (
            "R-1,Title,published,2,0,not-a-date,2026-02-01,"
            "amir,amir,500\n")
        posts, findings, _source = wrd.parse_csv(
            write_csv(text), AS_OF)
        self.assertEqual(len(posts), 1)
        self.assertIsNone(posts[0]["oldest_revision_date"])
        self.assertTrue(posts[0]["oldest_date_invalid"])
        self.assertIn("invalid-date", rules(findings))

    def test_invalid_counts_reported(self):
        text = HEADER + (
            "R-1,Title,published,abc,x,2026-01-01,2026-02-01,"
            "amir,amir,nope\n")
        posts, findings, _source = wrd.parse_csv(
            write_csv(text), AS_OF)
        self.assertTrue(posts[0]["revision_count_invalid"])
        self.assertTrue(posts[0]["autosave_count_invalid"])
        self.assertTrue(posts[0]["word_count_invalid"])
        self.assertIn("invalid-revision-count", rules(findings))
        self.assertIn("invalid-autosave-count", rules(findings))
        self.assertIn("invalid-word-count", rules(findings))

    def test_content_length_source(self):
        text = ("post_id,title,status,revision_count,"
                "autosave_count,oldest_revision_date,"
                "newest_revision_date,revision_authors,"
                "last_editor,content_length\n"
                "R-1,Title,published,2,0,2026-01-01,2026-02-01,"
                "amir,amir,2500\n")
        posts, _findings, source = wrd.parse_csv(
            write_csv(text), AS_OF)
        self.assertEqual(source, "content_length")
        self.assertEqual(posts[0]["content_length"], 2500)

    def test_proxy_source_when_no_size_column(self):
        text = ("post_id,title,status,revision_count,"
                "autosave_count,oldest_revision_date,"
                "newest_revision_date,revision_authors,"
                "last_editor\n"
                "R-1,Title,published,2,0,2026-01-01,2026-02-01,"
                "amir,amir\n")
        _posts, _findings, source = wrd.parse_csv(
            write_csv(text), AS_OF)
        self.assertEqual(source, "proxy")

    def test_extra_columns_ignored(self):
        text = HEADER.rstrip("\n") + ",extra\n" + (
            "R-1,Title,published,2,0,2026-01-01,2026-02-01,"
            "amir,amir,500,ignored\n")
        posts, findings, _source = wrd.parse_csv(
            write_csv(text), AS_OF)
        self.assertEqual(len(posts), 1)
        self.assertEqual(findings, [])

    def test_blank_lines_skipped(self):
        text = HEADER + "\n" + (
            "R-1,Title,published,2,0,2026-01-01,2026-02-01,"
            "amir,amir,500\n\n")
        posts, _findings, _source = wrd.parse_csv(
            write_csv(text), AS_OF)
        self.assertEqual(len(posts), 1)


class TestRevisionCap(unittest.TestCase):
    def test_exactly_at_cap_passes(self):
        post = make_post(revision_count=10)
        self.assertNotIn("too-many-revisions",
                         rules(audit_one(post)))

    def test_one_over_cap_fails(self):
        post = make_post(revision_count=11)
        found = audit_one(post)
        self.assertIn("too-many-revisions", rules(found))
        self.assertEqual(found[0].severity, "error")

    def test_custom_cap(self):
        post = make_post(revision_count=5)
        self.assertIn("too-many-revisions",
                      rules(audit_one(post, max_revisions=4)))
        self.assertNotIn("too-many-revisions",
                         rules(audit_one(post, max_revisions=5)))

    def test_invalid_count_skips_cap(self):
        post = make_post(revision_count=None,
                         revision_count_invalid=True)
        self.assertNotIn("too-many-revisions",
                         rules(audit_one(post)))

    def test_cap_applies_to_drafts_too(self):
        post = make_post(status="draft", revision_count=11,
                         autosave_count=0)
        self.assertIn("too-many-revisions",
                      rules(audit_one(post)))


class TestRetention(unittest.TestCase):
    def test_exactly_at_boundary_passes(self):
        post = make_post(
            oldest_revision_date=AS_OF - timedelta(days=365))
        self.assertNotIn("stale-revisions", rules(audit_one(post)))

    def test_one_day_over_fails(self):
        post = make_post(
            oldest_revision_date=AS_OF - timedelta(days=366))
        self.assertIn("stale-revisions", rules(audit_one(post)))

    def test_custom_retention(self):
        post = make_post(
            oldest_revision_date=AS_OF - timedelta(days=100))
        self.assertIn("stale-revisions",
                      rules(audit_one(post, retention_days=99)))
        self.assertNotIn("stale-revisions",
                         rules(audit_one(post, retention_days=100)))

    def test_no_oldest_date_skips_stale(self):
        post = make_post(oldest_revision_date=None)
        found = audit_one(post)
        self.assertNotIn("stale-revisions", rules(found))
        self.assertIn("missing-revision-date", rules(found))

    def test_invalid_oldest_date_skips_missing_warning(self):
        post = make_post(oldest_revision_date=None,
                         oldest_date_invalid=True)
        found = audit_one(post)
        self.assertNotIn("missing-revision-date", rules(found))


class TestRatioCheck(unittest.TestCase):
    def test_exactly_at_limit_passes(self):
        post = make_post(revision_count=3, word_count=100)
        self.assertNotIn("high-revision-ratio",
                         rules(audit_one(post)))

    def test_above_limit_fails(self):
        post = make_post(revision_count=4, word_count=100)
        found = audit_one(post)
        self.assertIn("high-revision-ratio", rules(found))
        self.assertEqual(found[0].severity, "error")

    def test_custom_limit(self):
        post = make_post(revision_count=5, word_count=100)
        self.assertIn("high-revision-ratio",
                      rules(audit_one(post, ratio_limit=4)))
        self.assertNotIn("high-revision-ratio",
                         rules(audit_one(post, ratio_limit=5)))

    def test_draft_not_ratio_checked(self):
        post = make_post(status="draft", revision_count=10,
                         word_count=100, autosave_count=0)
        self.assertNotIn("high-revision-ratio",
                         rules(audit_one(post)))

    def test_missing_word_count_warns_and_skips_ratio(self):
        post = make_post(revision_count=20, word_count=None)
        found = audit_one(post)
        self.assertIn("missing-word-count", rules(found))
        self.assertNotIn("high-revision-ratio", rules(found))

    def test_content_length_ratio(self):
        post = make_post(revision_count=5, word_count=None,
                         content_length=500)
        found = audit_one(post, ratio_source="content_length")
        self.assertIn("high-revision-ratio", rules(found))

    def test_content_length_below_limit_passes(self):
        post = make_post(revision_count=2, word_count=None,
                         content_length=5000)
        found = audit_one(post, ratio_source="content_length")
        self.assertNotIn("high-revision-ratio", rules(found))

    def test_proxy_ratio_flags_over_limit(self):
        post = make_post(revision_count=4, word_count=None)
        found = audit_one(post, ratio_source="proxy")
        self.assertIn("high-revision-ratio", rules(found))
        self.assertIn("no word count",
                      found[0].message)

    def test_proxy_ratio_at_limit_passes(self):
        post = make_post(revision_count=3, word_count=None)
        found = audit_one(post, ratio_source="proxy")
        self.assertNotIn("high-revision-ratio", rules(found))

    def test_zero_word_count_with_revisions_flags(self):
        post = make_post(revision_count=2, word_count=0)
        found = audit_one(post)
        self.assertIn("high-revision-ratio", rules(found))


class TestUnknownAuthors(unittest.TestCase):
    def test_deleted_author_in_list(self):
        post = make_post(revision_authors="amir; deleted user")
        found = audit_one(post)
        self.assertIn("unknown-revision-author", rules(found))

    def test_unknown_last_editor(self):
        post = make_post(last_editor="deleted user")
        found = audit_one(post)
        self.assertIn("unknown-revision-author", rules(found))

    def test_two_unknown_authors_two_findings(self):
        post = make_post(revision_authors="deleted user; guest")
        found = [item for item in audit_one(post)
                 if item.rule == "unknown-revision-author"]
        self.assertEqual(len(found), 2)

    def test_known_authors_pass(self):
        post = make_post(revision_authors="amir; sara",
                         last_editor="sara")
        self.assertNotIn("unknown-revision-author",
                         rules(audit_one(post)))

    def test_missing_authors_warning_only_with_revisions(self):
        post = make_post(revision_authors="", last_editor="")
        found = audit_one(post)
        self.assertIn("missing-revision-authors", rules(found))
        self.assertIn("missing-last-editor", rules(found))

    def test_no_revisions_no_author_warnings(self):
        post = make_post(revision_count=0, revision_authors="",
                         last_editor="", oldest_revision_date=None,
                         newest_revision_date=None)
        found = audit_one(post)
        self.assertNotIn("missing-revision-authors", rules(found))
        self.assertNotIn("missing-last-editor", rules(found))


class TestAutosaveAndUnpublished(unittest.TestCase):
    def test_autosave_only_draft_warns(self):
        post = make_post(status="draft", revision_count=6,
                         autosave_count=6)
        found = audit_one(post)
        self.assertIn("autosave-bloat", rules(found))
        self.assertEqual(
            [item for item in found
             if item.rule == "autosave-bloat"][0].severity,
            "warning")

    def test_autosave_only_pending_warns(self):
        post = make_post(status="pending", revision_count=2,
                         autosave_count=2)
        self.assertIn("autosave-bloat", rules(audit_one(post)))

    def test_draft_with_real_revisions_no_bloat(self):
        post = make_post(status="draft", revision_count=6,
                         autosave_count=2)
        self.assertNotIn("autosave-bloat", rules(audit_one(post)))

    def test_published_autosave_only_no_bloat(self):
        post = make_post(status="published", revision_count=4,
                         autosave_count=4)
        self.assertNotIn("autosave-bloat", rules(audit_one(post)))

    def test_draft_with_real_revisions_no_published_version(self):
        post = make_post(status="draft", revision_count=9,
                         autosave_count=2)
        found = audit_one(post)
        self.assertIn("revisions-no-published-version",
                      rules(found))

    def test_pending_and_trash_flagged(self):
        for status in ("pending", "trash"):
            post = make_post(status=status, revision_count=5,
                             autosave_count=0)
            self.assertIn("revisions-no-published-version",
                          rules(audit_one(post)), status)

    def test_published_and_scheduled_not_flagged(self):
        for status in ("published", "scheduled"):
            post = make_post(status=status, revision_count=5,
                             autosave_count=0)
            self.assertNotIn("revisions-no-published-version",
                             rules(audit_one(post)), status)

    def test_autosave_only_draft_not_flagged_unpublished(self):
        post = make_post(status="draft", revision_count=4,
                         autosave_count=4)
        found = audit_one(post)
        self.assertNotIn("revisions-no-published-version",
                         rules(found))
        self.assertIn("autosave-bloat", rules(found))

    def test_autosaves_exceeding_revisions(self):
        post = make_post(revision_count=8, autosave_count=10)
        found = audit_one(post)
        self.assertIn("autosave-exceeds-revisions", rules(found))

    def test_invalid_autosave_count_skips_autosave_checks(self):
        post = make_post(status="draft", revision_count=4,
                         autosave_count=0,
                         autosave_count_invalid=True)
        found = audit_one(post)
        self.assertNotIn("autosave-bloat", rules(found))
        self.assertNotIn("revisions-no-published-version",
                         rules(found))


class TestDatesAndDataQuality(unittest.TestCase):
    def test_newest_before_oldest(self):
        post = make_post(
            oldest_revision_date=datetime(2026, 11, 1,
                                          tzinfo=timezone.utc),
            newest_revision_date=datetime(2026, 10, 15,
                                          tzinfo=timezone.utc))
        found = audit_one(post)
        self.assertIn("newest-before-oldest", rules(found))

    def test_missing_title(self):
        post = make_post(title="")
        self.assertIn("missing-title", rules(audit_one(post)))

    def test_unknown_status_warns(self):
        post = make_post(status="archived")
        found = audit_one(post)
        self.assertIn("unknown-status", rules(found))
        self.assertEqual(
            [item for item in found
             if item.rule == "unknown-status"][0].severity,
            "warning")

    def test_empty_status_no_warning(self):
        post = make_post(status="")
        self.assertNotIn("unknown-status", rules(audit_one(post)))

    def test_invalid_revision_count_skips_cap_but_not_stale(self):
        post = make_post(
            revision_count=None, revision_count_invalid=True,
            oldest_revision_date=AS_OF - timedelta(days=400))
        found = audit_one(post)
        self.assertNotIn("too-many-revisions", rules(found))
        self.assertIn("stale-revisions", rules(found))


class TestBloatTable(unittest.TestCase):
    def test_ranked_by_revision_count(self):
        posts = [make_post(id="R-2", revision_count=15),
                 make_post(id="R-1", revision_count=20),
                 make_post(id="R-3", revision_count=5,
                           word_count=100)]
        found = wrd.audit(posts, AS_OF, "word_count")
        rows = wrd.bloat_table(posts, found, "word_count")
        self.assertEqual([row["post"] for row in rows],
                         ["R-1", "R-2", "R-3"])

    def test_est_rows_is_revisions_plus_one(self):
        posts = [make_post(revision_count=20)]
        found = wrd.audit(posts, AS_OF, "word_count")
        rows = wrd.bloat_table(posts, found, "word_count")
        self.assertEqual(rows[0]["est_rows"], 21)

    def test_ratio_dash_for_non_published(self):
        posts = [make_post(id="R-1", status="draft",
                           revision_count=12, autosave_count=0)]
        found = wrd.audit(posts, AS_OF, "word_count")
        rows = wrd.bloat_table(posts, found, "word_count")
        self.assertEqual(rows[0]["ratio"], "-")

    def test_posts_without_findings_excluded(self):
        posts = [make_post(id="R-1", revision_count=2)]
        found = wrd.audit(posts, AS_OF, "word_count")
        self.assertEqual(wrd.bloat_table(posts, found,
                                         "word_count"), [])

    def test_invalid_count_post_excluded(self):
        posts = [make_post(id="R-1", revision_count=None,
                           revision_count_invalid=True,
                           oldest_revision_date=AS_OF -
                           timedelta(days=400))]
        found = wrd.audit(posts, AS_OF, "word_count")
        self.assertEqual(wrd.bloat_table(posts, found,
                                         "word_count"), [])


class TestSummarize(unittest.TestCase):
    def test_sample_summary(self):
        posts, findings, source = wrd.parse_csv(SAMPLE_PATH, AS_OF)
        findings = findings + wrd.audit(posts, AS_OF, source)
        summary = wrd.summarize(posts, findings, AS_OF, source)
        self.assertEqual(summary["posts"], 32)
        self.assertEqual(summary["findings"], 42)
        self.assertEqual(summary["errors"], 36)
        self.assertEqual(summary["warnings"], 6)
        self.assertEqual(summary["published"], 24)
        self.assertEqual(summary["drafts"], 4)
        self.assertEqual(summary["total_revisions"], 304)
        self.assertEqual(summary["total_autosaves"], 38)
        self.assertEqual(summary["over_cap"], 10)
        self.assertEqual(summary["stale_revisions"], 7)
        self.assertEqual(summary["high_ratio"], 3)
        self.assertEqual(summary["unknown_authors"], 5)
        self.assertEqual(summary["autosave_bloat"], 2)
        self.assertEqual(summary["no_published_version"], 4)
        self.assertEqual(summary["bloat_table"][0]["post"], "R-101")
        self.assertEqual(summary["bloat_table"][0]["revisions"], 42)
        self.assertEqual(summary["bloat_table"][0]["est_rows"], 43)

    def test_sample_boundaries_pass(self):
        posts, findings, source = wrd.parse_csv(SAMPLE_PATH, AS_OF)
        findings = findings + wrd.audit(posts, AS_OF, source)
        by_post = {}
        for item in findings:
            by_post.setdefault(item.post, set()).add(item.rule)
        # R-104: exactly 10 revisions and oldest exactly 365
        # days old, so no cap or stale finding.
        self.assertEqual(by_post["R-104"],
                         {"unknown-revision-author"})
        # R-127: exactly 10 revisions, oldest exactly 365 days.
        self.assertNotIn("R-127", by_post)
        # R-119 and R-120: ratio exactly 3.00, so no ratio finding.
        self.assertNotIn("R-119", by_post)
        self.assertNotIn("R-120", by_post)
        # R-107: oldest 366 days old, so stale fires.
        self.assertIn("stale-revisions", by_post["R-107"])


class TestOutput(unittest.TestCase):
    def test_text_output_has_summary_and_table(self):
        posts, findings, source = wrd.parse_csv(SAMPLE_PATH, AS_OF)
        findings = findings + wrd.audit(posts, AS_OF, source)
        summary = wrd.summarize(posts, findings, AS_OF, source)
        text = wrd.render_text(posts, findings, summary)
        self.assertIn("Posts: 32, findings: 42", text)
        self.assertIn("Revision bloat:", text)
        self.assertIn("R-101", text)

    def test_json_output_parses(self):
        posts, findings, source = wrd.parse_csv(SAMPLE_PATH, AS_OF)
        findings = findings + wrd.audit(posts, AS_OF, source)
        summary = wrd.summarize(posts, findings, AS_OF, source)
        data = json.loads(wrd.render_json(posts, findings, summary))
        self.assertEqual(data["posts"], 32)
        self.assertEqual(len(data["findings"]), 42)
        self.assertEqual(len(data["bloat_table"]), 23)

    def test_clean_text_says_all_clean(self):
        posts, findings, source = wrd.parse_csv(CLEAN_PATH, AS_OF)
        findings = findings + wrd.audit(posts, AS_OF, source)
        summary = wrd.summarize(posts, findings, AS_OF, source)
        text = wrd.render_text(posts, findings, summary)
        self.assertIn("All posts clean.", text)
        self.assertIn("Posts: 4, findings: 0", text)


class TestCli(unittest.TestCase):
    def test_sample_check_exits_1(self):
        code, out, _err = run_cli(SAMPLE_PATH, "--as-of",
                                  "2026-12-03", "--check")
        self.assertEqual(code, 1)
        self.assertIn("Posts: 32, findings: 42", out)

    def test_clean_check_exits_0(self):
        code, out, _err = run_cli(CLEAN_PATH, "--as-of",
                                  "2026-12-03", "--check")
        self.assertEqual(code, 0)
        self.assertIn("Posts: 4, findings: 0", out)

    def test_clean_default_now_exits_0(self):
        code, _out, _err = run_cli(CLEAN_PATH, "--check")
        self.assertEqual(code, 0)

    def test_warnings_only_check_and_strict(self):
        code, _out, _err = run_cli(WARNINGS_PATH, "--as-of",
                                   "2026-12-03", "--check")
        self.assertEqual(code, 0)
        code, out, _err = run_cli(WARNINGS_PATH, "--as-of",
                                  "2026-12-03", "--check", "--strict")
        self.assertEqual(code, 1)
        self.assertIn("findings: 3, errors: 0, warnings: 3", out)

    def test_json_flag(self):
        code, out, _err = run_cli(SAMPLE_PATH, "--as-of",
                                  "2026-12-03", "--json")
        self.assertEqual(code, 0)
        data = json.loads(out)
        self.assertEqual(len(data["findings"]), 42)
        self.assertEqual(data["posts"], 32)

    def test_out_writes_file(self):
        handle = tempfile.NamedTemporaryFile(
            "w", suffix=".txt", delete=False, encoding="utf-8")
        handle.close()
        code, out, _err = run_cli(CLEAN_PATH, "--as-of",
                                  "2026-12-03", "--out", handle.name)
        self.assertEqual(code, 0)
        self.assertEqual(out, "")
        with open(handle.name, encoding="utf-8") as read_handle:
            self.assertIn("Posts: 4, findings: 0",
                          read_handle.read())

    def test_bad_as_of_exits_2(self):
        code, _out, err = run_cli(CLEAN_PATH, "--as-of",
                                  "not-a-date")
        self.assertEqual(code, 2)
        self.assertIn("not a readable date", err)

    def test_missing_file_exits_2(self):
        code, _out, err = run_cli("/no/such/file.csv")
        self.assertEqual(code, 2)
        self.assertIn("cannot read", err)

    def test_flag_variations(self):
        code, out, _err = run_cli(
            SAMPLE_PATH, "--as-of", "2026-12-03",
            "--max-revisions", "50")
        self.assertIn("findings: 32, errors: 26", out)
        code, out, _err = run_cli(
            SAMPLE_PATH, "--as-of", "2026-12-03",
            "--retention-days", "2000")
        self.assertIn("findings: 35, errors: 29", out)
        code, out, _err = run_cli(
            SAMPLE_PATH, "--as-of", "2026-12-03",
            "--ratio-limit", "5")
        self.assertIn("findings: 41, errors: 35", out)
        code, out, _err = run_cli(
            SAMPLE_PATH, "--as-of", "2026-12-03",
            "--max-revisions", "5")
        self.assertIn("findings: 51, errors: 45", out)

    def test_negative_flag_rejected(self):
        code, _out, err = run_cli(CLEAN_PATH, "--max-revisions",
                                  "-1")
        self.assertEqual(code, 2)

    def test_ratio_limit_rejects_non_finite_numbers(self):
        for value in ("nan", "inf", "1e999"):
            with self.subTest(value=value):
                code, _, err = run_cli(CLEAN_PATH, "--ratio-limit", value)
                self.assertEqual(code, 2)
                self.assertIn("--ratio-limit", err)

    def test_ratio_limit_flag_rejected_when_negative(self):
        code, _out, err = run_cli(CLEAN_PATH, "--ratio-limit",
                                  "-1")
        self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()
