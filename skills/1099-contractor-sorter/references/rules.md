# 1099 rules used by the scripts (checked 2026-12-20)

## Federal

| Rule | Value | Source |
|---|---|---|
| 1099-NEC box 1, 1099-MISC boxes 1, 3, 6 | $2,000 or more per payee for payments made on or after Jan 1, 2026; $600 for 2025 and earlier | IRC 6041(a) as amended by P.L. 119-21 (One Big Beautiful Bill Act) sec. 70433; IRS Pub. 1099 (2026); Instructions for Forms 1099-MISC and 1099-NEC (Rev. December 2026) |
| Indexing | $2,000 adjusted for inflation for calendar years after 2026, rounded to $100 | same |
| Unchanged | royalties $10 (MISC box 2), gross proceeds to attorneys $600 (box 10), fish $600 (box 11), direct sales $5,000 | Instructions for Forms 1099-MISC and 1099-NEC |
| Backup withholding | 24% when a payee gives no TIN; threshold follows the $2,000 figure | IRC 3406(b)(6); Pub. 1099 (2026) |
| Which year | the year the payment was made (cash basis), not the invoice or filing date | Instructions |
| Card and payment apps | reported by the processor on Form 1099-K; leave them off your 1099-NEC/MISC. TPSO reporting: over $20,000 and over 200 transactions (restored by P.L. 119-21). | Instructions for 1099-MISC/NEC; IRC 6050W |
| Zelle, checks, ACH, wire, cash | yours to report (Zelle moves bank to bank; ACH is not a TPSO) | Instructions for Form 1099-K |
| Corporations | generally exempt, except attorney fees, medical and health care payments, fish, substitute payments | Instructions for 1099-MISC/NEC |
| LLCs | single-member (disregarded) or partnership LLCs get a 1099; LLCs taxed as C or S corporations don't | W-9 tax classification line |
| Goods | merchandise, freight, storage, telephone and similar are not reported | Instructions |
| E-file | required at 10 or more information returns in total (W-2s count) | T.D. 9972; Pub. 1099 (2026) |
| IRIS | the only IRS intake system from tax year 2026 (FIRE retired); free portal with CSV upload; needs an IRIS TCC (up to ~45 business days) | Pub. 1099 (2026) |

## Due dates for 2026 payments

| Form | Due | Why that date |
|---|---|---|
| 1099-NEC to recipient and IRS | Mon Feb 1, 2027 | Jan 31 is a Sunday. No automatic extension. |
| 1099-MISC to recipient | Feb 1, 2027 (Feb 16 if box 8 or 10) | Feb 15 is Washington's Birthday |
| 1099-MISC to IRS | Mar 1, 2027 paper, Mar 31, 2027 e-file | Feb 28 is a Sunday. Form 8809 = 30-day extension. |

## States (1099-NEC/MISC, 2026 payments)

Lower than the federal $2,000, read on the state's own site unless marked:

| State | Threshold | Source |
|---|---|---|
| Wisconsin | $600 | WI DOR "2025 Fall Tax Updates, Practitioner Q&A", Q33: Wisconsin law stays $600 until changed; Pub. 117. Forms under the federal threshold go straight to Wisconsin. |
| Mississippi | over $600 | MS DOR Withholding Tax Tables and Instructions 89-700-25 (revised 1/13/2026) |
| Montana | $600 | MT DOR Employer and Information Agent Guide (1099-NEC and 1099-MISC rows) |
| District of Columbia | $600 | DC OTR MyTax 1099/W-2G e-file specifications (nonresidents only if DC tax withheld) |
| New Jersey | $1,000 | NJ-WT; GIT-ER Form 1099 Information Reporting |
| Oklahoma | $750 | OAC 710:50-3-50 (2026 rules) |
| Alabama | $1,500 | Ala. Admin. Code r. 810-3-26-.01 |
| Hawaii | $600 (secondary source, verify) | HAR ch. 235; Form N-196 |

Arkansas uses $2,500 when no Arkansas tax is withheld (higher than federal). California follows federal. Many
states only want copies when you withheld their tax; Illinois, New York and New Mexico don't take 1099-NEC/MISC;
states with no income tax don't either. Rows marked "follows federal" in `scripts/rules1099.py` come from a
secondary state-by-state table (rahafinancials.com/1099-rules, reviewed 2026) and should be checked on the state's
site before relying on them.

## When to update

- The IRS announces the inflation-adjusted figure for 2027 payments (late 2026 or 2027): update `FEDERAL` and
  `federal_threshold()` in `scripts/rules1099.py`, and `RULES_CHECKED`.
- Wisconsin or another state changes its law to match federal: update `STATES`.
