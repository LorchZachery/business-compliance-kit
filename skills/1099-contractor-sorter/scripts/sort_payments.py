#!/usr/bin/env python3
"""Sort a year of payment exports into who needs a 1099-NEC or 1099-MISC.

Reads CSV exports from QuickBooks, Xero, Wave, FreshBooks, a bank, PayPal, Venmo or any spreadsheet. Totals
payments per payee by payment date, leaves out card and payment-app payments (the processor reports those on
Form 1099-K), goods and non-payment rows, flags corporations and missing W-9s, applies the federal threshold for
the payment year ($2,000 for 2026 payments, $600 before) and state thresholds that stay lower (Wisconsin,
Mississippi, Montana, DC, Hawaii, New Jersey, Oklahoma, Alabama).

Examples:
  python3 sort_payments.py quickbooks.csv bank.csv --year 2026 --payer-state WI
  python3 sort_payments.py export.csv --vendors w9s.csv --out 1099-prep
  python3 sort_payments.py export.csv --json
Not tax advice: a preparation list for you or your accountant to confirm.
"""
import argparse
import collections
import csv
import datetime as dt
import io
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rules1099 as R  # noqa: E402

# ---------- column detection ----------

COLS = {
    "date": ["payment date", "date paid", "paid date", "transaction date", "posting date", "posted date", "date",
             "datetime", "created", "time"],
    "payee": ["payee", "vendor", "vendor name", "supplier", "contact", "contact name", "name", "paid to", "to",
              "recipient", "merchant", "counterparty", "beneficiary"],
    "amount": ["amount paid", "payment amount", "amount (total)", "amount", "total", "gross", "net amount", "value",
               "amount (usd)"],
    "debit": ["debit", "debit amount", "withdrawal", "withdrawals", "money out", "paid out", "spent"],
    "credit": ["credit", "credit amount", "deposit", "deposits", "money in", "paid in", "received"],
    "method": ["payment method", "method", "payment type", "paid with", "funding source", "pay method",
               "payment account", "bank account", "paid from"],
    "type": ["transaction type", "type", "txn type", "kind", "source"],
    "num": ["num", "check number", "check or slip #", "check #", "check no", "check no.", "ref no", "no."],
    "box": ["1099 box", "1099 box type", "1099 type", "box"],
    "split": ["split", "expense account", "category account"],
    "memo": ["memo", "description", "memo/description", "details", "note", "notes", "narrative", "reference",
             "item", "product/service", "line description"],
    "category": ["category", "account", "gl account", "account name", "class"],
    "status": ["status", "payment status", "transaction status"],
    "email": ["email", "to email address", "recipient email", "payee email"],
    "currency": ["currency"],
}


def _norm_header(h):
    return re.sub(r"\s+", " ", (h or "").replace("\ufeff", "").strip().lower())


def detect_columns(headers, overrides=None):
    hs = [_norm_header(h) for h in headers]
    found = {}
    used = set()
    for key in ["date", "debit", "credit", "amount", "method", "type", "num", "box", "email", "payee", "memo",
                "split", "category", "status", "currency"]:
        for cand in COLS[key]:
            for i, h in enumerate(hs):
                if i in used:
                    continue
                if h == cand:
                    found[key] = i
                    used.add(i)
                    break
            if key in found:
                break
    # Venmo: From / To; payee is To
    if "to" in hs and "from" in hs:
        found["payee"] = hs.index("to")
    for key, name in (overrides or {}).items():
        if name is None:
            continue
        n = _norm_header(name)
        if n not in hs:
            raise SystemExit(f"error: column '{name}' not found. Columns: {', '.join(h for h in headers if h)}")
        found[key] = hs.index(n)
    return found


# ---------- value parsing ----------

DATE_FORMATS = ["%Y-%m-%d", "%m/%d/%Y", "%m/%d/%y", "%d-%b-%Y", "%d %b %Y", "%b %d, %Y", "%B %d, %Y", "%Y/%m/%d",
                "%m-%d-%Y", "%d/%m/%Y", "%Y%m%d"]


def parse_date(s):
    s = (s or "").strip()
    if not s:
        return None
    s = re.sub(r"(T|\s)\d{1,2}:\d{2}(:\d{2})?(\.\d+)?\s*([AaPp][Mm])?\s*(Z|[+-]\d{2}:?\d{2}|[A-Z]{2,4})?$", "", s)
    s = s.strip().rstrip(",")
    for f in DATE_FORMATS:
        try:
            return dt.datetime.strptime(s, f).date()
        except ValueError:
            pass
    return None


def parse_amount(s):
    s = (s or "").strip()
    if not s:
        return None
    bare = re.sub(r"[\s$\u20ac\u00a3]|USD|EUR|GBP", "", s)
    neg = (bare.startswith("(") and bare.endswith(")")) or bare.startswith("-") or bare.endswith("-")
    t = re.sub(r"[^\d.,]", "", s)
    if not t or not re.search(r"\d", t):
        return None
    if "," in t and "." in t and t.rfind(",") > t.rfind("."):
        t = t.replace(".", "").replace(",", ".")  # 1.234,56
    elif t.count(",") and t.count(".") == 0 and re.search(r",\d{2}$", t):
        t = t.replace(",", ".")  # 1234,56
    t = t.replace(",", "")
    try:
        v = float(t)
    except ValueError:
        return None
    return -v if neg else v


# ---------- classification ----------

CARD_RE = re.compile(r"\b(credit card|debit card|card|visa|mastercard|master card|amex|american express|discover|"
                     r"cc|chase sapphire|chase ink|ink business|ink cash|ink preferred|sq \*|tst\*|pos)\b", re.I)
APP_RE = re.compile(r"\b(paypal|venmo|cash ?app|square|stripe|etsy|ebay|upwork|fiverr|airbnb|shopify payments)\b",
                    re.I)
BANK_RE = re.compile(r"\b(check|chk|cheque|checking|savings|ach|wire|zelle|quickpay|cash|bill ?pay|direct deposit|"
                     r"e-?transfer|bank transfer|online transfer|eft|money order|bank)\b", re.I)
PERSONAL_APP_RE = re.compile(r"\b(friends and family|friends & family|personal|f&f)\b", re.I)

