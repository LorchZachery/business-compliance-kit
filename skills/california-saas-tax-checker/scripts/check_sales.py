#!/usr/bin/env python3
"""Read a sales export and find what California's digital products tax (from January 1, 2027) touches.

Reads CSV or tab-separated exports from Stripe, Paddle, Gumroad, Google Play or any spreadsheet. Finds California
customers by the address order in Regulation 1600(d), splits store sales from direct sales, uses the access start date
when there is one, counts progress to the $500,000 line, and estimates tax at the statewide rate.

Examples:
  check_sales.py stripe-payments.csv --kind saas --seller-in-ca no
  check_sales.py sales.csv --products products.csv --seller-in-ca yes --out taxable.csv
products.csv has the columns product,kind (kinds: check_product.py --list).
Not tax advice.
"""
import argparse
import csv
import datetime as dt
import io
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import catax as C  # noqa: E402

COLS = {
    "access": ["access start", "access start date", "service start", "period start", "subscription period start",
               "start date", "license start", "current period start (utc)"],
    "date": ["order charged date", "purchase date", "created date (utc)", "created (utc)", "transaction date", "date (utc)",
             "order date", "payment date", "charged date", "sale date", "invoice date", "date", "created", "created at"],
    "amount": ["sale price", "item price", "amount", "amount (buyer currency)", "gross", "gross sales", "total", "price",
               "subtotal", "charged amount"],
    "tax": ["tax", "tax amount", "sales tax", "taxes collected"],
    "refund": ["amount refunded", "refunded amount", "refund amount", "partial refund"],
    "full_refund": ["fully refunded"],
    "time": ["time", "purchase time (utc timezone)", "transaction time"],
    "currency": ["currency", "buyer currency", "transaction currency", "currency of sale"],
    "status": ["status", "payment status", "financial status", "order status"],
    "product": ["product title", "product name", "product", "item name", "item", "plan", "description", "sku id"],
    "channel": ["channel", "sold through", "store", "platform", "marketplace", "processor"],
    "customer": ["customer email", "buyer email", "email", "customer id", "customer", "buyer", "purchase email"],
    "type": ["transaction type", "type", "reporting category"],
}
# Address order from RTC 6010.5(b)(3)(B): billing, shipping, card, mailing. A plain column counts as billing.
PREFIXES = [["billing address", "billing", "customer address", "customer", "buyer", ""],
            ["shipping address", "shipping", "customer shipping address", "delivery"],
            ["card address", "card", "payment"], ["mailing address", "mailing"]]
STATE_WORDS = ["state", "state/province", "region", "province", "state of buyer", "state code"]
ZIP_WORDS = ["zip", "postal code", "zip code", "postcode", "zip/postal code", "postal code of buyer", "zip of buyer"]
COUNTRY_WORDS = ["country", "country code", "country of buyer"]
BAD_STATUS = re.compile(r"fail|cancel|void|declin|incomplete|requires|pending|uncollectible|draft", re.I)
UNPAID = re.compile(r"past.?due|billed|unpaid|open|ready", re.I)
# Rows that aren't sales, by the exact types Stripe, Google Play and similar exports use
NOT_A_SALE = re.compile(r"(?:payouts?|transfers?)(?: (?:failure|cancel|reversal|refund))?|(?:(?:google|stripe|paypal|processing|"
                        r"platform|application|network) )?fees?(?: refunds?| reversals?)?|(?:other |balance )?adjustments?|"
                        r"tax(?:es)?(?: refunds?| withholding)?|withdrawals?|top.?ups?", re.I)
WITH_TAX = {"total", "charged amount"}  # these include tax; "amount" and "gross" may
FOREIGN = re.compile(r"[€£¥₹₩₽]|\b(?:eur|gbp|cad|aud|jpy|inr|chf|nzd|sek|nok|dkk|brl|mxn)\b|\b(?:c|a|ca|au|nz)\$", re.I)
BLANK = {"n/a", "na", "none", "null", "unknown", "-", "--"}
DATE_FORMATS = ["%Y-%m-%d", "%m/%d/%Y", "%m/%d/%y", "%Y/%m/%d", "%b %d, %Y", "%B %d, %Y", "%d %b %Y", "%d-%b-%Y",
                "%d-%b-%y", "%Y.%m.%d", "%b %d %Y", "%B %d %Y"]
