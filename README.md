# wp-revision-doctor

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://github.com/aamirtechs/wp-revision-doctor/blob/main/LICENSE) [![PRs Welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](https://github.com/aamirtechs/wp-revision-doctor/issues)

A zero-dependency Python CLI that audits a WordPress post
revisions CSV export for the revision bloat that quietly
inflates wp_posts: posts carrying more revisions than a
retention cap, revisions older than a retention window, posts
whose revisions outnumber their published content by a wide
ratio, revisions authored by deleted or unknown users,
autosave-only bloat on drafts, posts with revisions but no
published version, and bad data such as malformed rows,
invalid dates, and invalid counts. It also prints a per-post
revision bloat table ranked by revision count and estimated
rows, so a site owner can see which posts are the bloat
before anything is deleted.

WordPress keeps unlimited revisions by default, so a page
edited weekly for three years carries 150 plus old copies of
itself in wp_posts, and revision counts in the tens of
thousands are common on older content sites. Nobody notices
until a migration or a backup starts crawling. Guides flag
revisions outnumbering published posts by more than 3 to 1 as
a clear sign of trouble. Cleanup plugins delete revisions
live inside WordPress, and WP-CLI can delete them with a
command, so this tool audits the revisions export offline,
before anything is deleted, and ranks which posts to prune
first.

## Install

Requires Python 3.9 or newer. No dependencies beyond the
standard library.

```bash
pip install wp-revision-doctor
```

Or run it straight from the source checkout:

```bash
python3 wp_revision_doctor.py examples/revisions.csv
```

## Input format

A CSV export with a header row, one row per post.
Columns used: `post_id` (or `post`, `id`), `title`,
`status`, `revision_count`, `autosave_count`,
`oldest_revision_date`, `newest_revision_date`,
`revision_authors`, `last_editor`, and optionally
`word_count` or `content_length`. Extra columns are
ignored, so a full revisions export works as-is. A UTF-8
BOM header is handled. Only `post_id` is required; the
other columns are optional, and the checks that need a
missing column are skipped.

`title` also accepts `post_title`; `status` also accepts
`post_status`; `revision_count` also accepts `revisions`,
`revision-count`, or `total_revisions`; `autosave_count`
also accepts `autosaves` or `autosave-count`;
`oldest_revision_date` also accepts `oldest_revision`,
`first_revision_date`, or `oldest_revision_at`;
`newest_revision_date` also accepts `newest_revision`,
`last_revision_date`, or `newest_revision_at`;
`revision_authors` also accepts `authors`,
`revision_authors_list`, or `authors_list`; `last_editor`
also accepts `editor` or `last_modified_by`; `word_count`
also accepts `words` or `wordcount`; `content_length`
also accepts `content_chars`, `characters`, or `length`.

`status` is one of `published`, `draft`, `pending`,
`private`, `trash`, `scheduled`, or `future`. The
spelling `publish` is not in that list and is warned about
as an unknown status. Dates accept ISO 8601 with or
without a timezone (`2026-12-03`, `2026-12-03 08:00`,
`2026-12-03T08:00:00Z`), plus day/month/year and
month/day/year forms. A date with no timezone is read as
UTC. Counts accept whole numbers, with optional thousands
commas (`1,200`). Revision authors are separated by
semicolons or pipes (`amir; sara; deleted user`).

```csv
post_id,title,status,revision_count,autosave_count,oldest_revision_date,newest_revision_date,revision_authors,last_editor,word_count
R-101,How to Speed Up WordPress,published,42,3,2023-03-15,2026-11-20,amir; sara; deleted user,amir,1450
R-103,WordPress Security Checklist,published,25,2,2024-01-05,2026-11-09,amir,amir,180
R-105,How to Speed Up WordPress,draft,6,6,2026-08-01,2026-11-10,amir,amir,300
R-108,Draft: Black Friday Deals Roundup,draft,9,2,2026-09-01,2026-11-15,amir,amir,300
R-115,How to Back Up WordPress,published,0,0,,,,,890
```