GOODS_RE = re.compile(r"\b(supplies|materials?|inventory|merchandise|goods|parts|equipment purchase|hardware|freight|"
                      r"shipping|postage|ups|fedex|usps|telephone|phone bill|cell phone|internet|utilit(y|ies)|"
                      r"electric|gas bill|water bill|storage|software|subscription|saas|office supplies|"
                      r"cost of goods|cogs|meals|travel|airfare|hotel|fuel|gasoline|bank fees?|interest|"
                      r"loan|transfer to savings|owner draw|payroll|wages|salary|taxes|insurance premium)\b", re.I)
# Service words win over goods words: "software development", "parts and labor", a Contract labor account.
SERVICE_RE = re.compile(r"\b(contract labor|contractors?|subcontract\w*|professional (services|fees)|consult\w*|"
                        r"labou?r|development|developer|programming|design services|installation|repairs? services|"
                        r"freelance\w*|1099)\b", re.I)
RENT_RE = re.compile(r"\b(rent|lease|office space|storage unit rent|equipment rental)\b", re.I)
LEGAL_RE = re.compile(r"\b(attorney|attorneys|lawyer|legal|law|law firm|law office|esq|retainer)\b", re.I)
MEDICAL_RE = re.compile(r"\b(medical|health care|healthcare|doctor|physician|clinic|dental|chiropract\w*|"
                        r"therap(y|ist)|nurse)\b", re.I)
ROYALTY_RE = re.compile(r"\broyalt(y|ies)\b", re.I)
PRIZE_RE = re.compile(r"\b(prize|award|contest|sweepstakes)\b", re.I)

NON_PAYMENT_TYPES = re.compile(r"^(bill|purchase order|estimate|vendor credit|invoice|sales receipt|journal entry|"
                               r"credit memo|deposit|transfer|bank transfer|payment received|receive money|"
                               r"receive payment|charge|delayed charge|time ?activity|general currency conversion|"
                               r"general withdrawal|standard transfer|instant transfer|transfer to bank|"
                               r"general card withdrawal|account transfer|acct xfer|fee transaction|opening balance)$", re.I)
# QuickBooks / Xero row types that are money paid out: count the absolute amount.
PAYMENT_TYPES = re.compile(r"^(bill payment|bill payment \(check\)|bill payment \(credit card\)|check|expense|"
                           r"cash expense|credit card expense|spend money|payable payment|bill pmt|bill pmt -check|"
                           r"bill pmt -ccard|payment)$", re.I)
# Not contractor pay at all: payroll, taxes, own transfers, card and loan payments, bank fees.
NOT_CONTRACTOR_RE = re.compile(
    r"\b(gusto|adp|paychex|rippling|justworks|trinet|onpay|patriot payroll|intuit payroll|quickbooks payroll|"
    r"net pay|payroll|irs usataxpymt|usataxpymt|eftps|dept revenue|department of revenue|dept of revenue|"
    r"taxpaymnt|franchise tax|tax payment|state tax|wire fee|service charge|monthly service fee|overdraft|"
    r"nsf fee|card payment|credit card payment|crd pmt|crd autopay|card autopay|credit crd|loan payment|"
    r"online transfer to sav|transfer to sav|transfer to chk|transfer to savings|transfer to checking|"
    r"banking transfer|acct xfer|withdraw to|owner draw|owners draw|owner distribution|owners distribution|"
    r"shareholder distribution|member distribution)\b", re.I)
CARD_TYPES = re.compile(r"(credit card|cc expense|card expense|card charge)", re.I)
BAD_STATUS = re.compile(r"(pending|denied|declined|cancel|fail|refunded|reversed|void|held|unclaimed)", re.I)

CORP_RE = re.compile(r"(,?\s+(inc|incorporated|corp|corporation|co|company|ltd|limited|plc|p\.?c|"
                     r"professional corporation)\.?)$", re.I)
LLC_RE = re.compile(r"(,?\s+(l\.?l\.?c|pllc|l\.?l\.?p|llp|lp|l\.p)\.?)$", re.I)

BANK_PAYEE_NOISE = re.compile(
    r"^(pos |debit |purchase |payment to |payment |online (transfer|payment) to |zelle (payment )?(to|from) |zelle |"
    r"ach (debit|payment|withdrawal) |ach |wire (transfer )?(to |out )?|bill ?pay(ment)? (to )?|check ?#?\d* ?|"
    r"chk ?#?\d* ?|venmo (payment )?(to )?|paypal (inst xfer|transfer) ?|recurring |web pmt |ext trnsfr |"
    r"quickpay (with zelle )?(payment )?(to|from) )+", re.I)
BARE_CHECK_RE = re.compile(r"^\s*(check|chk|cheque)\s*#?\s*(\d+)\s*$", re.I)
def payee_key(name):
    n = (name or "").lower()
    n = re.sub(r"[\u2019']", "", n)
    n = re.sub(r"[^a-z0-9& ]+", " ", n)
    n = re.sub(r"\b(llc|l l c|pllc|inc|incorporated|corp|corporation|co|ltd|the)\b", " ", n)
    n = re.sub(r"\band\b", "&", n)
    return re.sub(r"\s+", " ", n).strip()


# Words too common in business names to show two names are the same payee.
GENERIC_NAME_WORDS = {"&", "consulting", "consultants", "services", "service", "solutions", "group", "design",
                      "designs", "company", "studio", "studios", "associates", "partners", "pc", "pa", "llp", "lp",
                      "law", "office", "firm", "construction", "cleaning", "plumbing", "electric", "landscaping",
                      "marketing", "media", "creative", "tech", "technologies", "llc", "inc", "co", "of", "and",
                      "ach", "payment", "pmt", "debit", "credit", "online", "transfer", "zelle", "to", "from"}


def same_payee_words(a, b):
    """Two payee-key word sets name the same payee: a distinctive word is shared."""
    return bool((a & b) - GENERIC_NAME_WORDS)


