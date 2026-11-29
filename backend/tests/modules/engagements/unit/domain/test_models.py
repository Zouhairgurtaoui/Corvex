"""Engagement domain rules: identity, timestamps, lifecycle, and revisioning."""

from datetime import UTC, datetime, timedelta

import pytest

from corvex.modules.engagements.domain.models import Engagement, EngagementArchivedError
from corvex.shared.identifiers import EngagementId


def make_engagement(**overrides: object) -> Engagement:
    now = datetime(2026, 11, 29, 12, 0, tzinfo=UTC)
    data: dict[str, object] = {
        "engagement_id": EngagementId("eng-1"),
        "name": "Acme Lab",
        "target": "https://acme.test",
        "description": "Authorized lab",
        "created_at": now,
        "updated_at": now,
    }
    data.update(overrides)
    return Engagement(**data)  # type: ignore[arg-type]


def test_engagement_requires_identity_name_and_target() -> None:
    with pytest.raises(ValueError):
        make_engagement(engagement_id=EngagementId(" "))
    with pytest.raises(ValueError):
        make_engagement(name="  ")
    with pytest.raises(ValueError):
        make_engagement(target="")


def test_engagement_requires_timezone_aware_timestamps() -> None:
    naive = datetime(2026, 11, 29, 12, 0)
    with pytest.raises(ValueError):
        make_engagement(created_at=naive)
    with pytest.raises(ValueError):
        make_engagement(updated_at=naive)


def test_update_requires_active_engagement_and_changes_revision() -> None:
    engagement = make_engagement()
    later = engagement.updated_at + timedelta(minutes=1)

    updated = engagement.update(at=later, name="Renamed", description="Updated")

    assert updated.name == "Renamed"
    assert updated.description == "Updated"
    assert updated.revision == 2
    assert updated.updated_at == later
    assert engagement.revision == 1


def test_update_rejects_empty_change_and_time_regression() -> None:
    engagement = make_engagement()
    with pytest.raises(ValueError):
        engagement.update(at=engagement.updated_at + timedelta(seconds=1))
    with pytest.raises(ValueError):
        engagement.update(at=engagement.updated_at - timedelta(seconds=1), name="x")


def test_archive_is_idempotent_and_blocks_further_changes() -> None:
    engagement = make_engagement()
    archived_at = engagement.updated_at + timedelta(minutes=5)

    archived = engagement.archive(at=archived_at)
    assert archived.archived_at == archived_at
    assert archived.revision == 2
    assert archived.archive(at=archived_at) is archived

    with pytest.raises(EngagementArchivedError):
        archived.update(at=archived_at + timedelta(minutes=1), name="Nope")
    with pytest.raises(EngagementArchivedError):
        archived.require_active()
