from tests.conftest import organizer_headers, participant_headers, published_challenge


async def test_create_and_get_hackathon(client):
    created = await client.post(
        "/api/v1/hackathons",
        headers=organizer_headers(),
        json={"title": "Autumn Hack", "description": "A weekend event."},
    )
    assert created.status_code == 201
    body = created.json()
    fetched = await client.get(
        f"/api/v1/hackathons/{body['id']}", headers=organizer_headers()
    )
    assert fetched.status_code == 200
    assert fetched.json()["title"] == "Autumn Hack"
    assert fetched.json()["status"] == "draft"


async def test_create_and_retrieve_challenge(client):
    hackathon = (
        await client.post(
            "/api/v1/hackathons",
            headers=organizer_headers(),
            json={"title": "Cup", "description": "Event"},
        )
    ).json()
    created = await client.post(
        f"/api/v1/hackathons/{hackathon['id']}/challenges",
        headers=organizer_headers(),
        json={
            "title": "Cache design",
            "description": "Sketch an LRU cache.",
            "constraints": "O(1) get/put",
            "specification": {"body": "Implement get and put."},
            "evaluation_criteria": [
                {"name": "Complexity", "description": "O(1) operations", "weight": 2}
            ],
        },
    )
    assert created.status_code == 201
    challenge_id = created.json()["id"]
    fetched = await client.get(
        f"/api/v1/challenges/{challenge_id}", headers=organizer_headers()
    )
    assert fetched.status_code == 200
    assert fetched.json()["specification"]["body"] == "Implement get and put."
    assert fetched.json()["evaluation_criteria"][0]["name"] == "Complexity"


async def test_challenge_accepts_several_weighted_criteria(client):
    hackathon = (
        await client.post(
            "/api/v1/hackathons",
            headers=organizer_headers(),
            json={"title": "Cup", "description": "Event"},
        )
    ).json()
    created = await client.post(
        f"/api/v1/hackathons/{hackathon['id']}/challenges",
        headers=organizer_headers(),
        json={
            "title": "Retries and logs",
            "description": "Explain both.",
            "constraints": "",
            "specification": {"body": "Describe the client."},
            "evaluation_criteria": [
                {"name": "Retry", "description": "Client retries failed calls", "weight": 1},
                {"name": "Logging", "description": "Writes structured logs", "weight": 3},
            ],
        },
    )
    assert created.status_code == 201
    by_name = {
        item["name"]: item["weight"] for item in created.json()["evaluation_criteria"]
    }
    assert by_name == {"Retry": 1, "Logging": 3}


async def test_challenge_rejects_duplicate_criterion_names(client):
    hackathon = (
        await client.post(
            "/api/v1/hackathons",
            headers=organizer_headers(),
            json={"title": "Cup", "description": "Event"},
        )
    ).json()
    created = await client.post(
        f"/api/v1/hackathons/{hackathon['id']}/challenges",
        headers=organizer_headers(),
        json={
            "title": "Dup",
            "description": "Dup",
            "specification": {"body": "Spec"},
            "evaluation_criteria": [
                {"name": "Retry", "description": "First", "weight": 1},
                {"name": "retry", "description": "Second", "weight": 2},
            ],
        },
    )
    assert created.status_code == 422
    assert "unique" in created.json()["error"]["message"]


async def test_challenge_rejects_more_than_twenty_criteria(client):
    hackathon = (
        await client.post(
            "/api/v1/hackathons",
            headers=organizer_headers(),
            json={"title": "Cup", "description": "Event"},
        )
    ).json()
    created = await client.post(
        f"/api/v1/hackathons/{hackathon['id']}/challenges",
        headers=organizer_headers(),
        json={
            "title": "Too many",
            "description": "Too many",
            "specification": {"body": "Spec"},
            "evaluation_criteria": [
                {"name": f"Criterion {i}", "description": "Look for this", "weight": 1}
                for i in range(21)
            ],
        },
    )
    assert created.status_code == 422


async def test_match_terms_round_trip_and_draft_replace(client):
    hackathon = (
        await client.post(
            "/api/v1/hackathons",
            headers=organizer_headers(),
            json={"title": "Cup", "description": "Event"},
        )
    ).json()
    created = await client.post(
        f"/api/v1/hackathons/{hackathon['id']}/challenges",
        headers=organizer_headers(),
        json={
            "title": "Retries",
            "description": "Explain retries.",
            "specification": {"body": "Describe the client."},
            "evaluation_criteria": [
                {
                    "name": "Retry",
                    "description": "Shown to participants.",
                    "weight": 1,
                    "match_terms": ["retry", "failed call"],
                }
            ],
        },
    )
    assert created.status_code == 201
    criterion = created.json()["evaluation_criteria"][0]
    assert criterion["match_terms"] == ["retry", "failed call"]
    assert criterion["scored_terms"] == ["retry", "failed call"]
    challenge_id = created.json()["id"]

    replaced = await client.put(
        f"/api/v1/challenges/{challenge_id}/rubric",
        headers=organizer_headers(),
        json={
            "specification": {"body": "Describe retries and logs."},
            "evaluation_criteria": [
                {
                    "name": "Logging",
                    "description": "Shown to participants.",
                    "weight": 2,
                    "match_terms": ["structured log"],
                }
            ],
        },
    )
    assert replaced.status_code == 200
    body = replaced.json()
    assert body["specification"]["body"] == "Describe retries and logs."
    assert body["evaluation_criteria"][0]["name"] == "Logging"
    assert body["evaluation_criteria"][0]["match_terms"] == ["structured log"]

    await client.post(
        f"/api/v1/hackathons/{hackathon['id']}/publish",
        headers=organizer_headers(),
    )
    await client.post(
        f"/api/v1/challenges/{challenge_id}/publish",
        headers=organizer_headers(),
    )
    locked = await client.put(
        f"/api/v1/challenges/{challenge_id}/rubric",
        headers=organizer_headers(),
        json={
            "specification": {"body": "Too late."},
            "evaluation_criteria": [
                {
                    "name": "Logging",
                    "description": "Shown to participants.",
                    "weight": 2,
                    "match_terms": ["log"],
                }
            ],
        },
    )
    assert locked.status_code == 422