US = {"", "us", "usa", "united states", "united states of america"}
OTHER_STATES = set("""al ak az ar co ct de fl ga hi id il in ia ks ky la me md ma mi mn ms mo mt ne nv nh nj nm ny nc nd oh ok
or pa ri sc sd tn tx ut vt va wa wv wi wy dc pr gu vi as mp aa ae ap alabama alaska arizona arkansas colorado connecticut
delaware florida georgia hawaii idaho illinois indiana iowa kansas kentucky louisiana maine maryland massachusetts michigan
minnesota mississippi missouri montana nebraska nevada ohio oklahoma oregon pennsylvania tennessee texas utah vermont virginia
washington wisconsin wyoming""".split()) | {"new hampshire", "new jersey", "new mexico", "new york", "north carolina",
    "north dakota", "rhode island", "south carolina", "south dakota", "west virginia", "district of columbia", "puerto rico"}


def norm(h):
    h = re.sub(r"\s+", " ", (h or "").replace("\ufeff", "").replace("_", " ").strip().lower())
    return re.sub(r" \(\$\)$|\?$", "", h)  # Gumroad writes "Sale Price ($)" and "Fully Refunded?"


def parse_date(s):
    s = re.sub(r"[T ]\d{1,2}:\d{2}.*$", "", (s or "").strip())
    s = re.sub(r"(?i)^(mon|tue|wed|thu|fri|sat|sun)[a-z]*,? ", "", s)
    for f in DATE_FORMATS:
        try:
            return dt.datetime.strptime(s, f).date()
        except ValueError:
            pass
    return None


def clock(s):
    """Minutes after midnight, or None. Only used to put sales on the same day in order."""
    m = re.search(r"(\d{1,2}):(\d{2})(?::\d{2})?\s*([ap]m)?", s or "", re.I)
    if not m:
        return None
    h = int(m.group(1)) % 12 + (12 if m.group(3).lower() == "pm" else 0) if m.group(3) else int(m.group(1))
    return h * 60 + int(m.group(2))


def parse_amount(s):
    s = (s or "").strip()
    neg = s.startswith("(") and s.endswith(")") or "-" in s
    t = re.sub(r"[^\d.,]", "", s)
    if re.search(r",\d{1,2}$", t):  # 1.234,56
        t = t.replace(".", "").replace(",", ".")
    t = t.replace(",", "")
    try:
        return -float(t) if neg else float(t)
    except ValueError:
        return None


def read_table(path):
    """(normalized headers, headers as written, [(line number, cells)])"""
    with open(path, "rb") as fh:
        raw = fh.read()
    enc = "utf-16" if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig"
    try:
        text = raw.decode(enc)
    except UnicodeDecodeError:
        text = raw.decode("cp1252", "replace")
    head = "\n".join(text.split("\n")[:10])
    delim = max("\t;,", key=head.count)
    reader = csv.reader(io.StringIO(text), delimiter=delim)
    numbered = [(reader.line_num, r) for r in reader if any(c.strip() for c in r)]
    rows = [r for _, r in numbered]
    # Some exports have a title line or two above the headers
    known = {n for names in COLS.values() for n in names} | set(STATE_WORDS + ZIP_WORDS + COUNTRY_WORDS) | {"kind"}
    top = max(range(min(10, len(rows))), key=lambda i: (sum(norm(c) in known for c in rows[i]), -i), default=0)
    if len(rows) < top + 2:
        raise SystemExit("error: %s has no data rows" % path)
    return [norm(h) for h in rows[top]], rows[top], numbered[top + 1:]


def find(headers, names):
    return next((headers.index(n) for n in names if n in headers), None)


def address_columns(headers):
    """[(state column, zip column, country column)] in the law's order."""
    found, used = [], set()
    for group in PREFIXES:
        for p in group:
            cols = [find(headers, [("%s %s" % (p, w)).strip() for w in words])
                    for words in (STATE_WORDS, ZIP_WORDS, COUNTRY_WORDS)]
            if any(c is not None and c not in used for c in cols):
                used.update(c for c in cols if c is not None)
                found.append(cols)
    return found


