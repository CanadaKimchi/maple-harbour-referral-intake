# Maple Harbour Referral Intake

**Fabric Engineering & AI Internship · Provider-facing prototype**

**Problem.** A specialist referral can stall when a required report is missing. Intake staff must identify the gap and contact the referring clinic, while the patient has limited visibility into the referral’s progress.

**Solution.** Hospital staff review page-linked evidence, draft a request for missing information, and attach follow-up documents to the original referral. A patient can follow that same reference as it moves from **Received** to **Waiting for information** to **Ready for specialist review**. Staff actions control those transitions.

**Technical approach.** `pypdf` reads the text from each uploaded page. Local checklist rules match required documents to page evidence and flag missing or unreadable items for staff. The cover sheet’s attachment list alone cannot satisfy a requirement. Flask and Jinja serve the two views, and SQLite stores the original and follow-up PDFs as binary data alongside referrals and activity. The server checks referral ownership before returning the patient’s status, next step, and update time. The synthetic checklist is based on [Queensway Carleton Hospital’s Heart Function Clinic](https://www.qch.on.ca/HeartFunctionClinic).

**How I built with AI.** I used Codex to plan, generate fictional fixtures, implement the workflow, and test both views. I replaced the original two-item checklist with a published clinic’s requirements and specified that “ECG attached” on a cover sheet still requires an actual report page.

**Impact.** A clinic pilot could measure time from receipt to a staff-approved request, the share of incomplete packets marked complete, and calls asking about referral status.

**Limitations and risks.** The app uses synthetic records, preset accounts, rule-based extraction, and simulated fax activity. Unreadable evidence goes to staff review. A live pilot would require verified identities, approved data handling, and validation on representative scans. Staff retain responsibility for clinical review.

**Next steps.** With two more weeks I would test OCR and evidence extraction on varied synthetic packets, review exception handling with intake staff, and validate patient status wording before connecting a live system. [Production architecture](docs/architecture.md)

**Time spent.** About 2.5 hours by my estimate, including planning, coding, and improvements.

<details>
<summary><strong>Run the demo and replay the missing ECG case</strong></summary>

## Local setup

Clone the repository and run these commands from its root with Python 3.10 or newer. The app uses a local SQLite file at `instance/referrals.sqlite3` and starts with synthetic sample records. Setup requires no API keys.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python app.py
```

| View | Local address | Username | Demo password |
| --- | --- | --- | --- |
| Hospital intake | [127.0.0.1:5050](http://127.0.0.1:5050/) | `intake` | `maple-staff-demo` |
| Patient portal | [localhost:5050](http://localhost:5050/) | `avery` | `maple-avery-demo` |
| Second demo patient | [localhost:5050](http://localhost:5050/) in a separate browser session | `riley` | `maple-riley-demo` |

Use the two different hostnames shown above so staff and patient sessions can stay open side by side. If port 5050 is busy, run `PORT=5051 python app.py` and use 5051 in both links.

## Replay the walkthrough

1. In **Hospital intake**, open Avery’s seeded referral or choose **New referral**, assign **Avery Example**, and upload [the missing-ECG packet](fixtures/02-referral-missing-ecg.pdf). The checklist flags the ECG as **Missing** even though the cover sheet lists it.
2. In Avery’s patient view, open the same referral ID. Its starting status is **Received**.
3. On the hospital side, review the draft, then select **Record request sent**. The patient page updates automatically to **Waiting for information**.
4. Choose **Attach follow-up PDF** and upload [the ECG report](fixtures/04-ecg-follow-up.pdf) to that referral. Check that the ECG now shows **Present** with page evidence. Both PDFs stay in the record.
5. Select **Confirm packet complete**. Avery’s status changes to **Ready for specialist review** under the same ID. The staff view records the request, upload, and confirmation in its history.

The [complete packet](fixtures/01-complete-referral.pdf) and [unreadable scan](fixtures/03-referral-unreadable-attachment.pdf) are included for additional checks. Use **How to use** in either view or open the [recording script](docs/loom-script.md).

## Tests and code tour

```sh
python -m unittest discover -s tests -v
```

- [app.py](app.py) handles intake actions, document access, and patient status as separate routes.
- [referral_checks.py](referral_checks.py) checks PDF text and identifies evidence by document and page.
- [store.py](store.py) maintains referrals, uploaded documents, and activity in SQLite.
- [Workflow tests](tests/test_workflow.py) cover status transitions, missing or unreadable evidence, and cross-patient access controls.

</details>
