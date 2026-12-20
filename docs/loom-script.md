# Fabric Loom walkthrough

**Target duration · 4 minutes**

Before recording, open hospital intake at `127.0.0.1:5050` and patient access at `localhost:5050` so both demo accounts stay signed in. In the hospital queue, create a fresh referral for **Avery Example** using **Missing ECG · Avery**. Open that exact reference in Avery’s patient tab. Keep the hospital tab in front when you start.

| Time | On screen | Say |
| --- | --- | --- |
| **0:00–0:30** | Hospital queue, then Avery’s referral | “Hi, I’m Fabian. This is Maple Harbour Referral Intake, my provider-facing prototype for Fabric. When a specialist referral arrives with missing paperwork, an intake coordinator has to find the gap, ask the referring clinic for it, and keep track of the response. The patient may meanwhile have no idea where things stand. I focused on that one handoff.” |
| **0:30–1:15** | Original PDF in Source documents, then the checklist and missing ECG | “This is a fictional community referral. The checklist is based on Queensway Carleton Hospital’s published Heart Function Clinic requirements. The original packet contains the referral, exam and medication list, echo, and bloodwork. The cover sheet says the ECG is attached. The actual report is missing. The checklist flags the gap and links the items it found to source pages so staff can verify them.” |
| **1:15–1:55** | Avery’s patient status at Received, then switch to staff and record the request | “Here’s the same reference as Avery sees it. The clinic has received the referral. The patient page is limited to the status, next step, and update time for Avery’s own referral. Back on the hospital side, the draft asks for the exact missing item, the 12-lead ECG. Staff can edit it. I’ll record the simulated request now.” |
| **1:55–2:20** | Switch to Avery and let the live status update | “Avery now sees ‘Waiting for information.’ The page picked up the staff action automatically. The message says who was asked for the information, so Avery knows what’s happening.” |
| **2:20–3:10** | Attach **Follow-up ECG · Avery**, point to the original and follow-up, then confirm | “Let’s say the referring clinic sends the ECG. I attach the sample report to the existing referral. The original packet stays in the record, and the ECG evidence now points to the follow-up. Staff verify the revised checklist and confirm the packet is complete.” |
| **3:10–3:35** | Switch to Avery and show Ready on the same reference | “The same referral now says ‘Ready for specialist review.’ That’s the next step. The specialist team still needs to review the referral.” |
| **3:35–4:10** | Show the README or hospital checklist, then end on the patient status | “The two views share a Flask and SQLite backend, and the server verifies patient ownership before returning the status. The demo stands in for model extraction with local PDF parsing and deterministic evidence rules. One adjustment I made with Codex was requiring an actual ECG page, even when the cover sheet lists it. Next I’d test OCR on harder scans, watch for false completions, and measure how long it takes staff to get an accurate request back to the referring clinic. Thanks for watching.” |

Keep the patient tab open during both transitions. Allow up to five seconds for the update. Leave a short pause when each status first appears so the reviewer can read it.