def where(row, addresses):
    """'CA', 'other' or 'unknown'. Any California address given with the sale makes it a California sale."""
    seen = False
    for cols in addresses:
        state, zip_, country = [row[c].strip() if c is not None and c < len(row) else "" for c in cols]
        state, zip_, country = ["" if v.lower() in BLANK else v for v in (state, zip_, country)]
        s, us = re.sub(r"[.\s]+$", "", state.lower()).replace("us-", ""), country.lower().replace(".", "") in US
        if us and re.search(r"(?:^|[,\s])(?:ca|calif|california)$", s):
            return "CA"
        if us and s and s.split(",")[-1].strip() not in OTHER_STATES:
            state = ""  # not a state we can read, so let the ZIP decide or say unknown
        z = re.match(r"(\d{5})(-\d{4})?$", zip_)
        if not state and us and z and 90001 <= int(z.group(1)) <= 96162 and (country or len(zip_) >= 5):
            return "CA"
        if state or not us or (z and us):
            seen = True
    return "other" if seen else "unknown"


def load_products(path):
    headers, _, rows = read_table(path)
    p, k = find(headers, ["product", "product name", "name", "item"]), find(headers, ["kind", "type"])
    if p is None or k is None:
        raise SystemExit("error: the products file needs the columns product,kind")
    out = {}
    for _, r in rows:
        r = r + [""] * len(headers)
        kind = r[k].strip().lower()
        if kind not in C.KINDS:
            raise SystemExit("error: product %r has kind %r; use one of: %s" % (r[p], kind, ", ".join(C.KINDS)))
        out[norm(r[p])] = kind
    return out


def made_by(headers):
    """The store an export clearly comes from, by its own column names, or None."""
    h = set(headers)
    if {"purchase id", "purchase email", "sale price"} <= h:
        return "Gumroad"
    if {"order charged date", "sku id"} <= h or {"amount (merchant currency)", "sku id"} <= h:
        return "Google Play"
    return None


def read_sales(files, kind=None, products=None, sold_through=None):
    """(sales in order, counts of rows left out, notes) from the exports."""
    products = products or {}
    sales, notes = [], []
    skipped = {"bad_status": 0, "not_a_sale": 0, "no_date_or_amount": 0, "other_currency": 0}
    unread, unpaid, part_refunds, maybe_taxed = [], 0, 0, False
    for path in files:
        headers, original, rows = read_table(path)
        col = {k: find(headers, v) for k, v in COLS.items()}
        if "units" in headers and "customer price" in headers:
            raise SystemExit("error: %s looks like an App Store Connect sales report. It has no buyer state, so it can't show "
                             "California sales. Apple collects the tax on those sales." % os.path.basename(path))
        if col["amount"] is None or (col["date"] is None and col["access"] is None):
            raise SystemExit("error: %s needs a date and an amount column. Found: %s"
                             % (os.path.basename(path), ", ".join(h for h in original if h)))
        addresses = address_columns(headers)
        if not addresses:
            notes.append("%s has no state, ZIP or country column, so no sale can be placed in California." % os.path.basename(path))
        store = None if sold_through or col["channel"] is not None else made_by(headers)
        if store:
            notes.append("%s looks like a %s export, so its sales are treated as sold through %s. If you sold them yourself, "
                         "run again with --sold-through direct." % (os.path.basename(path), store, store))
        amount_name = headers[col["amount"]]
        for n, row in rows:
            get = lambda k: row[col[k]].strip() if col[k] is not None and col[k] < len(row) else ""  # noqa: E731
            if BAD_STATUS.search(get("status")):
                skipped["bad_status"] += 1
                continue
            if NOT_A_SALE.fullmatch(get("type").replace("_", " ")):
                skipped["not_a_sale"] += 1
                continue
            paid, access, amount = parse_date(get("date")), parse_date(get("access")), parse_amount(get("amount"))
            if (paid is None and access is None) or (get("access") and access is None) or amount is None:
                skipped["no_date_or_amount"] += 1
                unread.append("%s line %d" % (os.path.basename(path), n))
                continue
            if (get("currency") and get("currency").lower() not in ("usd", "us dollar", "us dollars", "$", "us$")) \
                    or FOREIGN.search(get("amount")):
                skipped["other_currency"] += 1
                continue
            unpaid += bool(UNPAID.search(get("status")))
            tax, refund, status = parse_amount(get("tax")) or 0, abs(parse_amount(get("refund")) or 0), get("status").lower()
            before_tax = (amount - tax) / amount if amount_name in WITH_TAX and amount else 1
            maybe_taxed |= bool(tax) and amount_name in ("amount", "gross", "gross sales")
            if "refunded" in status and not refund and amount > 0:
                if "partial" in status:
                    part_refunds += 1
                else:
                    amount = 0.0
            amount = (amount - refund) * before_tax
            if get("full_refund").lower() in ("1", "true", "yes"):
                amount = 0.0
            minute = clock(get("time"))
            if minute is None and col["date"] is not None:
                minute = clock(get("date"))
            product = get("product")
            sales.append({"file": os.path.basename(path), "line": n, "date": access or paid, "from_access": access is not None,
                          "minute": minute, "amount": amount, "product": product,
                          "kind": products.get(norm(product), kind), "customer": get("customer").lower(),
                          "channel": C.channel(get("channel") or sold_through or store or "direct"), "where": where(row, addresses)})
    sales.sort(key=lambda s: (s["date"], s["minute"] is None, s["minute"] or 0))
    if skipped["other_currency"]:
        notes.append("%d sales in other currencies were left out. Convert them to US dollars and run again." % skipped["other_currency"])
    if unread:
        notes.append("Couldn't read a date, access date or amount on: %s%s. Fix those rows if they are sales." %
                     ("; ".join(unread[:10]), " and %d more" % (len(unread) - 10) if len(unread) > 10 else ""))
    if unpaid:
        notes.append("%d sales are open, billed or past due. They are counted, because the tax depends on when access starts, "
                     "not on payment." % unpaid)
    if part_refunds:
        notes.append("%d partly refunded sales have no refund amount in the file, so they are counted in full." % part_refunds)
    if maybe_taxed:
        notes.append("The file has a tax column. If the amounts already include that tax, the estimate is a little high.")
    return sales, skipped, notes


