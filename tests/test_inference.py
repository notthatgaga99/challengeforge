"""Chunks in the app process, line evidence, and exact shared text."""

from __future__ import annotations

import asyncio
import time

import pytest

from challengeforge.ingestion import start_embedded_ingestion, stop_embedded_ingestion
from challengeforge.worker import start_embedded_worker, stop_embedded_worker
from tests.conftest import organizer_headers, participant2_headers, participant_headers

PASSAGE = "Shared passage about the client retry behavior. " * 8
SHORT = "Short shared heading stays brief."


def _settings(app, **extra):
    return app.state.settings.model_copy(
        update={
            "evaluation_embedded_worker": True,
            "ingestion_embedded_worker": True,
            "ingestion_enabled": True,
            "evaluation_poll_interval_seconds": 0.05,
            "ingestion_poll_interval_seconds": 0.05,
            "rate_limit_enabled": False,
            **extra,
        }
    )


async def _challenge(client) -> str:
    hackathon = (
        await client.post(
            "/api/v1/hackathons",
            headers=organizer_headers(),
            json={"title": "Inference Cup", "description": "Read the chunks."},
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
                "specification": {"body": "Describe the client."},
                "evaluation_criteria": [
                    {
                        "name": "Retry",
                        "description": "Not the answer key.",
                        "weight": 1,
                        "match_terms": ["retry"],
                    }
                ],
            },
        )
    ).json()
    await client.post(
        f"/api/v1/challenges/{challenge['id']}/publish",
        headers=organizer_headers(),
    )
    return challenge["id"]


async def _hand_in(client, challenge_id, headers, key, text) -> str:
    created = await client.post(
        f"/api/v1/challenges/{challenge_id}/submissions",
        headers={**headers, "Idempotency-Key": key},
        json={"metadata": {}},
    )
    assert created.status_code in (200, 201)
    submission_id = created.json()["id"]
    if text is not None:
        uploaded = await client.post(
            f"/api/v1/submissions/{submission_id}/artifact",
            headers=headers,
            files={"file": ("writeup.txt", text.encode(), "text/plain")},
        )
        assert uploaded.status_code == 200
    await client.post(
        f"/api/v1/submissions/{submission_id}/submit",
        headers=headers,
    )
    return submission_id


async def _poll(client, path, headers, ready):
    deadline = time.monotonic() + 20
    last = None
    while time.monotonic() < deadline:
        response = await client.get(path, headers=headers)
        assert response.status_code == 200
        last = response.json()
        if ready(last):
            return last
        await asyncio.sleep(0.05)
    raise AssertionError(last)


def test_embedded_ingestion_stays_off_when_the_setting_says_so():
    from challengeforge.config import Settings

    assert start_embedded_ingestion(Settings(ingestion_embedded_worker=False)) is None


@pytest.mark.asyncio
async def test_evidence_points_at_the_line_that_matched(app, client):
    challenge_id = await _challenge(client)
    settings = _settings(app, ingestion_chunk_max_chars=64)
    scoring = start_embedded_worker(settings)
    chunking = start_embedded_ingestion(settings)
    try:
        text = ("a" * 64) + "\n\nThe client retries failed calls.\n"
        submission_id = await _hand_in(
            client, challenge_id, participant_headers(), "line-pat", text
        )
        empty_id = await _hand_in(
            client, challenge_id, participant_headers(), "line-empty", None
        )
        denied = await client.get(
            f"/api/v1/submissions/{submission_id}/evidence",
            headers=participant2_headers(),
        )
        assert denied.status_code == 403
        empty = (
            await client.get(
                f"/api/v1/submissions/{empty_id}/evidence",
                headers=participant_headers(),
            )
        ).json()
        assert empty["available"] is False
        body = await _poll(
            client,
            f"/api/v1/submissions/{submission_id}/evidence",
            participant_headers(),
            lambda item: item["available"] and any(hit["term"] == "retry" for hit in item["hits"]),
        )
        hit = next(item for item in body["hits"] if item["term"] == "retry")
        assert hit["line_start"] == 3
        assert "retries" in hit["excerpt"]
    finally:
        await stop_embedded_ingestion(chunking)
        await stop_embedded_worker(scoring)


@pytest.mark.asyncio
async def test_shared_text_is_exact_and_ignores_short_or_same_author(app, client):
    challenge_id = await _challenge(client)
    settings = _settings(app)
    chunking = start_embedded_ingestion(settings)
    try:
        await _hand_in(client, challenge_id, participant_headers(), "same-1", PASSAGE)
        await _hand_in(client, challenge_id, participant_headers(), "same-2", PASSAGE)
        await _poll(
            client,
            f"/api/v1/challenges/{challenge_id}/shared-text",
            organizer_headers(),
            lambda item: item["pairs"] == [],
        )
        # The empty list is also the steady state before Riley submits, so wait
        # until Pat's chunks exist by asking for evidence on a known hand-in.
        listed = (
            await client.get(
                f"/api/v1/challenges/{challenge_id}/submissions",
                headers=organizer_headers(),
            )
        ).json()
        await _poll(
            client,
            f"/api/v1/submissions/{listed[0]['id']}/evidence",
            organizer_headers(),
            lambda item: item["available"],
        )
        still = (
            await client.get(
                f"/api/v1/challenges/{challenge_id}/shared-text",
                headers=organizer_headers(),
            )
        ).json()
        assert still["pairs"] == []

        await _hand_in(client, challenge_id, participant2_headers(), "same-riley", PASSAGE)
        await _hand_in(client, challenge_id, participant_headers(), "short-pat", SHORT)
        await _hand_in(client, challenge_id, participant2_headers(), "short-riley", SHORT)
        denied = await client.get(
            f"/api/v1/challenges/{challenge_id}/shared-text",
            headers=participant_headers(),
        )
        assert denied.status_code == 403
        view = await _poll(
            client,
            f"/api/v1/challenges/{challenge_id}/shared-text",
            organizer_headers(),
            lambda item: len(item["pairs"]) == 2,
        )
        assert len(view["pairs"]) == 2
        assert all(pair["shared_chunks"] == 1 for pair in view["pairs"])
        assert all(pair["shared_chars"] >= 200 for pair in view["pairs"])
        assert all(
            {pair["participant_a"], pair["participant_b"]}
            == {"Pat Participant", "Riley Participant"}
            for pair in view["pairs"]
        )
    finally:
        await stop_embedded_ingestion(chunking)