An empty `word_count` means no count was recorded, and
the ratio check is skipped for that post with a warning.
An empty `revision_count` means no count was recorded,
and the count-based checks are skipped for that post. An
empty `oldest_revision_date` on a post with revisions
means the retention check was skipped for that post with
a warning.

## The ratio check

The revision-to-content ratio is revisions per 100 words,
and it applies to published posts only, since it measures
revisions against published content. It needs a word
count or a content length column:

* With a `word_count` column, the ratio is the revision
  count divided by words over 100. A 180 word post with
  25 revisions has a ratio of 13.89.
* With only a `content_length` column in characters, the
  word count is estimated as characters divided by 5, the
  usual rough average for an English word plus its
  following space.
* With neither column, the ratio falls back to a proxy:
  revisions per published version, and each post has
  exactly one published version, so the ratio is simply
  the revision count. That proxy is deliberately strict,
  so a post with more than `--ratio-limit` revisions is
  flagged, and the finding message says the proxy was
  used. Exporting a word count column gives the real
  ratio, so use it when the export offers one.

A ratio exactly at `--ratio-limit` (default 3) passes.
A word count of zero with revisions present gives an
infinite ratio and is flagged.

## What it checks

Errors, the ones that mean bloat, orphaned revisions, or
badly recorded data:

* `too-many-revisions`: a post with more revisions than
  `--max-revisions` (default 10). A post with exactly 10
  revisions passes. Applies to every status, drafts
  included.
* `stale-revisions`: a post whose oldest revision is more
  than `--retention-days` (default 365) before the
  `--as-of` date. An oldest revision exactly 365 days old
  passes.
* `high-revision-ratio`: a published post with more
  revisions per 100 words than `--ratio-limit`
  (default 3). A ratio exactly at the limit passes.
* `unknown-revision-author`: a revision author, or the
  last editor, that marks a deleted or unknown user:
  `deleted`, `unknown`, `removed`, `former user`,
  `user 0`, `id 0`, `anonymous`, or `guest`. Single words
  match on word boundaries, so a display name like
  `guesthouse` does not match, while phrases match as
  substrings, so `(deleted user)` matches. Each unknown
  author is reported separately.
* `revisions-no-published-version`: a draft, pending, or
  trashed post with at least one real (non-autosave)
  revision and no published version, so the work exists
  only as old copies. Published and scheduled posts are
  never flagged, and a draft whose revisions are all
  autosaves is flagged as autosave bloat instead.
* `autosave-exceeds-revisions`: a post with more autosaves
  than revisions, so one of the two counts is wrong.
* `newest-before-oldest`: a post whose newest revision
  date is before its oldest revision date, so one of the
  two dates is wrong.
* `malformed-row`: a row with the wrong number of fields.
  The row is skipped and reported, never a crash.
* `invalid-date`: an oldest or newest revision date that
  matches no known format. The row is still audited on
  the fields that did parse.
* `invalid-revision-count`: a revision count that is not
  a valid non-negative whole number. The count-based
  checks are skipped for that post.
* `invalid-autosave-count`: an autosave count that is not
  a valid non-negative whole number. The autosave checks
  are skipped for that post.
* `invalid-word-count`: a word count that is not a valid
  non-negative whole number. The ratio check is skipped
  for that post.
* `invalid-content-length`: a content length that is not
  a valid non-negative whole number. The ratio check is
  skipped for that post.
* `missing-title`: a post with no title, so it cannot be
  found by its title in the bloat table.

Warnings, patterns worth investigating:

* `autosave-bloat`: a draft or pending post whose
  revisions are all autosaves, so the post is autosave
  bloat with no real edit saved.
* `missing-revision-authors`: a post with revisions but
  no revision authors recorded, so the authors cannot be
  checked.
* `missing-last-editor`: a post with revisions but no
  last editor recorded, so the last edit cannot be traced
  to anyone.
