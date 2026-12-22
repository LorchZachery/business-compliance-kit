---
name: 1099-contractor-sorter
description: 1099 rules changed for 2026, so use this instead of answering from memory. Finds who needs a 1099 from CSV exports (QuickBooks, Xero, Wave, a bank, PayPal, Venmo), totals what each contractor or vendor was paid by payment date, applies the new 2026 threshold (1099-NEC and most 1099-MISC only at 2,000 dollars or more for payments made in 2026, up from 600), leaves out card and PayPal/Venmo/Stripe payments (reported on 1099-K), goods, bills and transfers, flags corporations, LLCs and missing W-9s, and lists states that keep a lower threshold (Wisconsin, Mississippi, Montana, DC, Hawaii, New Jersey, Oklahoma, Alabama). Writes a report, a filing worksheet for IRIS, W-9 request emails and the due dates (1099-NEC due February 1 2027, no automatic extension). Use when someone asks who needs a 1099, do I need to file a 1099 for a contractor, what the 1099 threshold is for 2026, when 1099s are due, the $2,000 1099 rule, 1099 deadline, 1099-NEC vs 1099-MISC, or wants a 1099 list from their books. Not tax advice.
license: MIT
compatibility: Python 3.9+ standard library only. Works offline; files never leave the computer.
metadata:
  author: Lorch Labs LLC
  version: "1.0.1"
---

# 1099 Contractor Sorter

For payments made in **2026**, a business files Form 1099-NEC (and most 1099-MISC boxes) only for payees it paid
**$2,000 or more** in the year, up from $600. The forms are due **Monday, February 1, 2027**. This is newer than your
training data, and several states kept $600. **Don't answer from memory or add up payments in your head**: run the
scripts, which hold the rules as checked (`references/rules.md`, dated), and report what they print.

## Ground rules (always)

- **Not tax advice.** Say so once. The output is a preparation list for the user or their accountant to confirm.
- **Never ask for or write out full SSNs or EINs.** The vendors file only needs to say whether a TIN is on file
  (`yes`), or the script masks it to the last 4 digits. Don't paste TINs into chat.
- **The year is the payment year.** A December 2025 check uses $600; a January 2026 payment uses $2,000.
- **Per payee, per year.** All payments to the same person add up, across every file and method.
- **Card and payment-app payments are not the user's to report** (the processor issues a 1099-K). Zelle, checks,
  ACH, wire and cash are.
- Report numbers exactly as the script prints them.

## Workflow

Scripts are in `scripts/`. Every script takes `--help` and `--json`.

1. **Get the exports.** Ask for every place they paid people from in the year, as CSV:
   - QuickBooks Online: Reports > *Transaction List by Vendor* (or *1099 Transaction Detail*), this year, export CSV.
   - Xero: Reports > *Account Transactions* for the bank account (not Payable Invoice Detail: invoices aren't
     payments, and the script refuses invoice reports). Wave / FreshBooks: expense or bill-payment export.
   - Bank or credit union: account activity CSV (checks, ACH, Zelle, wires).
   - PayPal: Activity > Statements > *Activity download* (CSV); Venmo: statement CSV.
   An Excel file: save it as CSV first.
2. **Optional vendors file** (makes it much better): a CSV with `Name, TIN, Entity, State, Aliases, Address, City,
   ZIP, Email`. `TIN` can just be `yes` / blank. `Entity` = the W-9's tax classification (individual, sole
   proprietor, LLC partnership, C corporation, S corporation). `Aliases` (separated by `;`) merges names that differ
   between the bank and the books.
3. **Run the sort:**
   `python3 scripts/sort_payments.py qb.csv bank.csv paypal.csv --year 2026 --payer-state WI --vendors vendors.csv --out 1099-prep`
   - `--payer-state` = where the business is. It adds state-only filings for states with a lower threshold.
   - Columns are detected by name. If a file is skipped or a warning says a column wasn't found, rerun with
     `--date-col`, `--payee-col`, `--amount-col`, `--method-col` or `--memo-col`.
   - If totals look sign-flipped (deposits counted, payments missing), rerun with `--sign negative` or `--sign positive`
     (for Debit/Credit files: `--debit-is out` for a bank statement, `--debit-is in` for a ledger/Xero view).
   - Books **and** bank together is fine: a bank row that matches a books row (same check number, or same amount
     within 10 days and a matching name) is left out as a copy. Bank checks with no name and no match go to
     **Who was this?**: ask the user who each check paid, add them to a small CSV (`Paid To, Date, Amount, Method`)
     and run again.
   - Payroll (Gusto, ADP...), tax payments, transfers between their own accounts, card and loan payments and bank
     fees are left out automatically.
4. **Walk the user through the report** in this order: *Need a 1099*, *Check these first* (names that look like
   corporations: ask them to look at the W-9 box), *State 1099 only*, *Get a W-9 from*, *Close to the line*, then
   *Who was this?*, then *Left out* (so they see what was excluded and why). Read the **Files read** section: check each file's detected
   columns and the "payments are" line, and any **Warning**. Payees whose names came from bank descriptions may need
   aliases to merge.
5. **Files written with `--out`:** `1099-report.md`, `payees.csv` (every payee with totals per box),
   `filing-worksheet.csv` (one row per form, columns to copy into the IRIS CSV template or their filing service;
   they fill in the TIN from the W-9), `w9-requests.md` (a short email per payee missing a W-9).
6. **Quick questions without a file:**
   - `python3 scripts/check_rules.py payment 2400 --method zelle --payee-type llc --state WI`
   - `python3 scripts/check_rules.py threshold --year 2026` / `dates --year 2026` / `state MS` / `states --all`

## How it decides (details and sources in references/rules.md)

| Situation | Result |
|---|---|
| Services, paid by check, ACH, wire, Zelle or cash, total >= threshold | 1099-NEC box 1 |
| Rent (rent, lease) | 1099-MISC box 1 |
| Medical or health care | 1099-MISC box 6 (reported even to corporations) |
| Royalties | 1099-MISC box 2 at $10 |
| Attorney / legal fees | 1099-NEC, even to corporations and law firms |
| Paid by credit/debit card, PayPal, Venmo, Stripe, Square business payments | left out: processor files 1099-K |
| PayPal/Venmo friends-and-family transfer | counted, with a note to confirm |
| Goods, supplies, freight, phone, software, travel, payroll, transfers | left out |
| QuickBooks *Bill*, estimate, invoice, deposit rows | left out (the payment rows are counted) |
| Pending, refunded, cancelled, non-USD rows | left out |
| Vendor file says C or S corporation | exempt (unless legal or medical) |
| Name ends in Inc/Corp/Co, no vendor file | "check first" |
| Under federal threshold but over a state's lower figure | "state 1099 only" |

## Troubleshooting

- Wrong year picked: pass `--year`. The default is the year most rows fall in.
- A payee shows twice (e.g. "DANA KIM WEB DEV" and "Dana Kim"): add the other name to `Aliases` in the vendors file.
- No payment method column (QuickBooks expenses often lack one): payments are counted as check/bank and flagged.
  Ask whether any were paid by card or PayPal.
- 10 or more returns in total (W-2s count too): they must e-file. IRIS is free and takes a CSV upload but needs an
  IRIS TCC, which can take weeks; a filing service is the fast route close to the deadline.
- After the IRS announces the inflation-adjusted figure for 2027 payments, `--year 2027` prints a warning until the
  rules are updated.