def analyze(files, kind=None, products=None, sold_through=None, seller_in_ca=None, presence=False):
    """(report, the direct sales the estimate is based on)."""
    sales, skipped, notes = read_sales(files, kind, products, sold_through)

    # A California address in the last 12 months holds unless the buyer gives an exemption certificate: Reg. 1600(d)(3)(C)
    last_ca, moved = {}, []
    for s in sales:
        c = s["customer"]
        if c and s["where"] == "CA":
            last_ca[c] = s["date"]
        elif c and s["where"] == "other" and s["date"] >= C.START and c in last_ca and (s["date"] - last_ca[c]).days <= 365:
            moved.append(s)

    years, unknown_products, unknown_place = {}, {}, 0.0
    by_customer, crossed, running, peak = {}, {}, {}, 0.0
    after_crossing, same_day = set(), 0
    taxable = []
    for s in sales:
        y = str(s["date"].year)
        t = years.setdefault(y, {"ca_sales": 0.0, "ca_digital": 0.0, "marketplace": 0.0, "direct_taxable": 0.0,
                                 "needs_review": 0.0, "not_taxed": 0.0})
        if s["where"] == "unknown":
            unknown_place += s["amount"] if s["date"] >= C.START else 0
        if s["where"] != "CA":
            continue
        t["ca_sales"] += s["amount"]
        verdict = C.classify(s["kind"])["verdict"] if s["kind"] else C.REVIEW
        if not s["kind"]:
            unknown_products[s["product"] or "(no product name)"] = unknown_products.get(s["product"] or "(no product name)", 0) + s["amount"]
        if verdict == C.NOT_TAXED:
            t["not_taxed"] += s["amount"]
            continue
        t["ca_digital"] += s["amount"]
        if s["date"] < C.START:
            continue
        running[y] = running.get(y, 0) + s["amount"]
        peak = max(peak, running[y])
        if y in crossed or str(int(y) - 1) in crossed:  # this or last calendar year: RTC 6203(c)(4)
            after_crossing.add(id(s))
            same_day += s["minute"] is None and str(s["date"]) == crossed.get(y)
        if running[y] > C.NEXUS and y not in crossed:
            crossed[y] = str(s["date"])
        if s["customer"]:
            key = (s["customer"], y)
            by_customer[key] = by_customer.get(key, 0) + s["amount"]
        if s["channel"] in ("marketplace", "merchant-of-record"):
            t["marketplace"] += s["amount"]
        elif verdict == C.TAXABLE:
            t["direct_taxable"] += s["amount"]
            taxable.append(s)
        else:
            t["needs_review"] += s["amount"]

    for t in years.values():
        for k in t:
            t[k] = round(t[k], 2)
    after = [y for y in years if int(y) >= 2027]
    channels = {x["channel"] for x in sales if x["where"] == "CA" and x["date"] >= C.START
                and (not x["kind"] or C.classify(x["kind"])["verdict"] != C.NOT_TAXED)}
    # Only store sales in the file: the store collects. Any direct sale brings back the seller's own duty.
    through = next((c for c in ("merchant-of-record", "marketplace") if c in channels), "direct") \
        if channels and channels <= {"merchant-of-record", "marketplace"} else "direct"
    collect = C.duty(seller_in_ca, through, peak, presence)
    liable = taxable
    if seller_in_ca is False and not presence and crossed:
        # Refunds are left out here: they may be for sales made before the tax had to be collected
        liable = [s for s in taxable if id(s) in after_crossing and s["amount"] > 0]
        if any(s["amount"] < 0 for s in taxable):
            notes.append("Refunds weren't taken off the estimate, because they may be for sales made before you had to collect.")
        if same_day:
            notes.append("Some sales on the day you passed $500,000 have no time, so the order that day is a guess.")
    elif collect["who"] != "you":
        liable = []
    est = {}
    for s in liable:
        y = str(s["date"].year)
        est[y] = est.get(y, 0) + s["amount"]
    est = {y: v for y, v in est.items() if v > 0}
    if unknown_place > 0:
        notes.append("$%s of 2027 or later sales have no usable address. The law treats a sale as outside California only "
                     "if you made a reasonable effort to get the address (RTC 6054)." % format(unknown_place, ",.2f"))
    if unknown_products:
        notes.append("These products have no kind yet, so they are under 'needs review'. Pass --kind or --products.")
    if moved:
        notes.append("%d sales went to an address outside California, but the same customer gave a California address in the "
                     "12 months before. Get an exemption certificate (CDTFA-230-DPO) or treat them as California sales "
                     "(Reg. 1600(d)(3)(C)). They aren't in the totals." % len(moved))
    if sales and not any(s["from_access"] for s in sales) and any(s["date"].year == 2027 for s in sales):
        notes.append("No access start column, so the payment date was used. What counts is when access starts: a term that "
                     "began in 2026 isn't taxed, and one paid in 2026 that starts in 2027 is.")
    if not after:
        notes.append("Nothing in this file is dated 2027 or later, so nothing is taxed yet. The 2026 numbers show what "
                     "would have been touched.")
    if years.get("2026", {}).get("ca_digital", 0) > C.NEXUS:
        notes.append("Your 2026 California sales are over $500,000. We found no CDTFA statement on whether software sold "
                     "before 2027 counts toward that line for 2027. Ask CDTFA in writing before you rely on either answer.")
    return {"years": years, "threshold": C.NEXUS, "crossed_on": crossed, "duty": collect,
            "estimated_tax": {y: round(v * C.MIN_RATE + 1e-9, 2) for y, v in est.items()}, "rate": C.MIN_RATE,
            "unknown_products": {k: round(v, 2) for k, v in unknown_products.items()},
            "over_5m_customers": [{"customer": c, "year": y, "sales": round(v, 2)} for (c, y), v in by_customer.items()
                                  if v > C.BIG_CUSTOMER],
            "moved_customers": len(moved), "sales_read": len(sales), "skipped": skipped, "notes": notes,
            "checked": C.CHECKED, "disclaimer": C.DISCLAIMER}, liable


