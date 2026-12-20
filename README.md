# Maple Harbour Referral Intake

**Fabric Engineering & AI Internship · Provider-facing prototype**

**Problem.** When a specialist referral arrives without a required report, intake staff must find the gap and contact the referring clinic. In the meantime, the patient may have little visibility into the referral’s progress.

**Solution.** Hospital staff review page-linked evidence, edit a missing-information request, and attach follow-up documents to the same referral. The patient sees their own status, next step, and update time. Status advances when staff record an action.

**Technical approach.** Flask and Jinja serve the two views. `pypdf` and a deterministic stand-in for AI extraction identify evidence. A SQLite database stores referral ownership, status history, and the original and follow-up PDFs as binary data. The server checks ownership before returning patient status. Synthetic packets follow one published [Heart Function Clinic checklist](https://www.qch.on.ca/HeartFunctionClinic).

**How I built with AI.** I used Codex to plan, generate fictional fixtures, implement the workflow, and test both views. I replaced the original two-item checklist with a published clinic’s requirements and specified that “ECG attached” on a cover sheet still requires an actual report page.

**Impact.** Track time from receipt to a staff-approved request, the share of incomplete packets marked complete, and referral-status calls.

**Limitations and risks.** The app uses preset demo accounts and simulated fax activity. Unreadable evidence goes to staff review. Staff verify the source documents and decide clinical suitability. A live deployment would require verified identities, approved data handling, and testing on representative scans.

**Next steps.** With two more weeks I would test OCR and evidence extraction on varied synthetic packets, review exception handling with intake staff, and validate patient status wording before connecting a live system. [Production architecture](docs/architecture.md)

**Time spent.** About 2.5 hours by my estimate, including planning, coding, and improvements.

## Run the demo

Use Python 3.10 or newer.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python app.py
```

Open [hospital intake](http://127.0.0.1:5050/) as `intake` / `maple-staff-demo`. Open [patient access](http://localhost:5050/) separately as `avery` / `maple-avery-demo`. The queue seeds Avery’s missing-ECG case. The **New referral** menu can recreate it using **Missing ECG · Avery**. Use **How to use** for the steps or follow the [Loom script](docs/loom-script.md).

Run checks with `python -m unittest discover -s tests -v`.
