"""Reusable review transitions for request-like models (ADR-004)."""

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from django.db import transaction
from django.core.exceptions import ValidationError
from django.utils import timezone

from apps.core.api import APIError
from apps.core.accounts.audit import record_security_event
from apps.core.accounts.services import _normalize_role
from apps.core.models import (
    Constant,
    CreditTransferRequest,
    GradeAppeal,
    Grade,
    Internship,
    InternshipRequest,
    Proposal,
    RefundRequest,
    ScholarshipApplication,
    StudentServiceRequest,
    ThesisProgressReport,
    TransferRequest,
    UserAccount,
    Person,
)


@dataclass(frozen=True)
class RequestDefinition:
    model: type
    status_field: str
    reviewer_roles: frozenset[str]


REQUEST_MODELS = {
    "student-service": RequestDefinition(
        StudentServiceRequest, "service_decision_state", frozenset({"education_officer", "admin"})
    ),
    "scholarship-application": RequestDefinition(
        ScholarshipApplication, "scholarship_status", frozenset({"scholarship_officer", "admin"})
    ),
    "proposal": RequestDefinition(
        Proposal, "proposal_status", frozenset({"professor", "education_officer", "admin"})
    ),
    "transfer": RequestDefinition(
        TransferRequest, "review_status", frozenset({"education_officer", "admin", "faculty_manager", "department_manager"})
    ),
    "credit-transfer": RequestDefinition(
        CreditTransferRequest, "status", frozenset({"education_officer", "admin", "faculty_manager", "department_manager"})
    ),
    "internship-request": RequestDefinition(
        InternshipRequest, "status", frozenset({"student_affairs_officer", "admin"})
    ),
    "internship": RequestDefinition(
        Internship, "status", frozenset({"student_affairs_officer", "admin"})
    ),
    "refund": RequestDefinition(
        RefundRequest, "refund_review_state", frozenset({"finance_officer", "education_officer", "admin"})
    ),
    "grade-appeal": RequestDefinition(
        GradeAppeal, "appeal_status", frozenset({"education_officer", "professor", "admin"})
    ),
    "thesis-progress-report": RequestDefinition(
        ThesisProgressReport,
        "review_status",
        frozenset({"professor", "education_officer", "admin"}),
    ),
}

ALLOWED_TARGETS = frozenset({"in_review", "approved", "rejected"})


def _definition_for_instance(instance):
    for definition in REQUEST_MODELS.values():
        if isinstance(instance, definition.model):
            return definition
    raise APIError("unsupported_request_type", "This request type does not support review.", 404)


def _status_category(model, field_name):
    field = model._meta.get_field(field_name)
    choices = field.get_limit_choices_to()
    return choices.get("category")

def _resolve_reviewer_account(reviewer):
    """
    Resolve a single active reviewer account.

    A UserAccount is preferred. For backward compatibility, a Person
    is accepted only when exactly one active account exists.
    """
    if isinstance(reviewer, UserAccount):
        account = (
            UserAccount.objects
            .select_related("role", "person")
            .filter(
                pk=reviewer.pk,
                is_active=True,
                role__is_active=True,
            )
            .first()
        )
        return account

    if isinstance(reviewer, Person):
        accounts = list(
            UserAccount.objects
            .select_related("role", "person")
            .filter(
                person=reviewer,
                is_active=True,
                role__is_active=True,
            )
            .order_by("pk")[:2]
        )
        if len(accounts) == 1:
            return accounts[0]

    return None