def usd(v):
    return ("-$" if v < 0 else "$") + format(abs(v), ",.2f")


def render(r):
    d = r["duty"]
    out = ["# California digital products tax: your sales", ""]
    if r["estimated_tax"]:
        out.append("**You likely owe California tax.** " + "; ".join(
            "%s: at least %s at the statewide %.2f%%" % (y, usd(v), r["rate"] * 100) for y, v in sorted(r["estimated_tax"].items()))
            + ". District taxes add more, by address.")
    elif d["who"] == "you":
        out.append("**You must register, but no direct taxable sale showed up in this file.**")
    elif d["who"] == "unknown":
        out.append("**Whether you must collect depends on where you are based.** Run again with --seller-in-ca yes or no.")
    else:
        out.append("**On these numbers you don't have to collect California tax yet.**")
    out += ["", "%s (%s)" % (d["why"], d["law"]), "",
            "| Year | All California sales | Digital products | Through a store or merchant of record | Direct, taxable | Direct, needs review | Not taxed |",
            "|---|---:|---:|---:|---:|---:|---:|"]
    for y, t in sorted(r["years"].items()):
        out.append("| %s | %s | %s | %s | %s | %s | %s |" % (y, usd(t["ca_sales"]), usd(t["ca_digital"]), usd(t["marketplace"]),
                                                             usd(t["direct_taxable"]), usd(t["needs_review"]), usd(t["not_taxed"])))
    out += ["", "The tax starts January 1, 2027, so earlier years show no taxable amount."]
    for y, t in sorted(r["years"].items()):
        if int(y) >= 2027:
            out.append("%s: %s of the $500,000 line for out-of-state sellers (%.0f%%)%s." % (
                y, usd(t["ca_digital"]), 100 * t["ca_digital"] / r["threshold"],
                ", passed on " + r["crossed_on"][y] if y in r["crossed_on"] else ""))
    if r["unknown_products"]:
        out += ["", "## Products to classify", ""] + ["- %s: %s" % (k, usd(v)) for k, v in
                                                      sorted(r["unknown_products"].items(), key=lambda x: -x[1])[:25]]
    if r["over_5m_customers"]:
        out += ["", "## Customers over $5 million", "",
                "Above that line the customer pays the tax to the state itself (RTC 6052, 6201.55). Get its direct payment certificate."]
        out += ["- %s, %s: %s" % (c["customer"], c["year"], usd(c["sales"])) for c in r["over_5m_customers"]]
    if r["notes"]:
        out += ["", "## Check these", ""] + ["- " + n for n in r["notes"]]
    s = r["skipped"]
    out += ["", "Read %d sales. Left out: %d failed, open or canceled, %d payouts or fees, %d with no date or amount, %d in other "
            "currencies." % (r["sales_read"], s["bad_status"], s["not_a_sale"], s["no_date_or_amount"], s["other_currency"]),
            "", "_%s_" % r["disclaimer"]]
    return "\n".join(out)


