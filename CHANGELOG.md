# Changelog

## Unreleased

* Reject non-finite revision ratio limits instead of silently skipping checks.

## 1.0.0 - 2026-12-03

Initial release.

* WordPress post revisions audit over a revisions CSV export:
  posts with more revisions than --max-revisions (default
  10), revisions older than --retention-days (default 365),
  published posts with more revisions per 100 words than
  --ratio-limit (default 3), revisions authored by deleted
  or unknown users, autosave-only bloat on drafts, posts
  with revisions but no published version, and bad data.
* A per-post revision bloat table with the posts that have
  findings, ranked by revision count highest first, then by
  finding count, then by post id, with autosave counts,
  estimated wp_posts rows (one row per revision plus the
  post itself), oldest revision dates, and ratios, so the
  worst posts are the ones to prune first, plus summary
  counts for published and draft posts, total revisions and
  autosaves, and each finding category.
* The ratio check needs a word count or a content length
  column. With a word count, the ratio is revisions per 100
  words. With only a content length in characters, the word
  count is estimated as characters divided by 5. With
  neither column, the ratio falls back to a proxy:
  revisions per published version, and each post has
  exactly one published version, so the ratio is simply the
  revision count, and the finding message says the proxy
  was used. Exporting a word count column gives the real
  ratio.
* All three thresholds are strict: a post with exactly
  --max-revisions revisions passes, an oldest revision
  exactly --retention-days old passes, and a ratio exactly
  at --ratio-limit passes.
* Drafts, pending posts, and trashed posts with real
  revisions are flagged as having no published version;
  published and scheduled posts are never flagged, and a
  draft whose revisions are all autosaves gets the
  autosave-bloat warning instead. The revision cap and the
  retention check apply to every status. The ratio check
  applies to published posts only.
* Unknown author markers match single words on word
  boundaries, so a display name like "guesthouse" does not
  match, and phrases as substrings, so "(deleted user)"
  matches. Each unknown author is reported separately.
  Missing authors and missing last editor are warned about
  only when the post actually has revisions.
* Data quality checks: malformed rows, invalid or missing
  revision dates, invalid revision, autosave, word count,
  and content length values, autosaves exceeding revisions,
  newest revision dates before oldest revision dates,
  missing titles, and unknown statuses. A bad date is
  reported as a finding and never crashes the run, and a
  date that was present but unreadable is not also reported
  as a missing revision date.
* Findings carry a post id, a rule name, a severity (error
  or warning), and a message; errors and warnings are
  counted in the summary.
* Text and --json output, --out file output, --max-revisions,
  --retention-days, --ratio-limit, and --as-of thresholds,
  and a --check CI gate that exits 1 on errors (and on
  warnings with --strict).
* Zero dependencies, Python 3.9 or newer.
