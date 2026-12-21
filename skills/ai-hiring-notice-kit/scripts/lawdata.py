"""The hiring-AI rules this kit knows, as data. Checked against primary sources on LAST_CHECKED.

Every reading the scripts print comes from here, so a law change is a change to this file
(and to references/laws.md). Not legal advice: these are the rules' words, summarized.
"""

LAST_CHECKED = "2026-12-18"

DISCLAIMER = ("Not legal advice. This kit drafts documents and summarizes what the rules say as of "
              f"{LAST_CHECKED}; it does not decide whether a law applies to you or whether you comply. "
              "Have an employment lawyer review everything before you use it.")

# Output types a hiring tool can produce. "Inference" outputs are the ones the rules care about.
INFERENCE_OUTPUTS = {"score", "rank", "recommend", "classify", "filter", "auto_reject", "match", "predict",
                     "video_analysis"}
ADMIN_OUTPUTS = {"summarize", "organize", "translate", "draft", "route", "schedule", "present", "parse", "chat"}
OUTPUT_ALIASES = {
    "scores": "score", "scoring": "score", "rating": "score", "rate": "score", "grade": "score",
    "ranks": "rank", "ranking": "rank", "rank_order": "rank", "shortlist": "rank", "sort": "rank",
    "recommends": "recommend", "recommendation": "recommend", "recommendations": "recommend",
    "classifies": "classify", "classification": "classify", "label": "classify", "tag": "classify",
    "screen": "filter", "screening": "filter", "knockout": "filter", "knockout_questions": "filter",
    "auto-reject": "auto_reject", "autoreject": "auto_reject", "reject": "auto_reject", "auto_rejects": "auto_reject",
    "matching": "match", "match_score": "score", "fit_score": "score", "risk_score": "score",
    "risk_rating": "score", "assessment_score": "score", "percentile": "score",
    "prediction": "predict", "predictions": "predict",
    "video": "video_analysis", "video_interview": "video_analysis", "interview_analysis": "video_analysis",
    "summary": "summarize", "summaries": "summarize", "summarise": "summarize",
    "drafting": "draft", "write": "draft", "writing": "draft",
    "scheduling": "schedule", "routing": "route", "parsing": "parse", "chatbot": "chat",
}

HUMAN_REVIEW = {
    "none": "No person looks before the decision (the tool decides).",
    "glance": "A person sees the tool's output and usually goes with it.",
    "independent": "A person reviews the application materials on their own, has time and authority, and "
                   "can and does decide differently from the tool.",
}

DECISIONS = ["hiring", "promotion", "demotion", "discipline", "termination", "compensation", "work_assignment",
             "training", "recruiting_ads"]