def clean_bank_payee(desc):
    d = re.sub(r"\s+", " ", (desc or "")).strip()
    m = re.search(r"\bBNF:\s*(.+?)\s+(ID:|BNF BK:|PMT DET:|$)", d, re.I)  # Chase wire beneficiary
    if m:
        return m.group(1).strip()
    m = re.search(r"\bORIG CO NAME:\s*(.+?)\s+(ORIG ID:|DESC DATE:|CO ENTRY|$)", d, re.I)  # ACH originator
    if m:
        return m.group(1).strip()
    if BARE_CHECK_RE.match(d):
        return d
    d = re.split(r"\s+DES:|\s+for \"|;\s|\s+Conf(irmation)?#|\s+transaction#", d, flags=re.I)[0]
    d = BANK_PAYEE_NOISE.sub("", d)
    d = re.sub(r"\b(ref|conf|confirmation|id|ppd|ccd|web|trace)[#:]?\s*\w*$", "", d, flags=re.I)
    d = re.sub(r"\s+(?=[A-Za-z0-9]*\d)(?=[A-Za-z0-9]*[A-Za-z])[A-Za-z0-9]{8,}$", "", d)  # Zelle ref codes
    d = re.sub(r"\s+\d{4,}.*$", "", d)  # trailing reference numbers
    d = re.sub(r"\s+(on )?\d{1,2}/\d{1,2}(/\d{2,4})?$", "", d)
    d = re.sub(r"\d{6,}", "", d)  # never keep long digit runs (account numbers)
    return d.strip(" -*#:\"") or desc


def classify_method(*texts):
    blob = " | ".join(t for t in texts if t).replace("_", " ")
    if not blob.strip():
        return "unknown"
    if re.search(r"\bzelle\b", blob, re.I):
        return "bank"
    if APP_RE.search(blob):
        return "personal_app" if PERSONAL_APP_RE.search(blob) else "app"
    if CARD_RE.search(blob) or CARD_TYPES.search(blob):
        return "card"
    if BANK_RE.search(blob):
        return "bank"
    return "unknown"


def classify_kind(*texts):
    blob = " | ".join(t for t in texts if t)
    if ROYALTY_RE.search(blob):
        return "royalty"
    if LEGAL_RE.search(blob):
        return "nec_legal"
    if MEDICAL_RE.search(blob):
        return "medical"
    if RENT_RE.search(blob):
        return "rent"
    if PRIZE_RE.search(blob):
        return "other"
    if GOODS_RE.search(blob) and not SERVICE_RE.search(blob):
        return "goods"
    return "nec"


def entity_from_name(name):
    n = (name or "").strip()
    if LLC_RE.search(n):
        return "llc_unknown"
    if CORP_RE.search(n):
        return "corp_likely"
    return "unknown"


# ---------- reading ----------

def read_rows(path):
    with open(path, "rb") as f:
        raw = f.read()
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    sample = text[:5000]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel
    rows = list(csv.reader(io.StringIO(text), dialect))
    return [r for r in rows]


def find_header(rows):
    """Report exports start with title lines. Header = first row with a date-ish and amount-ish column."""
    for i, r in enumerate(rows[:40]):
        hs = [_norm_header(c) for c in r]
        has_date = any(h in COLS["date"] or h in ("invoice date", "bill date") for h in hs)
        has_amt = any(h in COLS["amount"] + COLS["debit"] for h in hs)
        if has_date and has_amt:
            return i
    return 0


def source_kind(headers, path):
    hs = " ".join(_norm_header(h) for h in headers)
    base = os.path.basename(path).lower()
    if "venmo" in base or ("from" in hs.split() and "to" in hs.split() and "funding source" in hs):
        return "venmo"
    if "paypal" in base or ("gross" in hs and "balance impact" in hs) or ("gross" in hs and "fee" in hs):
        return "paypal"
    return "ledger"


def load_file(path, args):
    rows = read_rows(path)
    if not rows:
        return [], {"file": os.path.basename(path), "rows": 0, "warnings": ["empty file"]}
    h = find_header(rows)
    headers = rows[h]
    overrides = {"date": args.date_col, "payee": args.payee_col, "amount": args.amount_col,
                 "method": args.method_col, "memo": args.memo_col}
    cols = detect_columns(headers, overrides)
    kind = source_kind(headers, path)
    hs = [_norm_header(x) for x in headers]
    info = {"file": os.path.basename(path), "source": kind, "header_row": h + 1,
            "columns": {k: headers[v] for k, v in cols.items()}, "rows": 0, "warnings": []}
    if "date" not in cols:
        if any(x in hs for x in ("invoice date", "bill date", "due date")):
            info["warnings"].append("this report lists invoices or bills, not payments, so it was skipped: 1099s "
                                    "count the date you paid. Export payments instead (QuickBooks: Transaction "
                                    "List by Vendor; Xero: Account Transactions for the bank account).")
        else:
            info["warnings"].append("no date column found; pass --date-col")
        return [], info
    if "amount" not in cols and "debit" not in cols:
        info["warnings"].append("no amount column found; pass --amount-col")
        return [], info
    has_payee_col = "payee" in cols
    if not has_payee_col and "memo" not in cols:
        info["warnings"].append("no payee or description column found; pass --payee-col")
        return [], info
    # Xero (and other ledgers) show a bank account from the books' side: Debit = money in, Credit = money out.
    xero_like = "source" in hs and "contact" in hs
    debit_is = args.debit_is if args.debit_is != "auto" else ("in" if xero_like else "out")
    if "debit" in cols or "credit" in cols:
        info["debit_means"] = "money in" if debit_is == "in" else "money out"
    i_from = hs.index("from") if kind == "venmo" and "from" in hs else None
    i_to = hs.index("to") if kind == "venmo" and "to" in hs else None

    def cell(r, k):
        i = cols.get(k)
        return r[i].strip() if i is not None and i < len(r) else ""

    out = []
    group_payee = ""
    raw_amounts = []
    for ln, r in enumerate(rows[h + 1:], start=h + 2):
        if not any(c.strip() for c in r):
            continue
        d = parse_date(cell(r, "date"))
        if "debit" in cols or "credit" in cols:
            deb = parse_amount(cell(r, "debit")) or 0.0
            cre = parse_amount(cell(r, "credit")) or 0.0
            amt = None if (not cell(r, "debit") and not cell(r, "credit")) else (abs(deb) - abs(cre))
            if amt is not None and debit_is == "in":
                amt = -amt
            signed_out = True
        else:
            amt = parse_amount(cell(r, "amount"))
            signed_out = False
        first = next((c.strip() for c in r if c.strip()), "")
        if d is None and amt is None and r and r[0].strip() and not first.lower().startswith("total"):
            group_payee = r[0].strip()  # QuickBooks "by vendor" group header
            continue
        if d is None or amt is None:
            continue
        info["rows"] += 1
        typ = cell(r, "type")
        if kind == "venmo" and i_to is not None:
            frm = r[i_from].strip() if i_from < len(r) else ""
            to = r[i_to].strip() if i_to < len(r) else ""
            payee = frm if typ.lower() == "charge" else to  # a Charge is a request you paid: payee is From
        else:
            payee = cell(r, "payee") if has_payee_col else ""
        if not payee and group_payee and kind == "ledger":
            payee = group_payee
        from_bank_desc = False
        if not payee:
            payee = clean_bank_payee(cell(r, "memo"))
            from_bank_desc = kind == "ledger"
        out.append({"file": info["file"], "line": ln, "date": d, "amount": amt, "signed_out": signed_out,
                    "payee": payee, "from_description": from_bank_desc, "source": kind,
                    "method_text": cell(r, "method"), "type": typ, "memo": cell(r, "memo"),
                    "category": cell(r, "category"), "split": cell(r, "split"), "box": cell(r, "box"),
                    "num": cell(r, "num"), "status": cell(r, "status"), "email": cell(r, "email"),
                    "currency": cell(r, "currency")})
        if not signed_out:
            raw_amounts.append(amt)
    # sign convention
    if raw_amounts:
        neg = sum(1 for a in raw_amounts if a < 0)
        pos = sum(1 for a in raw_amounts if a > 0)
        outflow_negative = kind in ("paypal", "venmo") or neg > pos
        if args.sign == "negative":
            outflow_negative = True
        elif args.sign == "positive":
            outflow_negative = False
        info["payments_are"] = "negative amounts" if outflow_negative else "positive amounts"
        for row in out:
            if not row["signed_out"]:
                row["paid"] = -row["amount"] if outflow_negative else row["amount"]
    for row in out:
        if row["signed_out"]:
            row["paid"] = row["amount"]
        # QuickBooks shows Bill Payment rows negative next to positive Checks/Expenses: a payment type is paid out.
        if kind == "ledger" and row["type"] and PAYMENT_TYPES.match(row["type"].strip()) and \
                not row["from_description"]:
            row["paid"] = abs(row["amount"])
    if any(r["from_description"] for r in out):
        info["warnings"].append("payee names come from bank descriptions; check the merged names")
    return out, info


