# Real-input round 1 (2026-12-20)

A fresh agent followed SKILL.md on realistic exports (inputs in `fixtures/real-round-1/`): QuickBooks Transaction List by Vendor and 1099 Transaction Detail, Chase and Bank of America CSVs, a full PayPal activity download, a Venmo statement, an Excel-saved checks and cash log (BOM, CRLF, parentheses), Xero Account Transactions and Payable Invoice Detail, and a W-9 vendors file. Wisconsin payer, tax year 2026.

Before fixes: 12 "need a 1099" and 9 "state only"; the hand count was 4, 1 check-first, 4 state-only. Two real 1099s were missed.
After fixes the output matches the hand count exactly (test `RealRound1.test_hand_count`).

| # | Finding | Fix | Test |
|---|---|---|---|
| 1 | Chase `DEBIT_CARD` not seen as card; Gusto payroll, transfers to savings, state tax and wire fees counted as contractor pay | underscores normalized; card descriptors (SQ *, POS, Chase Ink); payroll/tax/transfer/fee/card-payment exclusion list | test_bug1 |
| 2 | Books and bank counted twice; "Check 1047" became a payee | bank rows matched to book rows by check number, or amount within 10 days plus a name match, and left out; unmatched nameless checks listed under "Who was this?" | test_bug2 |
| 3 | QuickBooks Bill Payment rows are negative, so a payee netted to $0 | QuickBooks/Xero payment row types count their absolute amount | test_bug3 |
| 4 | QuickBooks Split and 1099 Box columns ignored: law firm marked exempt, a rent row became 1099-NEC | Split used for categories; 1099 Box decides the form; "law"/"retainer" means legal | test_bug4 |
| 5 | Xero bank Debit/Credit read backwards | Xero-style files read Debit as money in; `--debit-is` override | test_bug5 |
| 6 | Zelle reference codes, BofA `for "retainer"; Conf#`, wire text left in names; refunds not netted | better description cleanup (Zelle to/from, Conf#, DES:, BNF:, ORIG CO NAME:) | test_bug6 |
| 7 | Wire beneficiary account number leaked into outputs | names come from the BNF field only; long digit runs removed from names | test_bug7 |
| 8 | check_rules: c-corp + WI said state-only; "chase ink" not card; no `--rent` | fixed; `--rent` added | test_bug8 |
| 9 | Xero Payable Invoice Detail (which SKILL.md recommended) silently produced an empty report | invoice/bill reports are refused with an explanation; SKILL.md now recommends Account Transactions | test_bug9 |
| 10 | Venmo Charge payee wrong; PayPal withdrawal as payee; false "bank descriptions" warning; personal-account app payments silently excluded | Charge payee = From; withdrawals/transfers left out; warning only for bank files; note to confirm personal-account payments | test_bug10 |
| 11 | EINs masked like SSNs | EINs masked `**-***1234` | test_bug11 |

UX fixes: payees with only card, app or goods payments now show as "Only card, app or goods payments" instead of "under"; sub-threshold boxes no longer look like a second form; e-file count uses the real number of returns; net-negative payees get a note.
