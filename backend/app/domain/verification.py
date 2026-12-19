"""Which claim statuses may be used in an application.

Only claims the candidate confirmed (or that were verified at the source)
are usable. Everything else must stay out of generated documents.
"""

from app.domain.candidate import VerificationStatus

APPROVED_STATUSES = frozenset(
    {
        VerificationStatus.CANDIDATE_CONFIRMED,
        VerificationStatus.CANDIDATE_CORRECTED,
        VerificationStatus.SOURCE_VERIFIED,
    }
)


def is_approved(status: VerificationStatus) -> bool:
    return status in APPROVED_STATUSES