def load_vendors(path):
    if not path:
        return {}
    rows = read_rows(path)
    if not rows:
        return {}
    hs = [_norm_header(c) for c in rows[0]]

    def idx(*names):
        for n in names:
            if n in hs:
                return hs.index(n)
        return None
    i_name = idx("name", "payee", "vendor", "legal name", "contact")
    if i_name is None:
        raise SystemExit("error: vendors file needs a Name column")
    i_tin = idx("tin", "ein", "ssn", "tax id", "taxpayer id", "w-9", "w9", "w9 on file", "w-9 on file")
    i_ent = idx("entity", "entity type", "tax classification", "classification", "type")
    i_state = idx("state", "payee state", "st")
    i_alias = idx("aliases", "alias", "also known as", "other names")
    i_exempt = idx("exempt", "exempt payee", "1099 exempt")
    i_addr = idx("address", "street", "address 1")
    i_city = idx("city")
    i_zip = idx("zip", "zip code", "postal code")
    i_email = idx("email")
    vendors = {}
    for r in rows[1:]:
        def g(i):
            return r[i].strip() if i is not None and i < len(r) else ""
        name = g(i_name)
        if not name:
            continue
        tin_raw = g(i_tin)
        digits = re.sub(r"\D", "", tin_raw)
        tin_on_file = bool(digits and len(digits) == 9) or tin_raw.lower() in ("yes", "y", "true", "on file", "x")
        is_ein = bool(re.fullmatch(r"\s*\d{2}-\d{7}\s*", tin_raw))
        v = {"name": name, "tin_on_file": tin_on_file, "tin_last4": digits[-4:] if len(digits) == 9 else "",
             "tin_kind": "ein" if is_ein else "ssn" if len(digits) == 9 else "",
             "entity": g(i_ent).lower(), "state": R.state_code(g(i_state)), "exempt": g(i_exempt).lower() in
             ("yes", "y", "true", "x"), "address": g(i_addr), "city": g(i_city), "zip": g(i_zip),
             "email": g(i_email)}
        keys = [payee_key(name)] + [payee_key(a) for a in re.split(r"[;|]", g(i_alias)) if a.strip()]
        if v["email"]:
            keys.append(v["email"].lower())
        for k in keys:
            if k:
                vendors[k] = v
    return vendors


def entity_class(entity_text):
    e = (entity_text or "").lower()
    if not e:
        return None
    if re.search(r"\b(c ?corp|s ?corp|corporation|c-corporation|s-corporation)\b", e) or e in ("c", "s"):
        return "corp"
    if re.search(r"\b(individual|sole|disregarded|partnership|single.member|smllc|llc-p|llc p|p)\b", e):
        return "not_corp"
    if "llc" in e:
        return "llc_unknown"
    if "trust" in e or "estate" in e:
        return "not_corp"
    if "exempt" in e or "government" in e or "tax-exempt" in e or "501" in e:
        return "exempt"
    return None


# ---------- main sort ----------

