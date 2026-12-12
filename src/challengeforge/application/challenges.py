from dataclasses import dataclass
from uuid import UUID, uuid4

from challengeforge.application import UnitOfWork, require_non_empty, require_organizer
from challengeforge.application.rubric import (
    RubricResult,
    normalize_match_terms,
    public_criteria,
    score_sample,
)
from challengeforge.domain.enums import ChallengeStatus, EvaluationStatus, HackathonStatus
from challengeforge.domain.exceptions import NotFoundError, PermissionDenied, ValidationFailed
from challengeforge.domain.models import (
    MAX_CRITERION_WEIGHT,
    MAX_EVALUATION_CRITERIA,
    Challenge,
    EvaluationCriterion,
    Submission,
)
from challengeforge.identity import CurrentUser


@dataclass(frozen=True)
class TermCoverageTerm:
    criterion: str
    weight: int
    term: str
    missing_count: int
    scored_count: int
    everyone_matched: bool
    nobody_matched: bool


@dataclass(frozen=True)
class SharedTextPair:
    submission_a: UUID
    submission_b: UUID
    participant_a: str
    participant_b: str
    shared_chunks: int
    shared_chars: int


@dataclass(frozen=True)
class SharedText:
    pairs: tuple[SharedTextPair, ...]


@dataclass(frozen=True)
class TermCoverage:
    empty_hand_ins: int
    scored_count: int
    terms: tuple[TermCoverageTerm, ...]