* `missing-revision-date`: a post with revisions but no
  oldest or newest revision date recorded, so the
  retention check was skipped for that post. A date that
  was present but unreadable is an `invalid-date` error
  instead, not this warning as well.
* `missing-word-count`: a published post with no word
  count recorded, so the ratio check was skipped for that
  post.
* `missing-content-length`: a published post with no
  content length recorded (when the export has a content
  length column and no word count column), so the ratio
  check was skipped for that post.
* `unknown-status`: a status that is not one of the known
  statuses. The post is treated as not published.

The summary reports the post, published, and draft counts,
the total revisions and autosaves, and the counts of posts
over the cap, with stale revisions, with a high ratio,
with unknown authors, with autosave bloat, and with
revisions but no published version. The revision bloat
table lists the posts that have findings and a known
revision count, ranked by revision count highest first,
then by finding count, then by post id. The estimated
rows column is one row per revision plus the post itself,
since every revision is a row in wp_posts. The ratio
column shows the ratio for published posts with a word
count and `-` otherwise. Posts with an invalid revision
count are left out of the table.

## Usage

```bash
python3 wp_revision_doctor.py examples/revisions.csv --as-of 2026-12-03
```

Captured output:

```
ERROR [invalid-date] R-121: oldest_revision_date 'not-a-date' is not a readable date
ERROR [invalid-revision-count] R-122: revision_count 'abc' is not a valid non-negative whole number, so the revision count checks were skipped for this post
ERROR [malformed-row] row 24: row has 4 fields but the header has 10, so the row was skipped
ERROR [invalid-autosave-count] R-132: autosave_count 'x' is not a valid non-negative whole number, so the autosave checks were skipped for this post
ERROR [too-many-revisions] R-101: post has 42 revisions, more than the cap of 10, so old copies should be pruned
ERROR [stale-revisions] R-101: oldest revision is from 2023-03-15, 1359.0 days ago, more than the 365 day retention window, so revisions that old should be pruned
ERROR [unknown-revision-author] R-101: revision author 'deleted user' is a deleted or unknown user, so those revisions cannot be traced to anyone
ERROR [too-many-revisions] R-103: post has 25 revisions, more than the cap of 10, so old copies should be pruned
ERROR [stale-revisions] R-103: oldest revision is from 2024-01-05, 1063.0 days ago, more than the 365 day retention window, so revisions that old should be pruned
ERROR [high-revision-ratio] R-103: post has 13.89 revisions per 100 words, above the limit of 3.00 (180 words), so the post is edited far more than its size justifies
ERROR [unknown-revision-author] R-104: revision author 'unknown' is a deleted or unknown user, so those revisions cannot be traced to anyone
WARNING [autosave-bloat] R-105: draft has 6 revisions and every one is an autosave, so the post is autosave bloat with no real edit saved
ERROR [too-many-revisions] R-106: post has 12 revisions, more than the cap of 10, so old copies should be pruned
ERROR [high-revision-ratio] R-106: post has 4.80 revisions per 100 words, above the limit of 3.00 (250 words), so the post is edited far more than its size justifies
ERROR [too-many-revisions] R-107: post has 11 revisions, more than the cap of 10, so old copies should be pruned
ERROR [stale-revisions] R-107: oldest revision is from 2025-12-02, 366.0 days ago, more than the 365 day retention window, so revisions that old should be pruned
ERROR [revisions-no-published-version] R-108: post has 7 real revisions but no published version, so the work exists only as old copies; publish it or delete it
ERROR [newest-before-oldest] R-109: newest_revision_date 2026-10-15 is before oldest_revision_date 2026-11-01, so one of the two dates is wrong
ERROR [high-revision-ratio] R-110: post has 5.26 revisions per 100 words, above the limit of 3.00 (95 words), so the post is edited far more than its size justifies
ERROR [unknown-revision-author] R-110: last editor 'deleted user' is a deleted or unknown user, so the last edit cannot be traced to anyone
ERROR [too-many-revisions] R-111: post has 15 revisions, more than the cap of 10, so old copies should be pruned
ERROR [stale-revisions] R-111: oldest revision is from 2025-09-10, 449.0 days ago, more than the 365 day retention window, so revisions that old should be pruned
WARNING [missing-revision-authors] R-112: post has 2 revisions but no revision authors recorded, so the authors cannot be checked
WARNING [missing-last-editor] R-112: post has 2 revisions but no last editor recorded, so the last edit cannot be traced to anyone
ERROR [too-many-revisions] R-113: post has 31 revisions, more than the cap of 10, so old copies should be pruned
ERROR [stale-revisions] R-113: oldest revision is from 2024-02-10, 1027.0 days ago, more than the 365 day retention window, so revisions that old should be pruned
ERROR [unknown-revision-author] R-113: revision author 'guest' is a deleted or unknown user, so those revisions cannot be traced to anyone
WARNING [autosave-bloat] R-116: draft has 4 revisions and every one is an autosave, so the post is autosave bloat with no real edit saved
ERROR [too-many-revisions] R-117: post has 18 revisions, more than the cap of 10, so old copies should be pruned
ERROR [autosave-exceeds-revisions] R-124: post has 10 autosaves but only 8 revisions, so one of the two counts is wrong
ERROR [missing-title] R-125: post has no title, so it cannot be found by its title in the bloat table
ERROR [too-many-revisions] R-125: post has 14 revisions, more than the cap of 10, so old copies should be pruned
ERROR [too-many-revisions] R-128: post has 12 revisions, more than the cap of 10, so old copies should be pruned
ERROR [stale-revisions] R-128: oldest revision is from 2024-12-01, 732.0 days ago, more than the 365 day retention window, so revisions that old should be pruned
ERROR [revisions-no-published-version] R-128: post has 11 real revisions but no published version, so the work exists only as old copies; publish it or delete it
ERROR [revisions-no-published-version] R-129: post has 5 real revisions but no published version, so the work exists only as old copies; publish it or delete it
ERROR [too-many-revisions] R-130: post has 20 revisions, more than the cap of 10, so old copies should be pruned
ERROR [stale-revisions] R-130: oldest revision is from 2023-05-01, 1312.0 days ago, more than the 365 day retention window, so revisions that old should be pruned
ERROR [revisions-no-published-version] R-130: post has 20 real revisions but no published version, so the work exists only as old copies; publish it or delete it
ERROR [unknown-revision-author] R-130: revision author 'user 0' is a deleted or unknown user, so those revisions cannot be traced to anyone
WARNING [missing-word-count] R-131: post has no word count recorded, so the ratio check was skipped for this post
WARNING [unknown-status] R-133: status 'archived' is not a known status (published, draft, pending, private, trash, scheduled, future), so the post was treated as not published

Posts: 32, findings: 42, errors: 36, warnings: 6
Published: 24, drafts: 4, total revisions: 304, total autosaves: 38
Over cap: 10, stale revisions: 7, high ratio: 3, unknown authors: 5, autosave bloat: 2, no published version: 4

Revision bloat:
post     title                                  revisions autosaves est rows       oldest  ratio findings
R-101    How to Speed Up WordPress                     42         3       43   2023-03-15   2.90        3
R-113    WordPress Multisite Setup Guide               31         4       32   2024-02-10   1.77        3
R-103    WordPress Security Checklist                  25         2       26   2024-01-05  13.89        3
R-130    Old Page in Trash                             20         0       21   2023-05-01      -        4
R-117    Fixing WooCommerce Checkout Errors            18         0       19   2026-04-01   2.81        1
R-111    How to Add Google Analytics                   15         5       16   2025-09-10   2.88        2
R-125                                                  14         0       15   2026-07-15   2.59        2
R-128    Draft: Old Plugin Review                      12         1       13   2024-12-01      -        3
R-106    Migrate WordPress to a New Host               12         0       13   2026-01-20   4.80        2
R-107    WooCommerce Payment Gateways Explained        11         0       12   2025-12-02   0.52        2
R-104    Best Free SEO Plugins                         10         1       11   2025-12-03   2.38        1
R-108    Draft: Black Friday Deals Roundup              9         2       10   2026-09-01      -        1
R-124    WordPress Database Cleanup                     8        10        9   2026-10-10   0.87        1
R-105    How to Speed Up WordPress                      6         6        7   2026-08-01      -        1
R-131    WordPress Database Optimization                6         0        7   2026-10-01      -        1
R-110    Fixing the White Screen of Death               5         0        6   2026-03-01   5.26        2
R-129    Pending: Summer Sale Page                      5         0        6   2026-10-01      -        1
R-116    Draft: Holiday Gift Guide                      4         4        5   2026-11-10      -        1
R-121    How to Use WP-CLI                              4         0        5            -   0.93        1
R-109    WordPress 6.8 New Features                     3         0        4   2026-11-01   0.47        1
R-132    WordPress Cron Jobs                            3         0        4   2026-09-01   0.60        1
R-112    Contact Form 7 vs WPForms                      2         0        3   2026-07-01   0.18        2
R-133    Old Archived Page                              2         0        3   2026-10-01      -        1
```