def sort_payments(paths, args):
    all_rows, infos = [], []
    for p in paths:
        rows, info = load_file(p, args)
        all_rows.extend(rows)
        infos.append(info)
    vendors = load_vendors(args.vendors)

    years = collections.Counter(r["date"].year for r in all_rows)
    year = args.year or (years.most_common(1)[0][0] if years else dt.date.today().year - 1)
    left_out = collections.defaultdict(lambda: {"count": 0, "amount": 0.0, "payees": set()})
    payees = {}

    def drop(reason, r, amount=None):
        lo = left_out[reason]
        lo["count"] += 1
        lo["amount"] += amount if amount is not None else abs(r.get("paid", 0.0))
        lo["payees"].add(r["payee"])

    kept = []
    for r in all_rows:
        typ = (r["type"] or "").replace("_", " ").strip()
        if r["date"].year != year:
            drop("payment date outside the tax year", r)
            continue
        if r["currency"] and r["currency"].upper() not in ("USD", "US$", "$"):
            drop("not in US dollars (a foreign payee usually gets Form 1042-S or nothing, not a 1099)", r)
            continue
        if r["status"] and BAD_STATUS.search(r["status"]):
            drop("not completed (pending, refunded, cancelled)", r)
            continue
        if typ and NON_PAYMENT_TYPES.match(typ) and not (r["source"] == "venmo" and typ.lower() == "charge"):
            drop(f"not a payment ({typ} rows; payments are counted instead)", r)
            continue
        if r["paid"] == 0:
            continue
        blob = " ".join([r["payee"], r["memo"], typ, r["category"], r["split"]])
        if NOT_CONTRACTOR_RE.search(blob):
            drop("payroll, taxes, your own transfers, card or loan payments, bank fees (not contractor pay)", r)
            continue
        if not r["payee"].strip():
            drop("no payee name", r)
            continue
        kept.append(r)

    # Books and bank overlap: the same check or transfer shows up in both. Keep the books' row.
    ledger = [r for r in kept if not r["from_description"]]
    by_num = {}
    for r in ledger:
        if r["num"] and re.fullmatch(r"\d{2,}", r["num"].strip()):
            by_num.setdefault(r["num"].strip().lstrip("0"), []).append(r)
    used = set()
    unidentified = []
    final = []
    for r in kept:
        if not r["from_description"] or not ledger and not BARE_CHECK_RE.match(r["payee"]):
            final.append(r)
            continue
        m = BARE_CHECK_RE.match(r["payee"])
        num = (m.group(2) if m else (r["num"] or "")).strip().lstrip("0")
        match = None
        if num and num in by_num:
            match = next((x for x in by_num[num] if id(x) not in used
                          and abs(abs(x["paid"]) - abs(r["paid"])) <= 0.005), None)
        if match is None:
            bk = set(payee_key(r["payee"]).split())
            for x in ledger:
                if id(x) in used or abs(abs(x["paid"]) - abs(r["paid"])) > 0.005:
                    continue
                if abs((x["date"] - r["date"]).days) > 10:
                    continue
                xk = set(payee_key(x["payee"]).split())
                if m or same_payee_words(bk, xk):
                    match = x
                    break
        if match is not None:
            used.add(id(match))
            drop("same payment already in your books (bank copy left out)", r)
            continue
        if m:
            unidentified.append({"check": m.group(2), "date": r["date"].isoformat(), "amount": round(r["paid"], 2),
                                 "file": r["file"]})
            drop("check with no payee name (listed under Who was this?)", r)
            continue
        final.append(r)

    for r in final:
        name = r["payee"].strip()
        typ = (r["type"] or "").replace("_", " ").strip()
        key = payee_key(name)
        v = vendors.get(key) or (vendors.get(r["email"].lower()) if r["email"] else None)
        if v:
            key = payee_key(v["name"])
        method = classify_method(r["method_text"], typ, r["category"] if r["source"] == "ledger" else "",
                                 r["memo"] if r["from_description"] or r["source"] != "ledger" else "")
        if r["source"] in ("paypal", "venmo") and method in ("unknown", "bank"):
            method = "personal_app" if PERSONAL_APP_RE.search(typ + " " + r["memo"]) else "app"
        box = (r["box"] or "").lower()
        if "misc" in box and re.search(r"box 1\b|rent", box):
            kind = "rent"
        elif "misc" in box and re.search(r"box 6|medical", box):
            kind = "medical"
        elif "misc" in box and re.search(r"box 2|royalt", box):
            kind = "royalty"
        elif "misc" in box and re.search(r"box 3|other", box):
            kind = "other"
        elif "nec" in box:
            kind = "nec_legal" if LEGAL_RE.search(name + " " + r["split"] + " " + r["memo"]) else "nec"
        else:
            kind = classify_kind(r["split"], r["category"], r["memo"], name if not r["from_description"] else
                                 "", (v or {}).get("name", ""))
        p = payees.setdefault(key, {"names": collections.Counter(), "vendor": v, "rows": [], "emails": set()})
        p["names"][v["name"] if v else name] += 1
        if r["email"]:
            p["emails"].add(r["email"])
        r2 = dict(r, method=method, kind=kind, app_personal_hint=bool(
            r["source"] in ("paypal", "venmo") and re.search(r"mobile payment|^payment$", typ, re.I)))
        p["rows"].append(r2)

    nec_thr, nec_note = R.federal_threshold("nec", year)
    payer_rule = R.state_rule(args.payer_state, year) if args.payer_state else None
    results = []
    for key, p in list(payees.items()):
        if all(r["paid"] < 0 for r in p["rows"]):
            for r in p["rows"]:
                drop("money received (deposits, customer payments), not paid out", r)
            del payees[key]
    for key, p in payees.items():
        name = p["names"].most_common(1)[0][0]
        if name.isupper() and len(name) > 3:
            name = re.sub(r"\b(Llc|Llp|Pllc|Inc|Pc|Lp)\b", lambda m: m.group(1).upper() if m.group(1) != "Inc"
                          else "Inc", name.title())
        v = p["vendor"]
        tot = collections.defaultdict(float)
        excluded = collections.defaultdict(float)
        methods = collections.Counter()
        n_reportable = 0
        flags = []
        for r in p["rows"]:
            methods[r["method"]] += 1
            if r["kind"] == "goods":
                excluded["goods or non-service costs"] += r["paid"]
                continue
            if r["method"] in ("card", "app"):
                excluded["card or payment app (reported on 1099-K by the processor)"] += r["paid"]
                if r.get("app_personal_hint"):
                    flags.append("left out a PayPal/Venmo payment as a business payment (1099-K); if it was sent "
                                 "from a personal account or as friends and family, no 1099-K comes, so count it")
                continue
            k = "nec" if r["kind"] == "nec_legal" else r["kind"]
            tot[k] += r["paid"]
            n_reportable += 1
            if r["method"] == "personal_app":
                flags.append("paid through a personal (friends and family) app transfer: not 1099-K business "
                             "payments, so counted here; confirm with your accountant")
            if r["kind"] == "nec_legal":
                tot["_legal"] += r["paid"]
        unknown_methods = methods.get("unknown", 0)
        if unknown_methods:
            flags.append(f"{unknown_methods} payment(s) with no payment method in the export: counted as "
                         f"check/bank payments; leave out any made by card or PayPal/Venmo")
        ent = entity_class(v["entity"]) if v and v["entity"] else None
        name_ent = entity_from_name(name)
        legal = tot.pop("_legal", 0.0)
        forms = []
        for k in ("nec", "rent", "medical", "other", "royalty"):
            amt = round(tot.get(k, 0.0), 2)
            if amt <= 0:
                continue
            thr, _ = R.federal_threshold(k, year)
            forms.append({"kind": k, "form": R.FORM_OF[k], "box": R.FEDERAL[k]["label"], "amount": amt,
                          "threshold": thr, "meets": amt >= thr})
        total = round(sum(f["amount"] for f in forms), 2)
        corp_exempt_ok = not legal and not any(f["kind"] == "medical" and f["meets"] for f in forms)
        status = None
        if v and v.get("exempt"):
            status = "exempt"
            flags.append("marked exempt in your vendors file")
        elif ent == "exempt":
            status = "exempt"
        elif ent == "corp" and corp_exempt_ok:
            status = "corp_exempt"
        corp_like = ent == "corp" or (ent is None and name_ent == "corp_likely")
        if corp_like and not corp_exempt_ok and status is None:
            # a corporation: only attorney fees (1099-NEC) and medical payments (1099-MISC) are reported
            kept_forms = []
            for f_ in forms:
                if f_["kind"] == "nec" and legal:
                    f_ = dict(f_, amount=round(legal, 2), meets=round(legal, 2) >= f_["threshold"])
                elif f_["kind"] != "medical":
                    continue
                kept_forms.append(f_)
            dropped = round(total - sum(f_["amount"] for f_ in kept_forms), 2)
            if dropped > 0:
                excluded["paid to a corporation (only attorney fees and medical payments are reported)"] += dropped
            forms = kept_forms
            total = round(sum(f_["amount"] for f_ in forms), 2)
            corp_exempt_ok = not any(f_["meets"] for f_ in forms)
            if corp_exempt_ok and ent == "corp":
                status = "corp_exempt"
        meets_any = any(f["meets"] for f in forms)
        if status is None:
            if meets_any:
                if ent == "corp" and not corp_exempt_ok:
                    flags.append("corporation, but attorney fees and medical payments are reported even to "
                                 "corporations")
                if ent is None and name_ent == "corp_likely":
                    status = "check_corp"
                    flags.append("name looks like a corporation (Inc/Corp/Co): usually exempt, confirm the tax "
                                 "classification on its W-9" + ("; attorney fees are reported anyway" if legal
                                                                  else ""))
                    if not corp_exempt_ok:
                        status = "needs"
                else:
                    status = "needs"
                if ent in (None, "llc_unknown") and name_ent == "llc_unknown":
                    flags.append("LLC: a 1099 is needed unless its W-9 says it is taxed as a C or S corporation")
            elif total <= 0 and excluded:
                status = "left_out"
            else:
                status = "under"
        if total < 0:
            flags.append("payments net to less than zero (refunds or credits bigger than payments): check this payee")
        if legal:
            flags.append(f"includes ${legal:,.2f} of legal fees: attorneys get a 1099-NEC even as corporations")
        nec_amt = next((f["amount"] for f in forms if f["kind"] == "nec"), 0.0)
        watch = status == "under" and nec_amt >= 0.75 * nec_thr
        w9 = "on file" if v and v["tin_on_file"] else ("missing" if v else "unknown (no vendors file)")
        # state checks
        st_notes = []
        payee_state = v["state"] if v else None
        for label, code in (("your state", args.payer_state), ("payee's state", payee_state)):
            rule = R.state_rule(code, year) if code else None
            under_fed = [f_["amount"] for f_ in forms if not f_["meets"] and f_["kind"] != "royalty"]
            if rule and rule["lower_than_federal"] and any(R.state_meets(rule, a_) for a_ in under_fed) \
                    and status not in ("exempt", "corp_exempt"):
                st_notes.append({"state": rule["state"], "which": label, "threshold": rule["threshold"],
                                 "source": rule["source"], "official": rule["official_source"]})
        merged = {}
        for sn in st_notes:
            if sn["state"] in merged:
                merged[sn["state"]]["which"] += " and " + sn["which"]
            else:
                merged[sn["state"]] = sn
        st_notes = list(merged.values())
        if st_notes and status == "under":
            status = "state_only"
        dates = sorted(r["date"] for r in p["rows"])
        results.append({
            "payee": name, "key": key, "status": status, "total_reportable": total, "forms": forms,
            "excluded": {k: round(a, 2) for k, a in excluded.items()}, "payments": n_reportable,
            "methods": dict(methods), "first": dates[0].isoformat(), "last": dates[-1].isoformat(),
            "w9": w9, "tin_last4": v["tin_last4"] if v else "", "tin_kind": v["tin_kind"] if v else "", "entity": (v["entity"] if v else "") or name_ent,
            "payee_state": payee_state, "state_filings": st_notes, "watch": watch, "flags": sorted(set(flags)),
            "emails": sorted(p["emails"]), "address": v["address"] if v else "", "city": v["city"] if v else "",
            "zip": v["zip"] if v else "", "sources": sorted({r["file"] for r in p["rows"]}),
            "names_seen": sorted(p["names"]),
        })
    order = {"needs": 0, "check_corp": 1, "state_only": 2, "under": 3, "left_out": 4, "corp_exempt": 5,
             "exempt": 6}
    results.sort(key=lambda x: (order[x["status"]], -x["total_reportable"], x["payee"].lower()))
    return {
        "tax_year": year, "rules_checked": R.RULES_CHECKED, "federal_threshold": nec_thr,
        "threshold_note": nec_note, "payer_state": payer_rule, "files": infos, "payees": results,
        "left_out": {k: {"count": v["count"], "amount": round(v["amount"], 2), "payees": len(v["payees"])}
                     for k, v in left_out.items()},
        "due_dates": [dict(d, statutory=d["statutory"].isoformat(), due=d["due"].isoformat())
                      for d in R.due_dates(year)],
        "years_in_files": dict(years),
        "unidentified_checks": unidentified,
    }


