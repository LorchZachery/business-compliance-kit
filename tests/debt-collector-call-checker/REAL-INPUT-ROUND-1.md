# Real-input round 1 (2026-12-22)

A fresh agent followed SKILL.md on an Android call log, two carrier files, three dialer exports and a messy typed log, and
checked every finding by hand against `references/rules.md`. The files are synthetic and most headers are from memory.

Fixed, each with a test in `RealExports`: dialer dispositions hidden by the direction column; exports with no direction read
backwards; carrier From/To and Type=Voice files; minutes columns; account number columns; consent calls counted federally; UTC
times read as Eastern; the person's own unanswered call counted as a response; seven days that cross New Year; opted-out
channels missing from the next date; numeric Android types; company-suffix name variants; exactly 8 a.m.

Right from the start: period boundaries, separate accounts, not-counted contacts, stop requests, federal counting.

A code review the same day found nine more here (stop requests with no account, importing twice, "No Contact", federal stop
requests, letters citing rules that don't apply, blocked calls, Eastern Time). Tests: `ReviewRound1`.
