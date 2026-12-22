"""Rules for California's sales and use tax on digital products (SB 122), shared by the scripts in this skill.

Sources, checked on CHECKED: Stats. 2026 ch. 23 (SB 122); emergency Regulations 1502.2 and 1600-1600.3 (approved
2026-12-10, in effect 2027-01-01 to 2029-01-02); CDTFA's digital products tax guide. See references/rules.md.
Python 3.9+ standard library only.
"""
import datetime as dt

CHECKED = "2026-12-22"
START = dt.date(2027, 1, 1)
NEXUS = 500_000           # RTC 6203(c)(4): more than this, preceding or current calendar year
BIG_CUSTOMER = 5_000_000  # RTC 6052, 6201.55: per customer, per calendar year
MIN_RATE = 0.0725         # statewide rate; district taxes come on top
GUIDE = "https://cdtfa.ca.gov/industry/retailers-and-purchasers-of-digital-products/"
REGISTER = "https://onlineservices.cdtfa.ca.gov/"
RATES = "https://maps.cdtfa.ca.gov/"
DISCLAIMER = ("Not tax advice. This is what the law and CDTFA's emergency regulations say as of %s; CDTFA can still "
              "change them. Confirm with a tax professional, or ask CDTFA in writing (a written answer can protect you)."
              % CHECKED)

TAXABLE, NOT_TAXED, PARTLY, REVIEW = "taxable", "not taxed", "partly taxable", "needs review"

# kind: (label, verdict, why, law). Verdicts are for delivery by download or remote access.
KINDS = {
    "saas": ("SaaS or web app", TAXABLE, "Access to your prewritten software through a browser or app is a digital "
             "product, whether the buyer is a person or a business.", "RTC 6016.1(a), 6016.2(a)"),
    "app": ("Mobile or desktop app", TAXABLE, "Downloaded prewritten software is a digital product. This includes paid "
            "apps, unlocks and app subscriptions.", "RTC 6016.1(a), 6016.2(c)"),
    "api": ("Paid API", TAXABLE, "Access to prewritten software through a program interface counts the same as access "
            "through a browser.", "CDTFA guide, Definitions; RTC 6372.1(b)"),
    "ai-tool": ("AI tool", TAXABLE, "The regulation names prewritten software with AI as a digital product. Output "
                "tailored by a model isn't custom software.", "Reg. 1600(a)(4), 1502.2(b) Example 2"),
    "plugin": ("Plugin, extension or theme with code", TAXABLE, "It is prewritten software sold to many buyers.",
               "RTC 6016.1(c)(11)"),
    "educational-game": ("Educational or training game", TAXABLE, "The video game exclusion covers entertainment only.",
                         "Reg. 1600(a)(4)(F)(2)"),
    "mandatory-support": ("Required maintenance contract", TAXABLE, "If buyers must take it to buy or use the software, "
                          "it is taxed as part of the software.", "Reg. 1600(b)(4)(A)"),
    "optional-support": ("Optional maintenance or support contract", PARTLY, "Support, repair or consulting listed "
                         "separately at a reasonable price isn't taxed, but updates are. With one lump price that covers "
                         "both, 25% is taxed, as long as the contract costs no more than the software.",
                         "Reg. 1600(b)(4)(B)"),
    "custom-modification": ("Custom changes to your existing software", PARTLY, "The change is not taxed if it has its "
                            "own line on the invoice; the base software is taxed. With one lump price the whole charge is "
                            "taxed, unless the custom part is large enough to make it custom software (over half).",
                            "Reg. 1502.2(c)-(d)"),
    "custom-software": ("Custom software for one customer", NOT_TAXED, "Software prepared to the special order of a "
                        "single customer is excluded. Selling copies of it later is taxable, and so is a basic "
                        "operational program.", "RTC 6010.9; Reg. 1502.2(b), (f)"),
    "game": ("Video game or in-game purchase", NOT_TAXED, "Digital video games for entertainment are excluded.",
             "RTC 6016.1(b)(6); Reg. 1600(a)(4)(F)"),
    "ebook": ("E-book", NOT_TAXED, "Digital books are excluded.", "RTC 6016.1(b)(4)"),
    "audio": ("Music, podcast or audiobook", NOT_TAXED, "Digital audio works are excluded.", "RTC 6016.1(b)(2)"),
    "video": ("Video, film or recorded course video", NOT_TAXED, "Digital audiovisual works are excluded.",
              "RTC 6016.1(b)(3)"),
    "art": ("Digital artwork or images", NOT_TAXED, "Digital visual works are excluded.", "RTC 6016.1(b)(7)"),
    "crypto": ("Cryptocurrency or NFT", NOT_TAXED, "Digital assets are excluded.", "RTC 6016.1(b)(1)"),
    "hosting": ("Hosting or cloud infrastructure that runs the customer's own software", NOT_TAXED, "Digital "
                "infrastructure is excluded. Prewritten software beyond what is needed to run the customer's own "
                "software isn't covered by the exclusion.", "RTC 6016.1(b)(5); Reg. 1600(a)(4)(E)"),
    "human-service": ("Service done by people after the customer asks", NOT_TAXED, "Exempt when it is mainly human work "
                      "that starts after the request, such as live coaching or consulting. The right to use your "
                      "software is never covered by this exemption.", "RTC 6372.1; Reg. 1600(g)(3)"),
    "reseller-license": ("Right to copy and resell your software to others", NOT_TAXED, "The right to reproduce a digital "
                         "product for sale to third parties is exempt.", "RTC 6362.4"),
    "bundle": ("Software sold together with a service or other content", REVIEW, "It depends on the true object: what "
               "the buyer is really paying for. The value of the software compared with the rest is one factor.",
               "Reg. 1600(b)(3), Reg. 1501"),
    "data-or-content": ("Data, templates, newsletter or membership", REVIEW, "The tax covers software. Plain text and "
                        "data files don't fit that definition, but access through a software tool can.", "RTC 6016.1"),
}
FREE_KINDS_ON_MEDIA = {"game", "ebook", "audio", "video", "art"}

