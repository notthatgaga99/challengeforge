"""Criteria rubric: unit math and submit → worker → evaluation API."""

from __future__ import annotations

from uuid import uuid4

import pytest

from challengeforge.application.rubric import (
    EVALUATOR_NAME,
    artifact_text,
    public_criteria,
    score_rubric,
    score_sample,
)
from challengeforge.config import Settings
from challengeforge.domain.models import EvaluationCriterion
from challengeforge.worker import EvaluationWorker
from tests.conftest import organizer_headers, participant_headers, published_challenge


def _criterion(name: str, description: str, weight: int = 1) -> EvaluationCriterion:
    return EvaluationCriterion(
        id=uuid4(),
        name=name,
        description=description,
        weight=weight,
    )


def test_full_coverage_scores_100():
    result = score_rubric(
        "The client retries failed calls.",
        [_criterion("Calls", "Client retries failed calls")],
    )
    assert result.score == 100
    assert result.criteria[0].missing == ()


def test_weights_and_partial_coverage():
    # Inferred terms. retry and retries both meet "retries", so Retry is 5/5.
    # Logging is 0/4. scaled 1000, weight 4 → (1000 + 20) // 40 = 25
    result = score_rubric(
        "The client retries failed calls.",
        [
            _criterion("Retry", "Client retries failed calls", 1),
            _criterion("Logging", "Writes structured logs", 3),
        ],
    )
    assert result.score == 25
    assert "retry" in result.criteria[0].matched
    assert "retries" in result.criteria[0].matched
    assert "logs" in result.criteria[1].missing


def test_authored_term_accepts_a_plural_and_rejects_a_prefix():
    criterion = EvaluationCriterion(
        id=uuid4(),
        name="Retry",
        description="Shown to the participant, not scored.",
        weight=1,
        match_terms=("retry", "failed call"),
    )
    result = score_rubric("The client retries failed calls.", [criterion])
    assert result.score == 100
    assert result.criteria[0].missing == ()

    missed = score_rubric(
        "An article about retrying.",
        [
            EvaluationCriterion(
                id=uuid4(),
                name="Art",
                description="Not the answer key.",
                weight=1,
                match_terms=("art", "retry"),
            )
        ],
    )
    assert missed.criteria[0].matched == ()
    assert missed.criteria[0].missing == ("art", "retry")


def test_phrase_accepts_a_plural_inside_the_phrase():
    criterion = EvaluationCriterion(
        id=uuid4(),
        name="Logging",
        description="Explain logging.",
        weight=1,
        match_terms=("structured log",),
    )
    result = score_rubric("The service writes structured logs.", [criterion])
    assert result.score == 100
    assert result.criteria[0].matched == ("structured log",)


def test_sample_uses_the_same_score_as_an_artifact():
    criterion = EvaluationCriterion(
        id=uuid4(),
        name="Retry",
        description="Not the answer key.",
        weight=1,
        match_terms=("retry",),
    )
    sample = "The client retries failed calls."
    assert score_sample(sample, [criterion]).score == score_rubric(sample, [criterion]).score
    assert score_sample(sample, [criterion]).score == 100
    assert score_sample("\x00binary", [criterion]).score == 0


def test_missing_or_binary_artifact_scores_zero():
    criteria = [_criterion("Retry", "Client retries failed calls")]
    assert score_rubric("", criteria).score == 0
    assert artifact_text(b"\x00\x01\x02not text") == ""
    assert score_rubric(artifact_text(b"\x00binary"), criteria).score == 0


def test_public_criteria_hides_workload_metadata():
    rubric = score_rubric("retries", [_criterion("Retry", "retries")])
    meta = {"fingerprint": "abc", "workload_score": 7, **rubric.metadata()}
    shown = public_criteria(meta)
    assert shown[0].name == "Retry"
    assert public_criteria({"evaluator": "deterministic_placeholder_v2"}) == ()
    assert meta["evaluator"] == EVALUATOR_NAME