# ---------- output ----------

def long_date(iso):
    d = dt.date.fromisoformat(iso)
    return f"{d:%A, %B} {d.day}, {d.year}"


def short_date(iso):
    d = dt.date.fromisoformat(iso)
    return f"{d:%b} {d.day}, {d.year}"


def money(x):
    return f"${x:,.2f}"


def md_table(headers, rows):
    out = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    for r in rows:
        out.append("| " + " | ".join(str(c).replace("|", "/") for c in r) + " |")
    return "\n".join(out)


def forms_text(p):
    if any(f["meets"] for f in p["forms"]):
        return "; ".join(f"{f['form']} {money(f['amount'])}" + (f" ({f['box'].split(' (')[0].replace('1099-', '')})"
                                                                  if f["form"] == "1099-MISC" else "")
                         for f in p["forms"] if f["meets"]) + \
            "".join(f"; plus {money(f['amount'])} {f['kind']} under its threshold" for f in p["forms"]
                    if not f["meets"])
    return "; ".join(f"{f['form']} {money(f['amount'])}" + ("" if f["meets"] else f" (under {money(f['threshold'])})")
                     for f in p["forms"]) or "-"


def render_markdown(res):
    y = res["tax_year"]
    P = res["payees"]
    needs = [p for p in P if p["status"] == "needs"]
    check = [p for p in P if p["status"] == "check_corp"]
    state_only = [p for p in P if p["status"] == "state_only"]
    watch = [p for p in P if p["watch"]]
    L = [f"# 1099 sort for payments made in {y}", ""]
    L.append(f"Federal threshold for {y} payments: **{money(res['federal_threshold'])}** per payee for 1099-NEC and "
             f"most 1099-MISC boxes (royalties $10).")
    if y <= 2025:
        L.append("These are 2025 or earlier payments, so the old $600 threshold applies.")
    if res["threshold_note"]:
        L.append(f"**Check:** {res['threshold_note']}")
    nec_due = next(d for d in res["due_dates"] if d["form"] == "1099-NEC")
    L.append(f"1099-NEC due to contractors and the IRS: **{long_date(nec_due['due'])}** "
             f"(no automatic extension).")
    if res["payer_state"]:
        s = res["payer_state"]
        thr = f", threshold {money(s['threshold'])}" if s["threshold"] else ""
        L.append(f"Your state, {s['name']}: {s['filing_text']}{thr}. Source: {s['source']}"
                 + ("" if s["official_source"] else " (secondary source, check the state's site)") + ".")
    L += ["", "## Summary", "",
          md_table(["", "Payees"], [["Need a 1099", len(needs)], ["Check first (may be a corporation)", len(check)],
                                    ["State 1099 only (under federal, over the state's figure)", len(state_only)],
                                    ["Under the threshold", sum(1 for p in P if p['status'] == 'under')],
                                    ["Only card, app or goods payments (nothing to report)",
                                     sum(1 for p in P if p['status'] == 'left_out')],
                                    ["Exempt (corporation or marked exempt)",
                                     sum(1 for p in P if p['status'] in ('corp_exempt', 'exempt'))]])]
    n_forms = sum(len([f for f in p["forms"] if f["meets"]]) for p in needs + check)
    if n_forms + len(state_only) >= 10:
        L.append("")
        L.append(f"You have {n_forms + len(state_only)} returns here, so you must **e-file** (10+ returns in total, "
                 "W-2s count too). Use IRIS, the IRS's free portal (it takes a CSV upload).")
    else:
        L.append("")
        L.append("Under 10 returns in total (count W-2s too)? You may file on paper. IRIS, the IRS's free e-file "
                 "portal, works for any number.")

    def payee_rows(lst):
        return [[p["payee"], money(p["total_reportable"]), forms_text(p), p["payments"], p["w9"],
                 "; ".join(p["flags"]) or "-"] for p in lst]
    H = ["Payee", "Reportable total", "Forms", "Payments", "W-9 / TIN", "Notes"]
    if needs:
        L += ["", f"## Need a 1099 ({len(needs)})", "", md_table(H, payee_rows(needs))]
    else:
        L += ["", "## Need a 1099", "", "Nobody crossed the threshold in these files."]
    if check:
        L += ["", f"## Check these first ({len(check)})",
              "Over the threshold, but the name looks like a corporation. Look at the tax classification box on "
              "each W-9: C or S corporation = usually no 1099; LLC taxed as a partnership or sole proprietor = 1099.",
              "", md_table(H, payee_rows(check))]
    if state_only:
        L += ["", f"## State 1099 only ({len(state_only)})",
              "Under the federal threshold but over a state's lower figure. These go to the state directly (for "
              "example Wisconsin's own e-file) because no federal form is due.", ""]
        L.append(md_table(["Payee", "Services total", "State", "State threshold", "Source"],
                          [[p["payee"], money(p["total_reportable"]),
                            ", ".join(f"{s['state']} ({s['which']})" for s in p["state_filings"]),
                            ", ".join(money(s["threshold"]) for s in p["state_filings"]),
                            "; ".join(s["source"] + ("" if s["official"] else " (verify)")
                                      for s in p["state_filings"])] for p in state_only]))
    missing = [p for p in needs + check + state_only if p["w9"] != "on file"]
    if missing:
        L += ["", f"## Get a W-9 from ({len(missing)})",
              "You need each payee's legal name, address and TIN to file. Without a TIN you may have to start "
              "24% backup withholding.", ""]
        L += [f"- {p['payee']}" + (f" ({', '.join(p['emails'])})" if p["emails"] else "") for p in missing]
    if watch:
        L += ["", f"## Close to the line ({len(watch)})",
              f"Between 75% and 100% of {money(res['federal_threshold'])}. Payments count by the date paid, so a "
              "December payment decides it.", ""]
        L += [f"- {p['payee']}: {money(p['total_reportable'])}" for p in watch]
    if res.get("unidentified_checks"):
        u = res["unidentified_checks"]
        L += ["", f"## Who was this? ({len(u)} check(s) with no payee)",
              "These bank checks have no name and weren't found in your books. Look them up (check image or "
              "register) and add them to a file with the payee's name, then run again.", ""]
        L.append(md_table(["Check", "Date", "Amount", "File"], [[c["check"], c["date"], money(c["amount"]),
                                                                  c["file"]] for c in u]))
    lo = res["left_out"]
    excl = collections.defaultdict(lambda: [0.0, 0])
    for p in P:
        for k, a in p["excluded"].items():
            excl[k][0] += a
            excl[k][1] += 1
    if lo or excl:
        L += ["", "## Left out", ""]
        rows = [[k, v["count"], money(v["amount"])] for k, v in sorted(lo.items())]
        rows += [[k, f"{n} payee(s)", money(a)] for k, (a, n) in sorted(excl.items())]
        L.append(md_table(["Why", "Rows", "Amount"], rows))
        if any("1099-K" in k for k in excl):
            L.append("")
            L.append("Card and PayPal/Venmo/Stripe business payments are reported by the processor on Form 1099-K, "
                     "so you don't include them. Zelle, checks, ACH, wire and cash are yours to report.")
    L += ["", "## Due dates (federal)", ""]
    L.append(md_table(["Form", "What", "Due"], [[d["form"], d["what"], short_date(d["due"]) + (f" ({d['note']})" if d["note"] else "")] for d in res["due_dates"]]))
    L += ["", "## Files read", ""]
    for f in res["files"]:
        cols = ", ".join(f"{k}={v}" for k, v in f.get("columns", {}).items())
        L.append(f"- {f['file']} ({f.get('source', '?')}): {f.get('rows', 0)} dated rows; {cols}"
                 + (f"; payments are {f['payments_are']}" if f.get("payments_are") else ""))
        for w in f.get("warnings", []):
            L.append(f"  - **Warning:** {w}")
    other_years = {y2: n for y2, n in res["years_in_files"].items() if y2 != y}
    if other_years:
        L.append(f"- Rows from other years were left out: " + ", ".join(f"{k}: {v}" for k, v in
                                                                         sorted(other_years.items())))
    L += ["", f"Rules checked {res['rules_checked']}. Not tax advice: confirm the list with your accountant."]
    return "\n".join(L) + "\n"