async def test_rubric_preview_scores_a_sample_without_storing_it(client):
    preview = await client.post(
        "/api/v1/organizer/rubric-preview",
        headers=organizer_headers(),
        json={
            "evaluation_criteria": [
                {
                    "name": "Retry",
                    "description": "Shown to participants.",
                    "weight": 1,
                    "match_terms": ["retry"],
                },
                {
                    "name": "Logging",
                    "description": "Shown to participants.",
                    "weight": 3,
                    "match_terms": ["structured log"],
                },
            ],
            "sample": "The client retries failed calls.",
        },
    )
    assert preview.status_code == 200
    body = preview.json()
    assert body["score"] == 25
    by_name = {row["name"]: row for row in body["criteria"]}
    assert by_name["Retry"]["matched"] == ["retry"]
    assert by_name["Logging"]["missing"] == ["structured log"]
    assert "id" not in body
    denied = await client.post(
        "/api/v1/organizer/rubric-preview",
        headers=participant_headers(),
        json={
            "evaluation_criteria": [
                {
                    "name": "Retry",
                    "description": "Shown to participants.",
                    "weight": 1,
                    "match_terms": ["retry"],
                }
            ],
            "sample": "retries",
        },
    )
    assert denied.status_code == 403
    too_long = await client.post(
        "/api/v1/organizer/rubric-preview",
        headers=organizer_headers(),
        json={
            "evaluation_criteria": [
                {
                    "name": "Retry",
                    "description": "Shown to participants.",
                    "weight": 1,
                    "match_terms": ["retry"],
                }
            ],
            "sample": "a" * 200_001,
        },
    )
    assert too_long.status_code == 422


async def test_rubric_term_preview_uses_the_description_when_terms_are_blank(client):
    preview = await client.post(
        "/api/v1/organizer/rubric-terms",
        headers=organizer_headers(),
        json={"name": "Retry", "description": "Client retries failed calls", "match_terms": []},
    )
    assert preview.status_code == 200
    assert preview.json()["scored_terms"] == ["retry", "client", "retries", "failed", "calls"]
    denied = await client.post(
        "/api/v1/organizer/rubric-terms",
        headers=participant_headers(),
        json={"name": "Retry", "description": "Client retries failed calls"},
    )
    assert denied.status_code == 403


async def test_create_retrieve_and_list_submissions(client):
    challenge = await published_challenge(client)
    created = await client.post(
        f"/api/v1/challenges/{challenge['id']}/submissions",
        headers={**participant_headers(), "Idempotency-Key": "attempt-1"},
        json={"metadata": {"repo": "https://example.com/repo"}},
    )
    assert created.status_code == 201
    submission_id = created.json()["id"]
    assert created.json()["status"] == "created"
    assert created.json()["idempotent_replay"] is False

    fetched = await client.get(
        f"/api/v1/submissions/{submission_id}", headers=participant_headers()
    )
    assert fetched.status_code == 200
    assert fetched.json()["metadata"]["repo"] == "https://example.com/repo"

    mine = await client.get(
        f"/api/v1/users/{fetched.json()['participant_id']}/submissions",
        headers=participant_headers(),
    )
    assert mine.status_code == 200
    assert mine.json()[0]["id"] == submission_id

    listed = await client.get(
        f"/api/v1/challenges/{challenge['id']}/submissions",
        headers=organizer_headers(),
    )
    assert listed.status_code == 200
    assert listed.json()[0]["id"] == submission_id


async def test_upload_remembers_the_write_up_name(client):
    challenge = await published_challenge(client)
    created = await client.post(
        f"/api/v1/challenges/{challenge['id']}/submissions",
        headers={**participant_headers(), "Idempotency-Key": "named-writeup"},
        json={"metadata": {}},
    )
    submission_id = created.json()["id"]
    uploaded = await client.post(
        f"/api/v1/submissions/{submission_id}/artifact",
        headers=participant_headers(),
        files={"file": ("..\\notes\\writeup.txt", b"The client retries.", "text/plain")},
    )
    assert uploaded.status_code == 200
    assert uploaded.json()["artifact_filename"] == "writeup.txt"
    assert uploaded.json()["artifact_key"]
    fetched = await client.get(
        f"/api/v1/submissions/{submission_id}",
        headers=participant_headers(),
    )
    assert fetched.json()["artifact_filename"] == "writeup.txt"


async def test_health_and_request_id(client):
    response = await client.get("/health", headers={"X-Request-ID": "req-123"})
    assert response.status_code == 200
    assert response.headers["X-Request-ID"] == "req-123"


async def test_ui_home_renders(client):
    response = await client.get("/")
    assert response.status_code == 200
    assert "ChallengeForge" in response.text
