# 1099 Contractor Sorter

**Who needs a 1099 for 2026?** Give it a year of payment exports (QuickBooks, Xero, Wave, your bank, PayPal, Venmo) and it lists every contractor and vendor you must send a 1099-NEC or 1099-MISC, under the **new $2,000 threshold** for payments made in 2026 (it was $600).

A free agent skill for Claude, ChatGPT, Codex and other agents. Python standard library only; your files never leave your computer.

## Install

```bash
npx skills add LorchZachery/1099-contractor-sorter
```

Claude Code: `/plugin marketplace add LorchZachery/1099-contractor-sorter`, then `/plugin install 1099-contractor-sorter`.

## What it does

- Totals what you paid each payee in the year, by **payment date**, across all your files.
- Applies the right threshold for the year: **$2,000** for 2026 payments, $600 for 2025 and earlier, $10 for royalties.
- Leaves out what isn't yours to report: **credit card and PayPal/Venmo/Stripe payments** (the processor sends a 1099-K), goods and supplies, QuickBooks bills (it counts the payments), transfers, payroll, deposits, pending or refunded rows.
- Flags **corporations** (usually exempt, but attorneys and medical payments still get one), **LLCs** (check the W-9) and **missing W-9s**.
- Checks **states that kept a lower threshold**: Wisconsin, Mississippi, Montana, DC and Hawaii ($600), New Jersey ($1,000), Oklahoma ($750), Alabama ($1,500).
- Writes a report, a **filing worksheet** for IRIS or your filing service, **W-9 request emails** and the **due dates**.

## Ask your agent

- "Who needs a 1099 from my QuickBooks export?"
- "Do I need to file a 1099 for a contractor I paid $2,400 by Zelle?"
- "What's the 1099 threshold for 2026?"
- "When are 1099s due for 2026?"
- "I'm in Wisconsin. Do I still need to file 1099s under $2,000?"

## Example

```text
$ python3 scripts/sort_payments.py quickbooks.csv bank.csv paypal.csv --payer-state WI --vendors vendors.csv --out 1099-prep

| Payee               | Reportable total | Forms               | W-9 / TIN |
| Mesa Property Group | $3,000.00        | 1099-MISC $3,000.00 | on file   |
| Jenna Torres Design | $2,450.00        | 1099-NEC $2,450.00  | on file   |
| Dana Kim            | $2,100.00        | 1099-NEC $2,100.00  | missing   |

State 1099 only: Carla Mendes $1,700.00 (WI, $600)
Left out: card or payment app (1099-K) $7,700.00; goods $6,600.00
1099-NEC due Monday, February 1, 2027 (no automatic extension)
```

## Questions

**What is the 1099 threshold for 2026?** $2,000 per payee for payments made in 2026, for Form 1099-NEC and most 1099-MISC boxes (rents, medical, other income). It was $600 for 2025 payments. Royalties stay at $10. The $2,000 figure is adjusted for inflation after 2026.

**When are 1099s due for 2026 payments?** 1099-NEC is due to contractors and the IRS on Monday, February 1, 2027, because January 31 is a Sunday. There is no automatic extension for 1099-NEC.

**Do I send a 1099 for PayPal, Venmo or credit card payments?** No. The card processor or payment app reports those on Form 1099-K. Zelle, checks, ACH, wire and cash payments are yours to report.

**Which states kept $600?** Wisconsin, Mississippi, Montana, DC and Hawaii. New Jersey uses $1,000, Oklahoma $750 and Alabama $1,500. You may owe one of these states a 1099 even when no federal form is due.

**Do I send a 1099 to an LLC?** Usually yes, unless its W-9 says it is taxed as a C or S corporation.

## Scripts

| Script | What it does |
|---|---|
| `sort_payments.py` | Reads your exports and sorts every payee: needs a 1099, check first, state only, under, exempt. `--out` writes the report, payees.csv, filing-worksheet.csv and w9-requests.md. |
| `check_rules.py` | Thresholds, due dates, one payment, one state or every state, without a file. |

## Rules covered (checked 2026-12-20)

IRC 6041(a) as amended by P.L. 119-21 section 70433; IRS Publication 1099 (2026) and the Instructions for Forms 1099-MISC and 1099-NEC (Rev. December 2026); state sources in [rules.md](skills/1099-contractor-sorter/references/rules.md). Not tax advice: confirm the list with your accountant.

## License

[MIT](LICENSE)

<sub>Made by Lorch Labs LLC · [lorchlabs.com](https://lorchlabs.com) · [admin@lorchlabs.com](mailto:admin@lorchlabs.com)</sub>