def csv_safe(s):
    """Keep a spreadsheet from running a payee name as a formula."""
    return "'" + s if s and s[0] in "=+-@\t\r" else s


def write_outputs(res, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "1099-report.md"), "w", encoding="utf-8") as f:
        f.write(render_markdown(res))
    with open(os.path.join(out_dir, "payees.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Payee", "Status", "Reportable total", "NEC box 1", "MISC box 1 rents", "MISC box 2 royalties",
                    "MISC box 3 other", "MISC box 6 medical", "Payments", "W-9", "Payee state", "Notes",
                    "Left out (card/app/goods)", "Names seen", "Files"])
        for p in res["payees"]:
            amt = {f["kind"]: f["amount"] for f in p["forms"]}
            w.writerow([csv_safe(p["payee"]), p["status"], f"{p['total_reportable']:.2f}"] +
                       [f"{amt.get(k, 0):.2f}" for k in ("nec", "rent", "royalty", "other", "medical")] +
                       [p["payments"], p["w9"], p["payee_state"] or "", "; ".join(p["flags"]),
                        "; ".join(f"{k}: {a:.2f}" for k, a in p["excluded"].items()), "; ".join(p["names_seen"]),
                        "; ".join(p["sources"])])
    # Filing worksheet: one row per form to file, columns to copy into the IRIS CSV template.
    with open(os.path.join(out_dir, "filing-worksheet.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Form", "Recipient name", "Recipient TIN (fill in from W-9)", "Address", "City", "State", "ZIP",
                    "Box", "Amount", "State filing", "Status"])
        for p in res["payees"]:
            if p["status"] not in ("needs", "check_corp", "state_only"):
                continue
            for fm in p["forms"]:
                if not fm["meets"] and p["status"] != "state_only":
                    continue
                if p["status"] == "state_only" and fm["kind"] != "nec":
                    continue
                w.writerow([fm["form"] + (" (state only)" if p["status"] == "state_only" else ""), csv_safe(p["payee"]),
                            (f"**-***{p['tin_last4']}" if p.get("tin_kind") == "ein" else f"***-**-{p['tin_last4']}")
                            if p["tin_last4"] else "", p["address"], p["city"],
                            p["payee_state"] or "", p["zip"], fm["box"], f"{fm['amount']:.2f}",
                            ", ".join(s["state"] for s in p["state_filings"]),
                            "confirm corporation status first" if p["status"] == "check_corp" else ""])
    missing = [p for p in res["payees"] if p["status"] in ("needs", "check_corp", "state_only")
               and p["w9"] != "on file"]
    with open(os.path.join(out_dir, "w9-requests.md"), "w", encoding="utf-8") as f:
        f.write(f"# W-9 requests for {res['tax_year']} payments\n\n")
        if not missing:
            f.write("Every payee that needs a 1099 has a W-9 on file.\n")
        for p in missing:
            f.write(f"## {p['payee']}" + (f" ({', '.join(p['emails'])})" if p["emails"] else "") + "\n\n")
            f.write(f"Hi {p['payee']},\n\nWe paid you {money(p['total_reportable'])} in {res['tax_year']}, so we "
                    f"need to send you a Form 1099. Could you fill in and sign a Form W-9 "
                    f"(https://www.irs.gov/pub/irs-pdf/fw9.pdf) and send it back through a secure channel "
                    f"(not plain email) by [date]? Thank you.\n\n")
    return [os.path.join(out_dir, n) for n in ("1099-report.md", "payees.csv", "filing-worksheet.csv",
                                               "w9-requests.md")]