The sample has 33 rows; the malformed row 24 is skipped, so
32 posts are audited. The headline numbers are 42 findings,
36 errors, 6 warnings, 304 total revisions, and 38 total
autosaves. R-101 is the worst post on the blog: 42 revisions
going back to 2023-03-15, 1359.0 days old, with a revision by
a deleted user, an estimated 43 wp_posts rows. R-103 is next
in ratio terms: 25 revisions on a 180 word post, 13.89
revisions per 100 words. R-130 is a trashed page with 20
revisions, revisions by user 0, and no published version.
R-104 passes both boundaries it sits on: exactly 10
revisions and an oldest revision exactly 365 days old.
R-107 fails the retention boundary by one day: its oldest
revision is 366.0 days old. R-119 and R-120 both sit exactly
on the ratio limit of 3.00 and pass. R-127 passes both
boundaries too: exactly 10 revisions and an oldest revision
exactly 365 days old. The scheduled post R-126 is correctly
skipped from the no-published-version check.

Use it as a CI gate: `--check` exits 1 when any error is
found, and 0 otherwise. On the sample above it exits 1:

```bash
python3 wp_revision_doctor.py examples/revisions.csv --as-of 2026-12-03 --check
```

On `examples/clean.csv`, four clean posts, it exits 0:

```bash
python3 wp_revision_doctor.py examples/clean.csv --as-of 2026-12-03 --check
```

