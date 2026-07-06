from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from internship_activity_tracker.application import hackathon_service
from internship_activity_tracker.infrastructure.database import Base
from internship_activity_tracker.infrastructure.models import Hackathon, HackathonSubmission


def test_hackathon_detail_ranks_submissions_and_exports_csv() -> None:
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as session:
        hackathon = Hackathon(name="Global Hack", start_date="2026-01-01", end_date="2026-01-05", status="active")
        session.add(hackathon)
        session.flush()

        session.add_all(
            [
                HackathonSubmission(
                    hackathon_id=hackathon.id,
                    team_name="Team Alpha",
                    submission_title="Alpha App",
                    submission_link="https://example.com/alpha",
                    submitted_at="2026-01-02",
                    innovation=5,
                    impact=4,
                    feasibility=3,
                    presentation=2,
                ),
                HackathonSubmission(
                    hackathon_id=hackathon.id,
                    team_name="Team Beta",
                    submission_title="Beta App",
                    submission_link="https://example.com/beta",
                    submitted_at="2026-01-03",
                    innovation=4,
                    impact=5,
                    feasibility=5,
                    presentation=4,
                ),
            ]
        )
        session.commit()

        detail = hackathon_service.get_hackathon_detail(session, hackathon.id)
        assert detail["submission_count"] == 2
        assert detail["submissions"][0]["team_name"] == "Team Beta"
        assert detail["submissions"][0]["total_score"] == 18
        assert detail["submissions"][0]["rank"] == 1
        assert detail["submissions"][1]["team_name"] == "Team Alpha"
        assert detail["submissions"][1]["total_score"] == 14
        assert detail["submissions"][1]["rank"] == 2

        csv_content = hackathon_service.export_hackathon_submissions_csv(session, hackathon.id)
        assert "team_name,submission_title,total_score" in csv_content
        assert "Team Beta" in csv_content
