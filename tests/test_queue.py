"""API queue boundary tests without any external services."""

import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.api import app
from app.web.store import project_lock, read, save, QUEUE_WAIT_SECONDS


class QueueAPI(unittest.TestCase):
    def setUp(self):
        self.store = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch("app.api.STORE", self.store))
        self.enterContext(
            patch.dict(os.environ, STUDIO_MODE="demo", STUDIO_EXECUTOR="celery")
        )
        self.publish = self.enterContext(patch("app.background_tasks.queueing.publish"))
        self.client = self.enterContext(TestClient(app))
        self.assertEqual(self.client.get("/api/session").json()["executor"], "celery")

    def submit(self):
        response = self.client.post("/api/projects", json={"text": "Name: Sweet Tea"})
        self.assertEqual(response.status_code, 202)
        self.pid = response.json()["id"]
        self.url = "/api/projects/" + self.pid
        self.job = read(self.store, self.pid)
        self.publish.assert_called_once_with(self.pid, 1, self.job["_task"])
        self.assertFalse(any(key.startswith("_") for key in response.json()))

    def test_docs_and_health(self):
        self.assertIn("swagger-ui-bundle.js", self.client.get("/docs").text)
        self.assertIn(
            "/api/projects/{pid}/task", self.client.get("/openapi.json").json()["paths"]
        )
        with patch(
            "app.background_tasks.queueing.probe",
            return_value=dict(redis=True, ok=False, workers=0, queue_depth=1),
        ):
            self.assertEqual(self.client.get("/api/health").status_code, 503)

    def test_cookie_is_required_for_progress(self):
        self.submit()
        with patch("app.background_tasks.queueing.task_state", return_value="PENDING"):
            response = self.client.get(self.url + "/task")
            self.assertEqual(response.json()["celery_state"], "PENDING")
            self.assertNotIn(self.job["_task"], response.text)
        self.assertEqual(self.client.get(self.url + "/agents").status_code, 409)
        self.client.cookies.clear()
        self.assertEqual(self.client.get(self.url + "/task").status_code, 401)
        self.client.get("/api/session")
        self.assertEqual(self.client.get(self.url + "/task").status_code, 404)
        self.assertEqual(self.client.get(self.url + "/agents").status_code, 404)

    def test_broker_failure_does_not_consume_review(self):
        self.submit()
        self.job.update(status="review", phase="Brand review")
        save(self.store, self.job)
        data = {"action": "approve", "revision": 1}
        self.publish.side_effect = ConnectionError("private")
        response = self.client.post(self.url + "/reply", json=data)
        self.assertEqual(response.status_code, 503)
        self.assertNotIn("private", response.text)
        self.assertEqual(read(self.store, self.pid), self.job)
        self.publish.side_effect = None
        self.assertEqual(
            self.client.post(self.url + "/reply", json=data).status_code, 202
        )
        self.assertEqual(
            self.client.post(self.url + "/reply", json=data).status_code, 409
        )

    def test_failed_first_publish_leaves_no_project(self):
        self.publish.side_effect = ConnectionError()
        response = self.client.post("/api/projects", json={"text": "Make a shop"})
        self.assertEqual(response.status_code, 503)
        self.assertEqual(list(self.store.glob("*.json")), [])

    def test_worker_crash_and_expired_delivery(self):
        self.submit()
        self.job["_started"] = time.time()
        save(self.store, self.job)
        with project_lock(self.store, self.pid):
            self.assertEqual(self.client.get(self.url).json()["status"], "running")
        self.assertEqual(self.client.get(self.url).json()["phase"], "Worker stopped")
        self.job.update(
            _started=None,
            _submitted=time.time() - QUEUE_WAIT_SECONDS - 5,
            _action="approve",
        )
        save(self.store, self.job)
        self.assertEqual(
            self.client.get(self.url).json()["phase"], "Queue wait expired"
        )
        self.assertEqual(
            self.client.post(
                self.url + "/reply", json={"action": "resume", "revision": 1}
            ).status_code,
            202,
        )
        new = read(self.store, self.pid)
        self.assertEqual(new["_action"], "approve")
        self.assertNotEqual(new["_task"], self.job["_task"])

    def test_task_failure_and_stale_delivery(self):
        from app.background_tasks import queueing

        self.submit()
        self.enterContext(patch.object(queueing, "STORE", self.store))
        self.enterContext(patch.object(queueing, "MODE", "demo"))
        self.enterContext(patch.object(queueing, "_runtime", None))
        self.addCleanup(queueing.close_runtime)
        with patch("app.web.jobs.understand", side_effect=ValueError("private")):
            result = queueing.build.apply(
                args=(self.pid, 1), task_id=self.job["_task"], throw=False
            )
        self.assertTrue(result.failed())
        response = self.client.get(self.url)
        self.assertEqual(response.json()["status"], "error")
        self.assertNotIn("private", response.text)
        again = queueing.build.apply(
            args=(self.pid, 1), task_id=self.job["_task"], throw=True
        )
        self.assertEqual(again.result["status"], "ignored")