@transaction.atomic
def transition_request(instance, target_status, reviewer=None, review_note="", final_score=None):
    """Move a supported request from submission/review into a valid next state."""
    definition = _definition_for_instance(instance)
    reviewer_account = _resolve_reviewer_account(reviewer)

    if (
        reviewer_account is None
        or _normalize_role(reviewer_account.role.role_name)
        not in definition.reviewer_roles
    ):
        raise APIError("permission_denied", "Permission denied.", 403)

    if not isinstance(target_status, str):
        raise APIError("invalid_transition", "The requested status transition is invalid.")
    if not isinstance(review_note, str) or len(review_note) > 3000:
        raise APIError("invalid_review_note", "review_note must be a string of at most 3000 characters.")
    target_code = target_status.strip().casefold()
    if target_code not in ALLOWED_TARGETS:
        raise APIError("invalid_transition", "The requested status transition is invalid.")
    if (
        isinstance(instance, GradeAppeal)
        and target_code == "approved"
        and _normalize_role(reviewer_account.role.role_name) not in {"education_officer", "admin"}
    ):
        raise APIError(
            "grade_finalization_permission_required",
            "Only an education officer or administrator may approve a grade appeal and change a finalized score.",
            403,
        )

    if isinstance(instance, GradeAppeal):
        if target_code == "approved":
            if final_score is None:
                raise APIError("final_score_required", "An approved grade appeal requires the final approved score.")
            if isinstance(final_score, bool):
                raise APIError("invalid_final_score", "final_score must be a number between 0 and 20.")
            try:
                final_score = Decimal(str(final_score))
            except (InvalidOperation, TypeError, ValueError):
                raise APIError("invalid_final_score", "final_score must be a valid number between 0 and 20.")
            if not final_score.is_finite() or final_score < 0 or final_score > 20:
                raise APIError("invalid_final_score", "final_score must be between 0 and 20.")
            final_score = final_score.quantize(Decimal("0.01"))
        elif final_score is not None:
            raise APIError("final_score_not_allowed", "A final score can only be supplied when approving a grade appeal.")
    elif final_score is not None:
        raise APIError("final_score_not_supported", "final_score is only supported for grade appeals.")

    current = definition.model.objects.select_for_update().filter(pk=instance.pk).first()
    if current is None:
        raise APIError("request_not_found", "Request not found.", 404)

    status_field = definition.status_field
    current_status = getattr(current, status_field)
    current_code = current_status.code.casefold() if current_status else None

    if current_code == target_code:
        return current

    if current_code == "submitted":
        allowed_from_current = frozenset({"in_review"})
    # Legacy `pending` data represents submitted requests. Older admin flows
    # made decisions without an explicit in-review state, so those remain valid.
    elif current_code == "pending":
        allowed_from_current = ALLOWED_TARGETS
    elif current_code == "in_review":
        allowed_from_current = frozenset({"approved", "rejected"})
    else:
        allowed_from_current = frozenset()
    if target_code not in allowed_from_current:
        raise APIError("invalid_transition", "The requested status transition is invalid.")

    category = _status_category(definition.model, status_field)
    target = Constant.objects.filter(
        category=category,
        code__iexact=target_code,
        is_active=True,
    ).first()
    if target is None:
        raise APIError(
            "request_status_unavailable",
            f"The {target_code} status has not been configured for this request.",
            500,
        )

    if isinstance(current, GradeAppeal) and target_code == "approved":
        grade = (
            Grade.objects.select_for_update()
            .filter(enrollment_id=current.enrollment_id)
            .order_by("-pk")
            .first()
        )
        if grade is None or grade.status != Grade.Status.FINALIZED:
            raise APIError(
                "grade_not_available",
                "Only a finalized grade can be adjusted through an approved appeal.",
                409,
            )
        grade.score = final_score
        grade.finalized_at = timezone.now()
        grade.finalized_by = reviewer_account
        try:
            grade.full_clean()
            grade.save(update_fields=["score", "finalized_at", "finalized_by"])
        except ValidationError as error:
            raise APIError("grade_validation_error", str(error)) from error
        record_security_event(
            "grade_appeal_adjustment",
            actor=reviewer_account.person,
            account=reviewer_account,
            success=True,
            metadata={
                "grade_id": grade.pk,
                "enrollment_id": current.enrollment_id,
                "appeal_id": current.pk,
            },
        )
        from apps.core.grading.services import notify_grade_change, refresh_student_academic_metrics
        refresh_student_academic_metrics(current.enrollment.student_id)
        transaction.on_commit(lambda grade_id=grade.pk: notify_grade_change(grade_id, correction=True))

    setattr(current, status_field, target)
    update_fields = [status_field]
    if target_code in {"approved", "rejected"} and definition.model in {Internship, RefundRequest}:
        current.reviewed_by = reviewer_account
        current.reviewed_at = timezone.now()
        update_fields.extend(["reviewed_by", "reviewed_at"])
        if definition.model is RefundRequest:
            current.review_note = review_note.strip()
            update_fields.append("review_note")
    current.save(update_fields=update_fields)
    return current
