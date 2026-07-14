from internship_activity_tracker.application import user_service
from internship_activity_tracker.infrastructure.models import Batch, User


def test_list_incomplete_profiles_uses_corpus_profile_when_available(session):
    batch = Batch(name="Batch A")
    session.add(batch)
    session.flush()

    admin = User(name="Admin User", corpus_username="admin", role="admin")
    session.add(admin)
    session.flush()

    intern = User(name="Intern User", corpus_username="intern", role="intern", batch_id=batch.id)
    session.add(intern)
    session.flush()

    results = user_service.list_incomplete_profiles(
        session,
        admin,
    )

    assert len(results) == 1
    assert results[0]["user"]["id"] == intern.id
    assert "GitLab Username" in results[0]["missing_fields"]
