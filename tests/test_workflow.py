import sqlite3
import tempfile
import unittest
from io import BytesIO
from pathlib import Path

from app import create_app


class ReferralWorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary = tempfile.TemporaryDirectory()
        cls.database = Path(cls.temporary.name) / "referrals.sqlite3"
        cls.app = create_app({"TESTING": True, "DATABASE": str(cls.database)})
        with sqlite3.connect(cls.database) as db:
            cls.references = dict(db.execute("SELECT patient, reference FROM referrals"))

    @classmethod
    def tearDownClass(cls):
        cls.temporary.cleanup()

    def client_for(self, username):
        client = self.app.test_client()
        client.get("/")
        password = "maple-staff-demo" if username == "intake" else f"maple-{username}-demo"
        response = client.post("/", data={"username": username, "password": password, "csrf": self.csrf(client)})
        self.assertEqual(response.status_code, 302)
        client.get(response.location)
        return client

    def csrf(self, client):
        with client.session_transaction() as session:
            return session["csrf"]

    def post(self, client, path, **data):
        return client.post(path, data=dict(data, csrf=self.csrf(client)))

    def test_demo_connections_stay_local(self):
        client = self.app.test_client()
        for host in ("http://localhost:5050", "http://127.0.0.1:5050"):
            with self.subTest(host=host):
                self.assertEqual(client.get("/", base_url=host).status_code, 200)

        response = client.get("/", base_url="http://demo.example:5050")
        self.assertEqual(response.status_code, 400)
        response = client.get("/", environ_overrides={"REMOTE_ADDR": "192.0.2.1"})
        self.assertEqual(response.status_code, 403)

    def test_access_and_status_projection(self):
        avery = self.client_for("avery")
        riley = self.client_for("riley")
        staff = self.client_for("intake")
        reference = self.references["avery"]
        endpoint = f"/api/patient/referrals/{reference}"
        response = avery.get(endpoint)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(set(response.json), {"reference", "status", "status_label", "message", "updated_at"})
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        self.assertEqual(riley.get(endpoint).status_code, 404)
        self.assertEqual(riley.get(f"/patient/referrals/{reference}").status_code, 404)
        self.assertEqual(staff.get(endpoint).status_code, 403)
        self.assertEqual(self.app.test_client().get(endpoint).status_code, 401)
        document_id = self.document_id(reference)
        document = f"/hospital/referrals/{reference}/documents/{document_id}"
        self.assertEqual(avery.get(document).status_code, 403)
        self.assertTrue(staff.get(document).data.startswith(b"%PDF-"))
        self.assertEqual(staff.get(f"/hospital/referrals/{self.references['riley']}/documents/{document_id}").status_code, 404)

    def document_id(self, reference):
        with sqlite3.connect(self.database) as db:
            return db.execute("SELECT id FROM documents WHERE reference = ? ORDER BY id", (reference,)).fetchone()[0]

    def test_live_status_after_staff_follows_up(self):
        staff = self.client_for("intake")
        avery = self.client_for("avery")
        response = self.post(staff, "/hospital/referrals", patient="avery", fixture="missing")
        self.assertEqual(response.status_code, 302)
        path = response.location
        reference = path.rsplit("/", 1)[-1]
        endpoint = f"/api/patient/referrals/{reference}"
        received = avery.get(endpoint).json
        self.assertEqual(received["status"], "received")
        self.assertIn(b"12-lead ECG", staff.get(path).data)

        self.post(staff, path + "/ready", version="1")
        self.assertEqual(avery.get(endpoint).json, received)
        self.post(staff, path + "/request", version="1", message="Please send the source ECG report.")
        waiting = avery.get(endpoint).json
        self.assertEqual(waiting["status"], "waiting")
        self.assertNotIn("source ECG", waiting["message"])

        self.post(staff, path + "/attachment", version="1", fixture="followup")
        with sqlite3.connect(self.database) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM documents WHERE reference = ?", (reference,)).fetchone()[0], 1)
        self.post(staff, path + "/attachment", version="2", fixture="followup")
        self.assertEqual(avery.get(endpoint).json, waiting)
        staff_detail = staff.get(path).data
        self.assertIn(b"02-referral-missing-ecg.pdf", staff_detail)
        self.assertIn(b"04-ecg-follow-up.pdf", staff_detail)
        self.post(staff, path + "/ready", version="3")
        final = avery.get(endpoint).json
        self.assertEqual(final["reference"], reference)
        self.assertEqual(final["status"], "ready")
        self.assertNotEqual(final["updated_at"], waiting["updated_at"])

    def test_wrong_owner_and_unreadable_pdfs(self):
        staff = self.client_for("intake")
        riley = self.client_for("riley")
        riley_reference = self.references["riley"]
        route = f"/hospital/referrals/{riley_reference}"
        self.assertEqual(staff.post(route + "/ready", data={"version": "1"}).status_code, 400)
        self.assertEqual(self.post(riley, route + "/ready", version="1").status_code, 403)
        self.assertIn(b"Needs review", staff.get(route).data)
        self.post(staff, route + "/ready", version="1")
        self.assertEqual(riley.get(f"/api/patient/referrals/{riley_reference}").json["status"], "received")

        sample = Path(__file__).parents[1] / "fixtures" / "04-ecg-follow-up.pdf"
        response = self.post(staff, route + "/attachment", version="1",
                             pdf=(BytesIO(sample.read_bytes()), sample.name))
        self.assertEqual(response.status_code, 302)
        self.assertIn(b"assigned demo chart ID", staff.get(response.location).data)

    def test_help_offers_role_specific_steps(self):
        staff = self.client_for("intake")
        avery = self.client_for("avery")
        self.assertIn(b"Quick tip", staff.get("/hospital").data)
        self.assertIn(b"Confirm packet complete", staff.get("/help").data)
        patient_help = avery.get("/help").data
        self.assertIn(b"Patient status", patient_help)
        self.assertNotIn(b"Record request sent", patient_help)


if __name__ == "__main__":
    unittest.main()
