# The answers file

`check_tools.py --template` prints a blank one. Fill it in **with the user**; never guess an answer. Leave a
`[bracket]` (or `null`) where they don't know, and the documents keep the bracket for them to fill.

## employer

| Field | What to put |
|---|---|
| name | Legal or trade name used in the notices |
| website, careers_url | Public site and careers page |
| rights_url | The page or web form where people send AI requests (it can be new: the kit drafts its text) |
| contact_email | A monitored inbox for requests |
| phone | Optional; toll-free or HR line |
| mailing_address | For people without email |
| hires_in | Where applicants and employees **live** (Colorado and NYC go by residence): CO, CA, IL, NYC, DE, MD. Other states can be listed; the kit covers only these. |
| jobs_in | Optional: where the jobs are **based**. Illinois' video interview act and Maryland's facial recognition law go by job location; without it the kit assumes jobs are where applicants live. |
| ccpa_business | true / false / null (unknown). CCPA business = over $26,625,000 revenue (2025 adjustment), or buys/sells/shares data of 100,000+ California consumers, or 50%+ of revenue from selling/sharing data. |
| online_only | true if you deal with applicants only online (Colorado then needs only an email request method) |
| languages | Languages you normally use with applicants (notices must be available in them) |

## tools (one entry per tool, including ChatGPT or Claude used on applications)

| Field | What to put |
|---|---|
| name, vendor, version | As the vendor names it (the ATS's "match score" counts as a tool) |
| used_for | hiring, promotion, demotion, discipline, termination, compensation, work_assignment, training, recruiting_ads |
| stage | Where in the process, in plain words |
| outputs | score, rank, recommend, classify, filter, auto_reject, match, predict, video_analysis; or summarize, organize, draft, translate, route, schedule, parse, chat |
| auto_reject, knockout_rules | Whether answers automatically end an application, and which |
| human_review | none (tool decides), glance (a person sees the output and usually follows it), independent (a person reviews the materials on their own, has time and authority, and sometimes decides differently) |
| reviewer_can_override | true/false |
| data_used, data_sources | What it reads about people, and where that comes from (name data brokers, LinkedIn, background vendors) |
| video_interview_analysis | AI analyzes recorded video interviews (Illinois AI Video Interview Act) |
| facial_recognition | Facial recognition during interviews (Maryland) |
| vendor_report_outside_fcra | A vendor's report or profile that is not an FCRA consumer report is used to decide (Delaware) |
| fcra_consumer_report | The tool uses a background check covered by the FCRA (its adverse action notice can carry Colorado's content) |
| bias_audit_date | Date of the latest independent bias audit (NYC requires one within a year of use) |
| only_assesses_ability_to_do_job | For California's hiring exception to the opt-out (also needs evidence it works and doesn't discriminate) |

## Questions to ask, in order

1. Where do your applicants and employees live? Which of CO, CA, IL, NYC, DE, MD?
2. List every tool that touches applications or employee decisions: the ATS and its AI features, assessments,
   video interview tools, background or social screening, and ChatGPT/Claude/Copilot used on resumes.
3. For each: what does it produce (a score? a ranked list? an automatic rejection? only a summary or a draft)?
4. Who looks at that output, and do they ever decide differently? Can they override it?
5. What information does it use, and where does it come from?
6. For NYC: the date of the latest independent bias audit.