def write_rows(path, rows):
    keys = ["file", "line", "date", "amount", "product", "customer", "channel"]
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(keys + ["statewide_tax"])
        for s in rows:
            vals = [str(s[k]) for k in keys]
            vals = ["'" + v if v[:1] in "=+@" else v for v in vals]  # stop spreadsheets running a cell as a formula
            w.writerow(vals + ["%.2f" % (s["amount"] * C.MIN_RATE + 1e-9)])


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("files", nargs="+", help="sales exports, CSV or tab-separated")
    ap.add_argument("--kind", choices=list(C.KINDS), help="kind for every product not in --products")
    ap.add_argument("--products", help="CSV with product,kind")
    ap.add_argument("--sold-through", help="store or processor for files with no channel column (default: direct)")
    ap.add_argument("--seller-in-ca", choices=["yes", "no", "unknown"], default="unknown")
    ap.add_argument("--presence", choices=["yes", "no"], default="no")
    ap.add_argument("--out", help="write the taxable direct sales to this CSV")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    for p in a.files + ([a.products] if a.products else []):
        if not os.path.isfile(p):
            ap.error("no such file: " + p)
    if a.out and os.path.exists(a.out) and any(os.path.samefile(a.out, p) for p in a.files + ([a.products] if a.products else [])):
        ap.error("--out is one of the input files. Use a new file name, or your export would be overwritten")
    r, liable = analyze(a.files, a.kind, load_products(a.products) if a.products else None, a.sold_through,
                        {"yes": True, "no": False, "unknown": None}[a.seller_in_ca], a.presence == "yes")
    if a.out:
        write_rows(a.out, liable)
    print(json.dumps(r, indent=2) if a.json else render(r) + ("\n\nTaxable sales written to %s" % a.out if a.out else ""))
    return 0


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):  # Windows pipes default to cp1252, which can't print emoji
        if hasattr(_s, "reconfigure"):
            _s.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
