# Real-input round 1 (2026-12-22)

A fresh agent followed SKILL.md on exports built with the column names of Stripe, Paddle, Gumroad, Google Play and App Store
Connect, plus a messy hand-made sheet, and checked the totals with its own code. The files are synthetic; the headers are from
memory except Gumroad's, so a true export from each service is still worth trying.

Fixed, each with a test in `RealExports`: state spellings and ZIP-only rows dropped; euro amounts read as dollars; Gumroad
headers and refunds; Google Play sales and earnings headers, tax rows; store-only sellers told to register; a refund after the
$500,000 line giving a negative tax; same-day sales after the crossing; unreadable access dates; more date styles; title lines;
App Store Connect now gets a clear message; Apple Pay read as a store.

Right from the start: Stripe totals to the cent, 12-month address rule, Canada's "CA", December plans that start in January.

A code review the same day found eight more problems here (platform sales, refunds, type words, unit price, tax in totals,
the two-year threshold, overwriting an input). Tests: `ReviewRound1`.
