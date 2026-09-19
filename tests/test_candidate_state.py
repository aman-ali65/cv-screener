import unittest
from app import app, db


class TestCandidateState(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()
        self.cid = db.add_candidate("test_state.pdf", "test_state.pdf", "hash_test_state_1")

    def tearDown(self):
        db.delete(self.cid)

    def test_state_endpoint_schema_and_queued(self):
        db.update(self.cid, proc_state="queued", status="new", proc_error=None)
        res = self.client.get(f"/api/candidate/{self.cid}/state")
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertEqual(data["id"], self.cid)
        self.assertEqual(data["proc_state"], "queued")
        self.assertIsNone(data["proc_error"])
        self.assertEqual(data["status"], "new")

    def test_state_endpoint_processing(self):
        db.update(self.cid, proc_state="processing")
        res = self.client.get(f"/api/candidate/{self.cid}/state")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.get_json()["proc_state"], "processing")

    def test_state_endpoint_done_with_decision(self):
        db.update(self.cid, proc_state="done", status="shortlist")
        res = self.client.get(f"/api/candidate/{self.cid}/state")
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertEqual(data["proc_state"], "done")
        self.assertEqual(data["status"], "shortlist")

    def test_state_endpoint_error(self):
        db.update(self.cid, proc_state="error", proc_error="Failed to extract CV")
        res = self.client.get(f"/api/candidate/{self.cid}/state")
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertEqual(data["proc_state"], "error")
        self.assertEqual(data["proc_error"], "Failed to extract CV")

    def test_state_endpoint_not_found(self):
        res = self.client.get("/api/candidate/999999/state")
        self.assertEqual(res.status_code, 404)

    def test_state_endpoint_invalid_id(self):
        res = self.client.get("/api/candidate/abc/state")
        self.assertEqual(res.status_code, 404)


if __name__ == "__main__":
    unittest.main()
