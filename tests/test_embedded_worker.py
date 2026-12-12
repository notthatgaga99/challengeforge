"""The app process scores a submission without a manual drain."""

from __future__ import annotations

import asyncio
import time

import pytest

from challengeforge.config import Settings
from challengeforge.worker import start_embedded_worker, stop_embedded_worker
from tests.conftest import organizer_headers, participant_headers


def test_embedded_worker_stays_off_when_the_setting_says_so():
    assert start_embedded_worker(Settings(evaluation_embedded_worker=False)) is None


@pytest.mark.asyncio
async def test_embedded_worker_scores_without_a_manual_drain(app, client):
    hackathon = (
        await client.post(
            "/api/v1/hackathons",
            headers=organizer_headers(),
            json={"title": "Embedded Cup", "description": "One process."},
        )
    ).json()
    await client.post(
        f"/api/v1/hackathons/{hackathon['id']}/publish",
        headers=organizer_headers(),
    )
    challenge = (
        await client.post(
            f"/api/v1/hackathons/{hackathon['id']}/challenges",
            headers=organizer_headers(),
            json={
                "title": "Retries",
                "description": "Explain retries.",
                "constraints": "",
                "specification": {"body": "Describe the client retry behavior."},
                "evaluation_criteria": [
                    {
                        "name": "Retry",
                        "description": "Client retries failed calls",
                        "weight": 1,
                    },
                    {
                        "name": "Logging",
                        "description": "Writes structured logs",
                        "weight": 3,
                    },
                ],
            },
        )
    ).json()
    await client.post(
        f"/api/v1/challenges/{challenge['id']}/publish",
        headers=organizer_headers(),
    )
    settings = app.state.settings.model_copy(
        update={
            "evaluation_embedded_worker": True,
            "evaluation_poll_interval_seconds": 0.05,
        }
    )
    handle = start_embedded_worker(settings)
    assert handle is not None
    try:
        created = await client.post(
            f"/api/v1/challenges/{challenge['id']}/submissions",
            headers={**participant_headers(), "Idempotency-Key": "embedded-e2e"},
            json={"metadata": {}},
        )
        assert created.status_code in (200, 201)
        submission_id = created.json()["id"]
        uploaded = await client.post(
            f"/api/v1/submissions/{submission_id}/artifact",
            headers=participant_headers(),
            files={"file": ("writeup.txt", b"The client retries failed calls.", "text/plain")},
        )
        assert uploaded.status_code == 200
        submitted = await client.post(
            f"/api/v1/submissions/{submission_id}/submit",
            headers=participant_headers(),
        )
        assert submitted.status_code == 200

        body = None
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            evaluation = await client.get(
                f"/api/v1/submissions/{submission_id}/evaluation",
                headers=participant_headers(),
            )
            assert evaluation.status_code == 200
            body = evaluation.json()
            if body["status"] == "succeeded":
                break
            await asyncio.sleep(0.05)
        assert body is not None
        assert body["status"] == "succeeded"
        assert body["score"] == 25
        assert handle[0].jobs_completed >= 1
    finally:
        await stop_embedded_worker(handle)
