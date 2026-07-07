import os
from datetime import datetime, timezone
from unittest.mock import patch

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from internship_activity_tracker.application.auth_service import sync_user_from_corpus
from internship_activity_tracker.application.institution_service import sync_institution
from internship_activity_tracker.infrastructure.database import Base
from internship_activity_tracker.infrastructure.models import Institution


@pytest.fixture()
def session():
    url = os.environ["DATABASE_URL"]
    engine = create_engine(url)
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    db = factory()
    yield db
    db.close()
    Base.metadata.drop_all(engine)
    engine.dispose()


def test_sync_institution_returns_cached_row_without_calling_corpus(session):
    session.add(
        Institution(
            id="inst-1",
            university_name="Osmania University",
            college_name="Some College",
            synced_at=datetime.now(timezone.utc),
        )
    )
    session.flush()

    with patch("internship_activity_tracker.application.institution_service.CorpusClient") as MockClient:
        result = sync_institution(session, "inst-1", corpus_token="token")

    assert result is not None
    assert result.college_name == "Some College"
    MockClient.assert_not_called()


def test_sync_institution_returns_none_without_token_and_no_cache(session):
    with patch("internship_activity_tracker.application.institution_service.CorpusClient") as MockClient:
        result = sync_institution(session, "unseen-id", corpus_token=None)

    assert result is None
    MockClient.assert_not_called()
    assert session.get(Institution, "unseen-id") is None


def test_sync_institution_fetches_and_persists_new_institution(session):
    with patch("internship_activity_tracker.application.institution_service.CorpusClient") as MockClient:
        instance = MockClient.return_value
        instance.get_institution.return_value = {
            "university_name": "JNTU",
            "college_name": "JNTU College of Engineering",
            "district": "hyderabad",
            "college_type": "co_ed",
            "management_type": "government",
            "medium": "english",
        }

        result = sync_institution(session, "inst-2", corpus_token="token")

    assert result is not None
    assert result.id == "inst-2"
    assert result.college_name == "JNTU College of Engineering"
    assert result.district == "hyderabad"
    assert instance.token == "token"

    persisted = session.get(Institution, "inst-2")
    assert persisted is not None
    assert persisted.management_type == "government"


def test_sync_institution_swallows_corpus_failures(session):
    with patch("internship_activity_tracker.application.institution_service.CorpusClient") as MockClient:
        instance = MockClient.return_value
        instance.get_institution.side_effect = RuntimeError("Corpus is down")

        result = sync_institution(session, "inst-3", corpus_token="token")

    assert result is None
    assert session.get(Institution, "inst-3") is None


def test_sync_institution_returns_none_when_corpus_has_no_such_institution(session):
    with patch("internship_activity_tracker.application.institution_service.CorpusClient") as MockClient:
        instance = MockClient.return_value
        instance.get_institution.return_value = None

        result = sync_institution(session, "inst-4", corpus_token="token")

    assert result is None
    assert session.get(Institution, "inst-4") is None


def test_login_sync_populates_institution_id_when_sync_succeeds(session):
    with patch("internship_activity_tracker.application.institution_service.CorpusClient") as MockClient:
        instance = MockClient.return_value
        instance.get_institution.return_value = {
            "university_name": "Osmania University",
            "college_name": "Osmania College",
        }

        user = sync_user_from_corpus(
            session,
            {
                "username": "alice",
                "full_name": "Alice",
                "institution_id": "inst-5",
                "institution_name": "Osmania College",
            },
            corpus_token="token",
        )

    assert user.institution_id == "inst-5"
    assert session.get(Institution, "inst-5") is not None


def test_login_sync_leaves_institution_id_null_without_token(session):
    user = sync_user_from_corpus(
        session,
        {
            "username": "bob",
            "full_name": "Bob",
            "institution_id": "inst-6",
            "institution_name": "Some College",
        },
    )

    assert user.institution_id is None
    # The display string is preserved even though the structured FK isn't synced yet.
    assert user.institution_name == "Some College"
    assert session.get(Institution, "inst-6") is None