```

Posts: 4, findings: 0, errors: 0, warnings: 0
Published: 3, drafts: 1, total revisions: 16, total autosaves: 1
Over cap: 0, stale revisions: 0, high ratio: 0, unknown authors: 0, autosave bloat: 0, no published version: 0

Revision bloat:
post     title                                  revisions autosaves est rows       oldest  ratio findings

All posts clean.
```

The clean file uses 2027 dates, so it also passes at the
default "now" with no `--as-of` flag. C-202 has exactly 10
revisions and passes the cap. The exact 365 day retention
boundary and the exact 3.00 ratio boundary are covered in
the test suite.

With `--strict`, `--check` also fails on warnings.
`examples/warnings-only.csv` has one post with no revision
authors, one with no last editor, and one autosave-only
draft, so it passes `--check` (exit 0) and fails
`--check --strict` (exit 1). With a cap of 50 the over-cap
posts drop out of the sample report:

```bash
python3 wp_revision_doctor.py examples/revisions.csv --as-of 2026-12-03 --max-revisions 50 --check
```

That run leaves 32 findings, 26 errors, and 6 warnings,
with over cap at 0. With a 2000 day retention window the
stale revisions drop out instead:

```bash
python3 wp_revision_doctor.py examples/revisions.csv --as-of 2026-12-03 --retention-days 2000 --check
```