LAWS = {
    "CO": {
        "name": "Colorado ADMT Act (SB 26-189) and Attorney General rules (4 CCR 904-6)",
        "short": "Colorado SB 26-189",
        "where": "Colorado-resident applicants and employees, and anyone whose opportunity in Colorado is "
                 "decided by an employer doing business in Colorado",
        "citation": "C.R.S. 6-1-1701 to 6-1-1709 (SB 26-189, signed 2026-05-14); 4 CCR 904-6 Rules 3, 6, 7, 8",
        "effective": "2027-01-01",
        "status": "In force for decisions made on or after 2027-01-01. AG rules final (filed December 2026).",
        "sources": [
            "https://leg.colorado.gov/bills/sb26-189",
            "https://coag.gov/ai/",
            "https://coag.gov/app/uploads/2026/12/AdoptedRules02026-00360.pdf",
        ],
        "covers": "Covered ADMT: technology that processes personal data and produces a score, ranking, "
                  "recommendation, classification, prediction or other inference that materially influences "
                  "a hiring, promotion, pay, discipline or firing decision. Tools used only to summarize, "
                  "organize, translate, draft, route or present information for human review are excluded.",
        "presumption": "Rule 6.2: an output is presumed to materially influence the decision if it narrows the "
                       "options, sets a threshold or produces a rank, score, classification, recommendation or "
                       "prediction that the decision maker reviews, that screens applicants, or that decides "
                       "with no person involved. You can rebut it with evidence (documented hard cut-offs not "
                       "made by the tool; an independent review of other substantial information by someone "
                       "with the time, authority and expertise to decide; a decision that went against the "
                       "tool). A human glancing at the score does not rebut it.",
        "duties": [
            "Point-of-interaction notice before the tool influences a decision: clear and conspicuous, saying "
            "you use or will use the tool in a decision about the person and how to get more information "
            "(C.R.S. 6-1-1704(1)-(2)). A prominent public notice linked next to the application works.",
            "Adverse outcome disclosure within 30 days after the decision (rejection, not selected for "
            "interview, no promotion): what was decided, the tool's role stated specifically (including human "
            "reviewers, automatic denial factors and incomplete information), how to request more information, "
            "and the person's rights (6-1-1704(3); Rule 7.4).",
            "Online request method (link or URL) plus, unless you deal with people only online, a second "
            "method; monitored, available any time, no new account required (Rules 7.4(C), 8.2).",
            "Answer requests for more information about the tool within 15 days: tool name, version, "
            "developer, and the types, categories and named sources of personal data used (Rule 7.6).",
            "Data access and correction: respond within 45 days, one 45-day extension with notice and "
            "reasons (Rules 8.3, 8.4, 8.6). Scores, opinions and predictions are not 'corrected'.",
            "Meaningful human review and reconsideration on request where commercially reasonable: confirm "
            "receipt and explain the process within 10 days, finish within 45 days, one 45-day extension only "
            "if the outcome is stayed and no material harm (Rule 8.7). The reviewer needs authority to "
            "override.",
            "Keep records showing compliance for at least 3 years after each decision, including human "
            "review records (6-1-1703; Rule 8.7(H)).",
            "Notices must be plain language, accessible (WCAG 2.2 online), in the languages you normally "
            "use with the person, and readable on phones; printed letters at least 12-point (Rules 3.2, 7.2).",
        ],
        "fcra": "An FCRA adverse action notice can double as the disclosure if it also carries the "
                "more-information instructions and rights explanation, sent within 30 days (Rule 7.7).",
        "enforcement": "Colorado Attorney General under the Consumer Protection Act (deceptive trade practice). "
                       "60-day notice and cure before an action until 2030-01-01. No private right of action.",
        "deadlines": {
            "adverse_disclosure": (30, "calendar", "after the decision"),
            "info_request": (15, "calendar", "after the request for more information"),
            "instructions_request": (15, "calendar", "after a request for data instructions made by email, mail or phone"),
            "data_access": (45, "calendar", "after the request (one 45-day extension, with notice inside the first 45)"),
            "data_correction": (45, "calendar", "after the request (one 45-day extension, with notice inside the first 45)"),
            "human_review_ack": (10, "calendar", "after the request: confirm receipt and explain the process"),
            "human_review": (45, "calendar", "after the request (one 45-day extension only if the outcome is stayed)"),
            "records": (3 * 365, "calendar", "after the decision: keep records at least 3 years"),
        },
    },
    "CA": {
        "name": "California CCPA automated decisionmaking technology regulations",
        "short": "California CCPA ADMT rules",
        "where": "California-resident applicants and employees, if the employer is a CCPA 'business' "
                 "(over the revenue threshold, $26,625,000 as adjusted in 2025, or other CCPA tests)",
        "citation": "Cal. Code Regs. tit. 11, sections 7001(e), 7001(ddd), 7200, 7220, 7221, 7222",
        "effective": "2027-01-01",
        "status": "Final. Businesses already using ADMT must comply by 2027-01-01 (section 7200(b)).",
        "sources": [
            "https://cppa.ca.gov/regulations/pdf/ccpa_updates_cyber_risk_admt_appr_text.pdf",
            "https://cppa.ca.gov/announcements/2025/20250923.html",
        ],
        "covers": "ADMT: technology that replaces or substantially replaces human decisionmaking, meaning its "
                  "output is used to decide with no 'human involvement'. Human involvement means a reviewer "
                  "who knows how to read the output, reviews it and the other relevant information, and has "
                  "authority to change the decision (7001(e)). Hiring, work allocation, pay, promotion, "
                  "demotion, suspension and termination are significant decisions (7001(ddd)(4)).",
        "duties": [
            "Pre-use Notice at or before collecting the information the tool will process: the specific "
            "purpose (not 'to make a significant decision'), the opt-out right and how to use it (or the "
            "exception you rely on), the access right, no retaliation, and how the tool works, its output "
            "and how that output is used, and the alternative process for people who opt out (7220).",
            "Opt-out with two or more methods, one an online form behind a link titled like 'Opt-out of "
            "Automated Decisionmaking Technology'; stop within 15 business days of a later opt-out (7221). "
            "Exceptions: a human appeal with a reviewer who can overturn the decision (7221(b)(1)), or for "
            "hiring, a tool used solely to assess ability to perform the job that works as intended and does "
            "not unlawfully discriminate (7221(b)(2)). Name the exception in the notice.",
            "Access requests: explain the specific purpose, the logic, the outcome and how the output was "
            "used, and no retaliation (7222). Confirm within 10 business days and answer within 45 calendar "
            "days (section 7021).",
            "Risk assessment before using ADMT for a significant decision; for uses that started before 2027, "
            "by 2027-12-31 (Article 10, section 7155).",
        ],
        "enforcement": "California Privacy Protection Agency and Attorney General.",
        "deadlines": {
            "access_ack": (10, "business", "after an access request: confirm receipt"),
            "access_request": (45, "calendar", "after an access request (45-day extension possible with notice)"),
            "opt_out_stop": (15, "business", "after an opt-out received once processing has started"),
            "appeal": (45, "calendar", "after an appeal (CCPA request timelines, section 7021)"),
        },
    },
    "IL": {
        "name": "Illinois Human Rights Act AI amendment (HB 3773)",
        "short": "Illinois HB 3773",
        "where": "Employers of Illinois applicants and employees (the Act covers employers with 1 or more "
                 "employees in Illinois)",
        "citation": "775 ILCS 5/2-102(L) (Public Act 103-0804)",
        "effective": "2026-01-01",
        "status": "In force since 2026-01-01. IDHR proposed detailed notice rules in May 2026, then withdrew "
                  "them; the statute's notice duty still applies. Use the withdrawn proposal only as guidance.",
        "sources": [
            "https://www.ilga.gov/legislation/publicacts/fulltext.asp?Name=103-0804",
            "https://www.hraizon.com/blogs/illinois-ai-hiring-notice-requirements-employers-2026",
        ],
        "covers": "Any machine-based system, including generative AI, that infers from inputs to produce "
                  "predictions, content, recommendations or decisions, used for recruitment, hiring, "
                  "promotion, renewal of employment, selection for training or apprenticeship, discharge, "
                  "discipline, tenure or terms of employment.",
        "duties": [
            "Give notice to applicants and employees that you use AI for these decisions.",
            "Don't use AI that has the effect of discriminating on a protected class, and don't use ZIP codes "
            "as a proxy for one.",
            "Planning guidance from the withdrawn proposal (not binding): name the product and vendor, the "
            "decisions and positions it affects, the data it uses, a contact, and how to ask for an "
            "accommodation; post it where applicants apply and in the employee handbook; refresh it yearly "
            "and within 30 days of adopting or changing a tool.",
        ],
        "enforcement": "Illinois Department of Human Rights and Human Rights Commission, like other IHRA "
                       "charges (private charges possible).",
        "deadlines": {},
    },
    "IL-VIDEO": {
        "name": "Illinois Artificial Intelligence Video Interview Act",
        "short": "Illinois AI Video Interview Act",
        "where": "Applicants for positions based in Illinois who record video interviews that AI analyzes",
        "citation": "820 ILCS 42",
        "effective": "2020-01-01",
        "status": "In force.",
        "sources": ["https://www.ilga.gov/legislation/ilcs/ilcs3.asp?ActID=4015&ChapterID=68"],
        "covers": "Using AI to analyze applicant-submitted video interviews.",
        "duties": [
            "Before the interview: tell the applicant AI may analyze the video, explain how the AI works and "
            "what characteristics it uses, and get the applicant's consent. Without consent you may not use "
            "AI to evaluate them.",
            "Share the videos only with people whose expertise or technology is needed to evaluate the "
            "applicant.",
            "Delete the video and all copies within 30 days of the applicant's request (and tell others who "
            "got copies to delete them).",
            "If you rely solely on AI to decide who gets an in-person interview, collect and report race and "
            "ethnicity data on applicants to the Illinois Department of Commerce and Economic Opportunity "
            "every year by December 31.",
        ],
        "enforcement": "No express enforcement provision; litigation risk.",
        "deadlines": {"video_delete": (30, "calendar", "after the applicant asks you to delete their video")},
    },
    "NYC": {
        "name": "New York City Local Law 144 (automated employment decision tools)",
        "short": "NYC Local Law 144",
        "where": "Candidates and employees who live in New York City, for jobs or promotions",
        "citation": "NYC Admin. Code 20-870 to 20-874; 6 RCNY 5-300 to 5-304",
        "effective": "2023-07-05",
        "status": "In force.",
        "sources": ["https://www.nyc.gov/site/dca/about/automated-employment-decision-tools.page"],
        "covers": "An AEDT: a tool using machine learning, statistics, data analytics or AI that issues a score, "
                  "classification or recommendation used to substantially assist or replace discretionary "
                  "decisions: relied on alone, weighted more than any other criterion, or used to overrule a "
                  "person's conclusion.",
        "duties": [
            "An independent bias audit no more than one year before each use, and a public summary of its "
            "results and the tool's distribution date on your website.",
            "Notice to NYC-resident candidates at least 10 business days before use: that an AEDT will be "
            "used, the job qualifications and characteristics it assesses, and how to request an alternative "
            "selection process or accommodation if available. Posting on the careers site or in the job "
            "posting counts.",
            "Information about the type and source of data collected and your retention policy, on the website "
            "or within 30 days of a written request.",
        ],
        "enforcement": "NYC Department of Consumer and Worker Protection; civil penalties per violation.",
        "deadlines": {
            "notice_before_use": (10, "business", "before the tool is used on a candidate (notice lead time)"),
            "data_request": (30, "calendar", "after a written request for data and retention information"),
            "bias_audit_age": (365, "calendar", "the bias audit must be no older than this at each use"),
        },
    },
    "DE": {
        "name": "Delaware Personal Data Privacy Act amendments (profiling and reports)",
        "short": "Delaware DPDPA amendments",
        "where": "Delaware residents, when a vendor's report or profiling (outside the FCRA) is used to deny "
                 "an employment opportunity",
        "citation": "6 Del. C. ch. 12D as amended (signed 2026-09-02)",
        "effective": "2027-01-01",
        "status": "Signed; takes effect 2027-01-01. Employee data is otherwise still excluded.",
        "sources": ["https://ogletree.com/insights-resources/blog-posts/delaware-employers-face-tighter-ai-and-profiling-rules-effective-january-2027/"],
        "covers": "Reports (recommendations, summaries, automated decisions) a controller such as a screening "
                  "vendor makes from personal data or profiling, that are not FCRA consumer reports, and are "
                  "used in deciding to give or deny a Delaware resident an employment opportunity.",
        "duties": [
            "The vendor (controller) must contractually require you to notify the person of an adverse "
            "action based on the report, describe the personal data relied on, and tell them of their right "
            "to get information from the vendor and to a human review of the adverse action.",
            "The vendor must answer the person's request within 30 days with their data, its sources and who "
            "got a report about them in the last 24 months, and let them correct it.",
        ],
        "enforcement": "Delaware Attorney General; civil penalties up to $10,000 per violation.",
        "deadlines": {"vendor_data_request": (30, "calendar", "after the person's request to the vendor")},
    },
    "MD": {
        "name": "Maryland facial recognition in job interviews",
        "short": "Maryland HB 1202",
        "where": "Applicants interviewed for jobs in Maryland",
        "citation": "Md. Code, Lab. & Empl. 3-717",
        "effective": "2020-10-01",
        "status": "In force.",
        "sources": ["https://mgaleg.maryland.gov/mgawebsite/Legislation/Details/hb1202?ys=2020RS"],
        "covers": "Facial recognition services used to create a facial template during an interview.",
        "duties": ["Get the applicant's signed waiver (name, date, consent, and that they read it) before "
                   "using facial recognition in the interview."],
        "enforcement": "None stated in the statute.",
        "deadlines": {},
    },
}

# Where people live / where the job is -> which laws can reach them.
PLACE_LAWS = {"CO": ["CO"], "CA": ["CA"], "IL": ["IL", "IL-VIDEO"], "NYC": ["NYC"], "NY": [], "DE": ["DE"],
              "MD": ["MD"]}

STATE_NAMES = {
    "colorado": "CO", "california": "CA", "illinois": "IL", "new york city": "NYC", "nyc": "NYC",
    "new york": "NY", "delaware": "DE", "maryland": "MD",
}
NYC_PLACES = {"new york, ny", "new york city", "nyc", "manhattan", "brooklyn", "queens", "bronx", "the bronx",
              "staten island"}