MARKETPLACES = ["apple app store", "google play", "app store", "play store", "microsoft store",
                "steam", "shopify app store", "chrome web store", "amazon appstore", "atlassian marketplace", "etsy"]
MERCHANTS_OF_RECORD = ["paddle", "lemon squeezy", "lemonsqueezy", "fastspring", "gumroad", "polar", "cleverbridge",
                       "2checkout", "stripe managed payments", "digital river"]
DIRECT = ["direct", "stripe", "paypal", "square", "own website", "website", "invoice", "braintree", "chargebee",
          "recurly"]


def channel(name):
    """marketplace, merchant-of-record, direct or unknown, from the store or processor's name."""
    n = " ".join((name or "").lower().replace("-", " ").replace("_", " ").split())
    if not n:
        return "unknown"
    if n in ("apple pay", "google pay"):  # ways to pay on your own site, not stores
        return "direct"
    if n in ("apple", "google"):  # only as the whole name: "Google Ads" is where a buyer came from
        return "marketplace"
    for group, names in (("merchant-of-record", MERCHANTS_OF_RECORD + ["merchant of record"]), ("marketplace", MARKETPLACES + ["marketplace"]),
                         ("direct", DIRECT)):
        if any(n == x or x in n for x in names):
            return group
    return "unknown"


def classify(kind, delivery="remote", price="paid"):
    """What the tax does to one product: dict with verdict, why, law."""
    if kind not in KINDS:
        raise ValueError("unknown kind %r; use one of: %s" % (kind, ", ".join(KINDS)))
    label, verdict, why, law = KINDS[kind]
    if price == "free":
        return {"kind": kind, "label": label, "verdict": NOT_TAXED,
                "why": "No charge means no sale. Paid upgrades are a separate sale; check those on their own.",
                "law": "RTC 6006(i) (a sale needs consideration)"}
    if delivery == "media" and kind in FREE_KINDS_ON_MEDIA:
        return {"kind": kind, "label": label, "verdict": TAXABLE,
                "why": "The exclusion doesn't apply when it is delivered on a disc, drive or other physical media.",
                "law": "Reg. 1600(b)(2)"}
    return {"kind": kind, "label": label, "verdict": verdict, "why": why, "law": law}


def timing(access_start):
    """Is a charge caught, by the date the right to use the software begins (not the payment date)?"""
    if access_start >= START:
        return True, ("Access starts %s, on or after January 1, 2027, so the new tax applies even if the customer paid "
                      "earlier (Reg. 1600(f)(2))." % access_start)
    return False, ("Access started %s, before January 1, 2027, so this term isn't taxed, even if it is billed in 2027. "
                   "Each renewal from January 1, 2027 is a new sale and is taxed (Reg. 1600(f)(2)(D))." % access_start)


def duty(seller_in_ca, sold_through="direct", ca_sales=None, presence=False):
    """Who has to collect. seller_in_ca: True, False or None (unknown). ca_sales: CA sales this or last year."""
    ch = channel(sold_through)
    if ch == "marketplace":
        return {"who": "the marketplace", "channel": ch, "register": "no, if every sale goes through it",
                "why": "A marketplace facilitator is treated as the retailer and collects the tax. You need your own "
                       "account only if you also sell directly. Keep the store's statement that it collects.",
                "law": "CDTFA guide, Marketplace facilitators"}
    if ch == "merchant-of-record":
        return {"who": "the merchant of record, normally", "channel": ch, "register": "check your contract",
                "why": "A merchant of record resells your product and is normally the seller to the customer. Check that "
                       "your agreement says it collects California tax.", "law": "contract term, not a CDTFA rule"}
    if seller_in_ca:
        return {"who": "you", "channel": ch, "register": "yes",
                "why": "Sellers of digital products in California must have a seller's permit and pay tax on retail "
                       "sales. There is no minimum amount.", "law": "CDTFA Special Notice L-1049"}
    if presence:
        return {"who": "you", "channel": ch, "register": "yes",
                "why": "An office, staff or sales people, or owned or leased equipment in California generally makes an "
                       "out-of-state seller a retailer engaged in business here, whatever its sales.",
                "law": "RTC 6203(c)"}
    if seller_in_ca is None:
        return {"who": "unknown", "channel": ch, "register": "depends on where you are based",
                "why": "In California you must register from the first sale. Outside it, only with a physical presence "
                       "here or more than $500,000 a year in California sales.", "law": "L-1049; RTC 6203(c)"}
    if ca_sales is None:
        return {"who": "unknown", "channel": ch, "register": "depends on your California sales",
                "why": "Outside California you must collect once California sales by you and related companies pass "
                       "$500,000 in this or last calendar year.", "law": "RTC 6203(c)(4)"}
    if ca_sales > NEXUS:
        return {"who": "you", "channel": ch, "register": "yes",
                "why": "Your California sales are over $500,000 in a calendar year, so you are a retailer engaged in "
                       "business here.", "law": "RTC 6203(c)(4)"}
    return {"who": "not you, on these facts", "channel": ch, "register": "not required on these facts",
            "why": "You are outside California, with no presence and no more than $500,000 a year in sales here. The "
                   "sale can still be taxable: the customer owes use tax. Watch the $500,000 line, which counts "
                   "marketplace sales and related companies.", "law": "RTC 6203(c)(4)"}
