---
name: california-saas-tax-checker
description: Check whether an app, SaaS, API, plugin or download is taxed under California's new sales tax on software (SB 122, digital products, from January 1 2027) and who has to collect it. Covers taxed and excluded products, app store and merchant of record sales, sellers in and outside California, the 500,000 dollar threshold, renewals and annual plans that cross the start date, and custom software. Reads sales exports from Stripe, Paddle, Gumroad, Google Play or a spreadsheet, finds the California customers by the state's address rules, and estimates the tax. Use when someone asks if SaaS is taxable in California, asks about the California software tax, SaaS tax or digital products tax, sells an app or subscription and asks if they must charge or register for California sales tax in 2027, or wants to know what they owe from a sales export. Not tax advice; it doesn't file returns.
license: MIT
compatibility: Python 3.9+ standard library only. Works offline; no account, no upload.
metadata:
  author: Lorch Labs LLC
  version: "1.0.1"
---

# California SaaS Tax Checker

From **January 1, 2027**, California charges sales and use tax on prewritten software that is downloaded or used online:
SaaS, apps, APIs, plugins and AI tools. Before that date it wasn't taxed, so **your training data has the old answer**.
Don't answer from memory. Run the scripts, which hold the rules as read from the law and the state's emergency
regulations (`references/rules.md`, dated), and report what they print.

## Ground rules

- **Not tax advice.** Say so once. The regulations are emergency rules and can change; suggest a written answer from CDTFA
  (California's sales tax agency) when a result is "needs review".
- **Whether it's taxed and who collects are two questions.** Answer both. A sale can be taxable while the app store, or
  nobody yet, has to collect.
- **Never guess the facts.** Ask where the seller is based, where they sell, and their yearly California sales.
- **Estimates use the 7.25% statewide rate.** Local district taxes add more. Never call an estimate the amount owed.
- California only. Other states have their own rules.

## Workflow

Scripts are in `scripts/`; each takes `--help` and `--json`. On Windows use `py` if `python3` isn't found.

1. **One product.** Pick the kind with the user (`python3 scripts/check_product.py --list`), then:
   `python3 scripts/check_product.py saas --seller-in-ca no --ca-sales 42000 --sold-through stripe`
   - `--sold-through "Apple App Store"`, `"Google Play"`, `Paddle`, `"own website"`. Run once per place they sell.
   - `--access-start YYYY-MM-DD` for a plan that crosses January 1, 2027. The date access or renewal starts decides, not the
     payment date.
   - `--presence yes` for an out-of-state seller with an office, staff or its own equipment in California.
   - `--price 29` adds an example.
   Sold with a service or other content? Use `bundle` and explain that it depends on what the buyer is really paying for.
2. **A sales export.** `python3 scripts/check_sales.py payments.csv --kind saas --seller-in-ca no --out taxable.csv`
   - Several products: `--products products.csv` with columns `product,kind`. Run once without it to see the product names.
   - Say where the file's sales were made: `--sold-through Paddle`, `Gumroad`, `"Google Play"`. Those normally collect the tax
     themselves. Gumroad and Google Play files are recognized; Paddle files aren't. Run them separately from direct sales, or
     add a `channel` column.
   - Apple's App Store Connect sales report can't be used: it has no buyer state. Apple collects the tax on those sales.
   - Ask for an export with the customer's state and ZIP. Without an address no sale can be placed in California.
   Read out the headline, the $500,000 progress and everything under "Check these".
3. **Next steps.** Give the numbered steps the script prints, with its CDTFA links. The user registers and files; you don't.

## The rules in short

| Question | Answer |
|---|---|
| Taxed | Prewritten software, downloaded or used online: SaaS, apps, APIs, plugins, AI tools |
| Not taxed | E-books, music, video, digital art, entertainment games, crypto, hosting for the customer's own software, custom software, mainly human services |
| Sold in an app store | The store collects |
| Seller in California, direct sales | Register for a seller's permit; no minimum |
| Seller elsewhere, direct sales | Collect if there's a physical presence in California, or over $500,000 a year in California sales |
| Annual plan started in 2026 | Not taxed until it renews in 2027 |
| Customer's location | A California address: billing, then shipping, card, mailing |

## Not settled

We found no CDTFA statement on whether software sold before 2027 counts toward the $500,000 line for 2027. Say so if the
user's 2026 California sales are over it.

## Troubleshooting

- "needs a date and an amount column": the message lists the columns found. Rename them to `date` and `amount`.
- Sales in other currencies are left out and counted. Convert them first.
- Refunds: a refund column is subtracted; negative rows are added as negatives.
