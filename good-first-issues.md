# Good first issues

Seeded issues for new contributors. File each one on GitHub with
the `good first issue` and `help wanted` labels.

## 1. Report total estimated wp_posts rows in the summary

Title: Print the total estimated wp_posts rows

Description: The bloat table already shows estimated rows per
post (one row per revision plus the post itself), but the
summary never totals them, so a site owner cannot see the
size of the whole problem at a glance. Add one line to the
text summary after the total revisions line giving the total
estimated wp_posts rows across all posts with a known
revision count. Posts with an invalid revision count are
left out of the total, the same as the bloat table.

Difficulty: Easy

Acceptance criteria: the line appears for the sample file
reading 335 estimated rows (304 revisions across 31 posts
with a known count, plus one row per post); for the clean
file it reads 20 estimated rows (16 revisions across 4
posts); JSON output gains a matching `total_est_rows` key;
a test checks both files.

## 2. Add a per-status summary table

Title: Show a per-status breakdown after the summary

Description: Add a second table after the revision bloat
table, one row per status (status, posts, findings, errors),
so a site owner can see whether the bloat sits in published
posts, abandoned drafts, or the trash. Posts with an empty
status are grouped under `(no status)`. The malformed row
finding is not attached to a post and stays out of the
table.

Difficulty: Easy

Acceptance criteria: the table appears with the correct rows
for the sample file (published: 24 posts, 29 findings, 26
errors; draft: 4 posts, 6 findings, 4 errors; trash: 1 post,
4 findings, 4 errors; pending: 1 post, 1 finding, 1 error;
archived: 1 post, 1 finding, 0 errors; scheduled: 1 post, 0
findings, 0 errors); JSON output is unchanged; a test checks
the table rows.

## 3. Add a per-author revision table

Title: Show which authors left the most revisions behind

Description: Add a table after the revision bloat table, one
row per revision author (author, posts, unknown), counting
how many posts each author appears on in the revision
authors column, so a site owner can see whose editing
habits created the bloat and which authors are already
gone. Authors are split on semicolons and pipes, the same
as the unknown author check. The last editor column is not
counted here. The unknown column is yes when the author
matches the unknown author markers.

Difficulty: Easy

Acceptance criteria: the table appears with the correct rows
for the sample file (amir: 30 posts; sara: 5 posts; deleted
user: 1 post, unknown yes; unknown: 1 post, unknown yes;
guest: 1 post, unknown yes; user 0: 1 post, unknown yes),
sorted by posts highest first, then by author name; JSON
output is unchanged; a test checks the table rows.

## 4. Support a known users file

Title: Let teams pass a list of known usernames

Description: The unknown author check uses a fixed marker
list, but a site with a staffer actually named Guest, or an
author whose display name contains "unknown", gets a false
positive it cannot clear. Add a --users-file flag that
takes a text file with one known username per line. An
author entry that matches a name in the file, compared
case-insensitively with surrounding whitespace stripped,
is never flagged as unknown, even when it matches a marker.
When the flag is absent, current behavior is unchanged.

Difficulty: Easy

Acceptance criteria: with a users file containing amir, sara,
and guest, the sample file reports 4 unknown author findings
instead of 5 (the guest finding on R-113 is cleared, the
deleted user, unknown, user 0, and last editor findings
stay); with the flag absent the sample file still reports 5
unknown author findings; a missing users file exits 2 with
a readable error; a test covers both cases; README documents
the flag.
