# Maple Harbour Referral Intake

**Fabric Engineering & AI Internship · Provider-facing prototype**

### Problem

A missing report can stall a specialist referral. Intake coordinators have to identify the gap and request the document, while patients can be left without a clear status or next step.

### Solution

Staff review page-linked evidence, request the missing item, and attach the follow-up to the same referral. Patients follow their own referral from **Received** through **Waiting for information** to **Ready for specialist review**.

### Technical approach

Flask and Jinja serve the staff and patient views. SQLite stores PDFs, referral ownership, and status history. `pypdf` reads text by page and local rules stand in for model-based extraction. Unreadable scans go to staff review, and fax delivery is simulated. The patient endpoint enforces referral ownership. [Source clinic checklist](https://www.qch.on.ca/HeartFunctionClinic)

### How you built with AI

I used Codex most for generating synthetic PDFs, implementing both views, and writing tests. I replaced its initial two-item checklist with a published clinic’s requirements and required page evidence even when the cover sheet says “ECG attached.”

### Impact

In a pilot, I’d measure median time to a staff-approved information request, the rate of incomplete referrals marked complete, and patient calls asking for status.

### Limitations and risks

Unreadable scans or conflicting evidence can lead to a wrong checklist result. Staff verify the source before confirming. Real use requires validated extraction, verified accounts, audited decisions, and approved handling of patient data.

### Next steps

With two more weeks, I’d test OCR on varied synthetic faxes, add a clear path for unreadable or partially resolved referrals, and try the workflow with intake staff. [Production architecture](docs/architecture.md)

### Time spent

About 2.5 hours by my estimate, including planning, coding, and improvements.

### Run locally

Run this demo on your own computer with synthetic records only. Keep the server off public hosting and shared tunnels. The demo accounts use shared passwords, and the local SQLite database retains uploaded PDFs.

From the repository root with Python 3.10 or newer, run the following. The demo seeds synthetic records and requires no API keys.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python app.py
```

Open [Hospital intake](http://127.0.0.1:5050/) as `intake` / `maple-staff-demo` and [Patient access](http://localhost:5050/) as `avery` / `maple-avery-demo`.

<details>
<summary><strong>Detailed walkthrough, sample files, and tests</strong></summary>

The local database is `instance/referrals.sqlite3`.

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