That run leaves 35 findings, 29 errors, and 6 warnings,
with stale revisions at 0. With a ratio limit of 5 the
high-ratio posts mostly drop out:

```bash
python3 wp_revision_doctor.py examples/revisions.csv --as-of 2026-12-03 --ratio-limit 5 --check
```

That run leaves 41 findings, 35 errors, and 6 warnings,
with high ratio at 2: only R-103 at 13.89 and R-110 at
5.26 are still over. With a cap of 5 the over-cap posts
jump instead:

```bash
python3 wp_revision_doctor.py examples/revisions.csv --as-of 2026-12-03 --max-revisions 5 --check
```

That run leaves 51 findings, 45 errors, and 6 warnings,
with over cap at 19.

`--json` emits the summary, the bloat table, and the
findings as JSON, and `--out` writes the report to a file.

## Options

| Flag | Meaning |
| --- | --- |
| `--max-revisions` | A post with more revisions than this is flagged as over the cap (default: 10) |
| `--retention-days` | Revisions older than this many days are flagged as stale (default: 365) |
| `--ratio-limit` | A published post with more revisions per 100 words than this is flagged (default: 3) |
| `--as-of` | Date to compare revision dates against, for example 2026-12-03 (default: now) |
| `--json` | Emit JSON instead of text |
| `--check` | Exit 1 if any error is found |
| `--strict` | With --check, also exit 1 on warnings |
| `--out` | Write the report to a file |

## Edge cases

* A row with too many or too few fields is a malformed-row
  error and is skipped; the rest of the file is still
  audited.
* A bad date is an invalid-date error, and the row is still
  audited on the fields that did parse, so one bad date
  never hides the other problems on the post. A date that
  was present but unreadable is not also reported as a
  missing revision date.
* A post with exactly `--max-revisions` revisions passes
  the cap, an oldest revision exactly `--retention-days`
  old passes the retention check, and a ratio exactly at
  `--ratio-limit` passes the ratio check. All three
  thresholds are strict.
* Drafts, pending posts, and trashed posts with real
  revisions are flagged as having no published version;
  published and scheduled posts are never flagged, and a
  draft whose revisions are all autosaves gets the
  autosave-bloat warning instead of the no-published-version
  error. The revision cap and the retention check apply to
  every status, drafts included. The ratio check applies to
  published posts only.
* A post with an invalid revision count skips the
  count-based checks but is still checked for stale
  revisions and bad dates, and is left out of the bloat
  table. A post with an invalid autosave count skips the
  autosave checks.
* Unknown author markers match single words on word
  boundaries, so `guesthouse` does not match, and phrases
  as substrings, so `(deleted user)` matches. Each unknown
  author is reported separately. Missing authors and
  missing last editor are warned about only when the post
  actually has revisions.
* A blank line in the file is skipped silently. A post
  with no word count gets a missing-word-count warning
  and skips the ratio check; a post with an invalid word
  count gets an error instead, not the warning as well.
* `--as-of` makes runs reproducible: without it, the
  retention checks compare against the current time.

## Tests

```bash
python3 -m unittest discover -s tests -v
```

96 tests, all passing: date, integer, and author parsing,
header aliases and BOM handling, malformed rows, invalid
dates and counts, the revision cap at and around the
boundary, the retention window at and around the boundary,
the ratio at and around the limit with word count,
content length, and proxy sources, unknown authors in the
author list and the last editor, autosave bloat and
revisions with no published version across statuses,
autosaves exceeding revisions, newest before oldest dates,
missing titles, authors, editors, dates, and word counts,
bloat table ranking and estimated rows, summary counts,
text and JSON output, and `--check` and `--strict` exit
codes. The same 96 tests pass under pytest.

## License

MIT. See [LICENSE](LICENSE).