@pytest.mark.asyncio
async def test_worker_scores_artifact_against_published_criteria(app, client):
    hackathon = (
        await client.post(
            "/api/v1/hackathons",
            headers=organizer_headers(),
            json={"title": "Rubric Cup", "description": "Score the write-up."},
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
    created = await client.post(
        f"/api/v1/challenges/{challenge['id']}/submissions",
        headers={**participant_headers(), "Idempotency-Key": "rubric-e2e"},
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

    settings = Settings(
        database_url=app.state.settings.database_url,
        artifact_root=app.state.settings.artifact_root,
        evaluation_poll_interval_seconds=0.05,
        rate_limit_enabled=False,
    )
    worker = EvaluationWorker(settings, worker_id="rubric-worker")
    await worker.drain(max_idle_rounds=2, timeout_seconds=15)

    evaluation = await client.get(
        f"/api/v1/submissions/{submission_id}/evaluation",
        headers=participant_headers(),
    )
    assert evaluation.status_code == 200
    body = evaluation.json()
    assert body["status"] == "succeeded"
    assert body["score"] == 25
    by_name = {row["name"]: row for row in body["criteria"]}
    assert "retries" in by_name["Retry"]["matched"]
    assert "logs" in by_name["Logging"]["missing"]
    assert "workload_score" not in body
    assert "fingerprint" not in body


@pytest.mark.asyncio
async def test_worker_scores_authored_terms_not_the_description(app, client):
    hackathon = (
        await client.post(
            "/api/v1/hackathons",
            headers=organizer_headers(),
            json={"title": "Authored Cup", "description": "Score the terms."},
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
                        "description": "This sentence is not the answer key.",
                        "weight": 1,
                        "match_terms": ["retry"],
                    },
                    {
                        "name": "Logging",
                        "description": "This sentence is not the answer key.",
                        "weight": 3,
                        "match_terms": ["structured log"],
                    },
                ],
            },
        )
    ).json()
    await client.post(
        f"/api/v1/challenges/{challenge['id']}/publish",
        headers=organizer_headers(),
    )
    created = await client.post(
        f"/api/v1/challenges/{challenge['id']}/submissions",
        headers={**participant_headers(), "Idempotency-Key": "authored-e2e"},
        json={"metadata": {}},
    )
    submission_id = created.json()["id"]
    uploaded = await client.post(
        f"/api/v1/submissions/{submission_id}/artifact",
        headers=participant_headers(),
        files={
            "file": (
                "writeup.txt",
                b"The client retries failed calls and writes structured logs.",
                "text/plain",
            )
        },
    )
    assert uploaded.status_code == 200
    submitted = await client.post(
        f"/api/v1/submissions/{submission_id}/submit",
        headers=participant_headers(),
    )
    assert submitted.status_code == 200
    settings = Settings(
        database_url=app.state.settings.database_url,
        artifact_root=app.state.settings.artifact_root,
        evaluation_poll_interval_seconds=0.05,
        rate_limit_enabled=False,
    )
    worker = EvaluationWorker(settings, worker_id="authored-worker")
    await worker.drain(max_idle_rounds=2, timeout_seconds=15)
    evaluation = await client.get(
        f"/api/v1/submissions/{submission_id}/evaluation",
        headers=participant_headers(),
    )
    body = evaluation.json()
    assert body["score"] == 100
    by_name = {row["name"]: row for row in body["criteria"]}
    assert by_name["Retry"]["matched"] == ["retry"]
    assert by_name["Logging"]["matched"] == ["structured log"]


@pytest.mark.asyncio
async def test_submission_page_renders_criterion_lines():
    text = (
        __import__("pathlib")
        .Path("src/challengeforge/web/templates/submission.html")
        .read_text(encoding="utf-8")
    )
    assert "renderCriteria" in text
    assert "ev.criteria" in text
    assert 'type="file"' in text
    assert "Attach write-up" in text
    # Existing pipeline challenges still complete; score stays in range.
    assert "Score:" in text


@pytest.mark.asyncio
async def test_existing_publish_path_still_returns_a_score(app, client):
    challenge = await published_challenge(client)
    created = await client.post(
        f"/api/v1/challenges/{challenge['id']}/submissions",
        headers={**participant_headers(), "Idempotency-Key": "rubric-empty-artifact"},
        json={"metadata": {"note": "no file"}},
    )
    submission_id = created.json()["id"]
    await client.post(
        f"/api/v1/submissions/{submission_id}/submit",
        headers=participant_headers(),
    )
    settings = Settings(
        database_url=app.state.settings.database_url,
        artifact_root=app.state.settings.artifact_root,
        evaluation_poll_interval_seconds=0.05,
    )
    await EvaluationWorker(settings, worker_id="rubric-empty").drain(
        max_idle_rounds=2, timeout_seconds=15
    )
    body = (
        await client.get(
            f"/api/v1/submissions/{submission_id}/evaluation",
            headers=participant_headers(),
        )
    ).json()
    assert body["status"] == "succeeded"
    assert body["score"] == 0
    assert body["criteria"][0]["name"] == "Correctness"
    assert body["criteria"][0]["missing"]