class ChallengeService:
    def __init__(self, uow: UnitOfWork) -> None:
        self.uow = uow

    async def list_for_hackathon(
        self, actor: CurrentUser, hackathon_id: UUID
    ) -> list[Challenge]:
        hackathon = await self.uow.hackathons.get(hackathon_id)
        if hackathon is None:
            raise NotFoundError("Hackathon not found.")
        if hackathon.status != HackathonStatus.PUBLISHED and not actor.is_organizer:
            raise NotFoundError("Hackathon not found.")
        return await self.uow.challenges.list_for_hackathon(
            hackathon_id, include_unpublished=actor.is_organizer
        )

    async def get_challenge(self, actor: CurrentUser, challenge_id: UUID) -> Challenge:
        challenge = await self.uow.challenges.get(challenge_id)
        if challenge is None:
            raise NotFoundError("Challenge not found.")
        hackathon = await self.uow.hackathons.get(challenge.hackathon_id)
        visible_to_participant = (
            hackathon is not None
            and hackathon.status == HackathonStatus.PUBLISHED
            and challenge.status == ChallengeStatus.PUBLISHED
        )
        if not visible_to_participant and not actor.is_organizer:
            raise NotFoundError("Challenge not found.")
        return challenge

    async def create_challenge(
        self,
        actor: CurrentUser,
        hackathon_id: UUID,
        *,
        title: str,
        description: str,
        constraints: str,
        specification_body: str,
        criteria: list[tuple[str, str, int, tuple[str, ...]]],
    ) -> Challenge:
        require_organizer(actor)
        hackathon = await self.uow.hackathons.get(hackathon_id)
        if hackathon is None:
            raise NotFoundError("Hackathon not found.")
        if hackathon.organizer_id != actor.id:
            raise PermissionDenied("Only the creating organizer may add challenges.")
        title = require_non_empty(title, "title")
        description = require_non_empty(description, "description")
        specification_body = require_non_empty(specification_body, "specification")
        parsed = self._validated_criteria(criteria)
        challenge = await self.uow.challenges.add(
            hackathon_id=hackathon_id,
            title=title,
            description=description,
            constraints=constraints or "",
            specification_body=specification_body,
            criteria=parsed,
        )
        await self.uow.session.commit()
        return challenge

    async def publish_challenge(self, actor: CurrentUser, challenge_id: UUID) -> Challenge:
        require_organizer(actor)
        challenge = await self.uow.challenges.get(challenge_id)
        if challenge is None:
            raise NotFoundError("Challenge not found.")
        hackathon = await self.uow.hackathons.get(challenge.hackathon_id)
        if hackathon is None or hackathon.organizer_id != actor.id:
            raise PermissionDenied("Only the creating organizer may publish this challenge.")
        if challenge.status == ChallengeStatus.PUBLISHED:
            return challenge
        if challenge.status != ChallengeStatus.DRAFT:
            raise ValidationFailed("Only draft challenges can be published.")
        if not challenge.is_publishable():
            raise ValidationFailed(
                "A challenge needs a specification and at least one evaluation criterion before publish."
            )
        published = await self.uow.challenges.save_status(
            challenge_id, ChallengeStatus.PUBLISHED
        )
        await self.uow.session.commit()
        return published

    async def close_challenge(
        self, actor: CurrentUser, challenge_id: UUID
    ) -> Challenge:
        require_organizer(actor)
        # Submission acceptance takes FOR SHARE on this row. This FOR UPDATE
        # establishes whether acceptance or close is authoritative first.
        challenge = await self.uow.challenges.get_for_close(challenge_id)
        if challenge is None:
            raise NotFoundError("Challenge not found.")
        hackathon = await self.uow.hackathons.get(challenge.hackathon_id)
        if hackathon is None or hackathon.organizer_id != actor.id:
            raise PermissionDenied("Only the creating organizer may close this challenge.")
        if challenge.status == ChallengeStatus.CLOSED:
            return challenge
        if challenge.status != ChallengeStatus.PUBLISHED:
            raise ValidationFailed("Only published challenges can be closed.")
        closed = await self.uow.challenges.save_status(
            challenge_id, ChallengeStatus.CLOSED
        )
        await self.uow.session.commit()
        return closed

    async def replace_draft_rubric(
        self,
        actor: CurrentUser,
        challenge_id: UUID,
        *,
        specification_body: str,
        criteria: list[tuple[str, str, int, tuple[str, ...]]],
    ) -> Challenge:
        """Replace the answer key before anyone can be scored against it."""
        require_organizer(actor)
        challenge = await self.uow.challenges.get(challenge_id)
        if challenge is None:
            raise NotFoundError("Challenge not found.")
        hackathon = await self.uow.hackathons.get(challenge.hackathon_id)
        if hackathon is None or hackathon.organizer_id != actor.id:
            raise PermissionDenied("Only the creating organizer may edit this challenge.")
        if challenge.status != ChallengeStatus.DRAFT:
            raise ValidationFailed(
                "Only a draft challenge can change its rubric. Published scores stay tied to the terms that produced them."
            )
        specification_body = require_non_empty(specification_body, "specification")
        parsed = self._validated_criteria(criteria)
        if not parsed:
            raise ValidationFailed("A draft rubric needs at least one evaluation criterion.")
        updated = await self.uow.challenges.replace_rubric(
            challenge_id,
            specification_body=specification_body,
            criteria=parsed,
        )
        await self.uow.session.commit()
        return updated

    def preview_rubric(
        self,
        actor: CurrentUser,
        criteria: list[tuple[str, str, int, tuple[str, ...]]],
        sample: str,
    ) -> RubricResult:
        """Same score a submission would get. No challenge, submission, or evaluation row."""
        require_organizer(actor)
        parsed = self._validated_criteria(criteria)
        if not parsed:
            raise ValidationFailed("A rubric preview needs at least one evaluation criterion.")
        drafted = [
            EvaluationCriterion(
                id=uuid4(),
                name=name,
                description=description,
                weight=weight,
                match_terms=match_terms,
            )
            for name, description, weight, match_terms in parsed
        ]
        return score_sample(sample, drafted)

    def _validated_criteria(
        self, criteria: list[tuple[str, str, int, tuple[str, ...]]]
    ) -> list[tuple[str, str, int, tuple[str, ...]]]:
        if len(criteria) > MAX_EVALUATION_CRITERIA:
            raise ValidationFailed(
                f"A challenge can have at most {MAX_EVALUATION_CRITERIA} evaluation criteria."
            )
        parsed: list[tuple[str, str, int, tuple[str, ...]]] = []
        seen: set[str] = set()
        for name, criterion_description, weight, match_terms in criteria:
            if weight < 1 or weight > MAX_CRITERION_WEIGHT:
                raise ValidationFailed(
                    f"Evaluation criterion weight must be from 1 to {MAX_CRITERION_WEIGHT}."
                )
            cleaned_name = require_non_empty(name, "criterion name")
            key = cleaned_name.casefold()
            if key in seen:
                raise ValidationFailed("Evaluation criterion names must be unique.")
            seen.add(key)
            parsed.append(
                (
                    cleaned_name,
                    require_non_empty(criterion_description, "criterion description"),
                    weight,
                    normalize_match_terms(match_terms),
                )
            )
        return parsed

    async def list_submissions(
        self, actor: CurrentUser, challenge_id: UUID
    ) -> list[Submission]:
        require_organizer(actor)
        challenge = await self.uow.challenges.get(challenge_id)
        if challenge is None:
            raise NotFoundError("Challenge not found.")
        hackathon = await self.uow.hackathons.get(challenge.hackathon_id)
        if hackathon is None or hackathon.organizer_id != actor.id:
            raise PermissionDenied("Only the creating organizer may list these submissions.")
        return await self.uow.submissions.list_for_challenge(challenge_id)

    async def term_coverage(self, actor: CurrentUser, challenge_id: UUID) -> TermCoverage:
        """Count stored misses. Empty hand-ins stay out of the fractions."""
        submissions = await self.list_submissions(actor, challenge_id)
        empty = 0
        scored = 0
        # (criterion, term) -> [missing, seen, weight]
        counts: dict[tuple[str, str], list[int]] = {}
        for submission in submissions:
            if not submission.artifact_key:
                empty += 1
                continue
            evaluation = await self.uow.evaluations.get_by_submission(submission.id)
            if evaluation is None or evaluation.status != EvaluationStatus.SUCCEEDED:
                continue
            lines = public_criteria(evaluation.result_metadata)
            if not lines:
                continue
            scored += 1
            for line in lines:
                for term in (*line.matched, *line.missing):
                    bucket = counts.setdefault((line.name, term), [0, 0, line.weight])
                    bucket[1] += 1
                    if term in line.missing:
                        bucket[0] += 1
        terms = []
        for (criterion, term), (missing, seen, weight) in counts.items():
            terms.append(
                TermCoverageTerm(
                    criterion=criterion,
                    weight=weight,
                    term=term,
                    missing_count=missing,
                    scored_count=seen,
                    everyone_matched=missing == 0 and seen >= 3,
                    nobody_matched=missing == seen and seen >= 3,
                )
            )
        terms.sort(key=lambda item: (-item.missing_count, -item.weight, item.term))
        return TermCoverage(
            empty_hand_ins=empty,
            scored_count=scored,
            terms=tuple(terms),
        )

    async def shared_text(self, actor: CurrentUser, challenge_id: UUID) -> SharedText:
        """Exact chunk hashes shared by two participants. Not a verdict."""
        await self.list_submissions(actor, challenge_id)
        rows = await self.uow.document_chunks.long_chunks_for_challenge(challenge_id)
        by_hash: dict[str, dict[UUID, tuple[UUID, int]]] = {}
        for digest, submission_id, participant_id, length in rows:
            by_hash.setdefault(digest, {})[submission_id] = (participant_id, length)
        found: dict[tuple[UUID, UUID], dict] = {}
        for subs in by_hash.values():
            items = list(subs.items())
            for left in range(len(items)):
                for right in range(left + 1, len(items)):
                    sub_a, (person_a, chars_a) = items[left]
                    sub_b, (person_b, _chars_b) = items[right]
                    if person_a == person_b:
                        continue
                    if sub_a > sub_b:
                        sub_a, sub_b = sub_b, sub_a
                        person_a, person_b = person_b, person_a
                    bucket = found.setdefault(
                        (sub_a, sub_b),
                        {"a": person_a, "b": person_b, "chunks": 0, "chars": 0},
                    )
                    bucket["chunks"] += 1
                    bucket["chars"] += chars_a
        pairs: list[SharedTextPair] = []
        for (sub_a, sub_b), bucket in found.items():
            user_a = await self.uow.users.get(bucket["a"])
            user_b = await self.uow.users.get(bucket["b"])
            pairs.append(
                SharedTextPair(
                    submission_a=sub_a,
                    submission_b=sub_b,
                    participant_a=user_a.display_name if user_a else str(bucket["a"]),
                    participant_b=user_b.display_name if user_b else str(bucket["b"]),
                    shared_chunks=bucket["chunks"],
                    shared_chars=bucket["chars"],
                )
            )
        pairs.sort(key=lambda item: (-item.shared_chars, str(item.submission_a)))
        return SharedText(pairs=tuple(pairs))
