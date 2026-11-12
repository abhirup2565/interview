# Made-up CVs

None of these people exist. They were made for the CV screening test run against
**Senior Backend Engineer** (JOB-2026-0002 v3: Python/Django or FastAPI, SQL schema design,
shipped a service, 5–10 years, CS degree; pass mark 60). Use only made-up CVs with Gemini's free
tier: what's sent may be used by Google.

| File | Meant to show | Result in the test run |
|---|---|---|
| `Asha_Rao_CV.pdf` | strong on every criterion | sent as a real mail: 100, PASS, every criterion met with its quote |
| `Karan_Mehta_CV.pdf` | weak: reporting work, a B.Com | 42.5, BELOW; with the job title in the prompt 27.5 (his 6 years of reporting are no longer "relevant") |
| `Nisha_Verma_CV.pdf` | good skills, but 3 years (under the range) | 85, PASS, years "below range (3)" |
| `Ravi_Kumar_scanned_CV.pdf` | no text layer, like a scanned image | UNREADABLE |

Made with `tests/pdf_builder.py` (`text_pdf(lines)`).