def to_jsonable(res):
    return json.loads(json.dumps(res, default=str))


def build_parser():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("files", nargs="+", help="CSV exports (QuickBooks, Xero, bank, PayPal, Venmo, any sheet)")
    ap.add_argument("--year", type=int, help="tax year = year the payments were made (default: most common)")
    ap.add_argument("--payer-state", help="your business's state, e.g. WI")
    ap.add_argument("--vendors", help="CSV of payees with W-9 info: Name, TIN (or yes/no), Entity, State, "
                                      "Aliases, Exempt, Address, City, ZIP, Email")
    ap.add_argument("--out", help="folder for 1099-report.md, payees.csv, filing-worksheet.csv, w9-requests.md")
    ap.add_argument("--json", action="store_true", help="print JSON instead of markdown")
    ap.add_argument("--sign", choices=["auto", "negative", "positive"], default="auto",
                    help="which sign means money paid out (default: guess per file)")
    ap.add_argument("--debit-is", choices=["auto", "out", "in"], default="auto",
                    help="for Debit/Credit files: is Debit money out (bank statement) or in (Xero/ledger view)? "
                         "default: in for Xero-style exports, otherwise out")
    for k in ("date", "payee", "amount", "method", "memo"):
        ap.add_argument(f"--{k}-col", help=f"name of the {k} column, if not detected")
    return ap


def main(argv=None):
    args = build_parser().parse_args(argv)
    for p in args.files:
        if not os.path.isfile(p):
            print(f"error: file not found: {p}", file=sys.stderr)
            return 2
    if args.payer_state and not R.state_code(args.payer_state):
        print(f"error: unknown state '{args.payer_state}' (use a two-letter code)", file=sys.stderr)
        return 2
    res = sort_payments(args.files, args)
    if args.out:
        written = write_outputs(res, args.out)
    if args.json:
        print(json.dumps(to_jsonable(res), indent=2))
    else:
        sys.stdout.write(render_markdown(res))
        if args.out:
            print("\nWrote: " + ", ".join(written))
    return 0


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):  # Windows pipes default to cp1252, which can't print emoji
        if hasattr(_s, "reconfigure"):
            _s.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
