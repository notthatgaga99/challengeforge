from uuid import UUID, uuid4

from challengeforge.application import UnitOfWork, require_non_empty, require_organizer
from challengeforge.application.rubric import (
    RubricResult,
    normalize_match_terms,
    score_sample,
)
from challengeforge.domain.enums import ChallengeStatus, HackathonStatus
from challengeforge.domain.exceptions import NotFoundError, PermissionDenied, ValidationFailed
from challengeforge.domain.models import (
    MAX_CRITERION_WEIGHT,
    MAX_EVALUATION_CRITERIA,
    Challenge,
    EvaluationCriterion,
    Submission,
)
from challengeforge.identity import CurrentUser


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
