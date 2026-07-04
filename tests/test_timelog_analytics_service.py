from internship_activity_tracker.application import timelog_analytics_service as svc


class _InternReq:
    def __init__(self, gitlab_username: str, name: str = ""):
        self.gitlab_username = gitlab_username
        self.name = name


def test_date_range_is_inclusive_and_zero_filled():
    assert svc._date_range("2025-06-01", "2025-06-03") == [
        "2025-06-01",
        "2025-06-02",
        "2025-06-03",
    ]


def test_date_range_handles_reversed_bounds():
    assert svc._date_range("2025-06-03", "2025-06-01") == [
        "2025-06-01",
        "2025-06-02",
        "2025-06-03",
    ]


def _mock_detail(daily_time_spent, daily_time_categorized, total_seconds, mrs, issues, projects_all):
    def _fake_get_user_detail(*args, **kwargs):
        return {
            "profile": {
                "data": {
                    "daily_time_spent": daily_time_spent,
                    "daily_time_categorized": daily_time_categorized,
                    "total_time_spent_seconds": total_seconds,
                    "mrs": mrs,
                    "issues": issues,
                    "projects": {"all": projects_all},
                }
            }
        }

    return _fake_get_user_detail


class TestInternTimelogAnalytics:
    def test_computes_daily_category_and_project_breakdowns(self, monkeypatch):
        monkeypatch.setattr(
            svc.compliance_service,
            "get_user_detail",
            _mock_detail(
                daily_time_spent={"2025-06-01": 3600, "2025-06-03": 1800},
                daily_time_categorized={
                    "2025-06-01": {"mrs_open": 3600},
                    "2025-06-03": {"issues_closed": 1800},
                },
                total_seconds=5400,
                mrs=[{"project_id": 1, "time_stats": {"total_time_spent": 3600}}],
                issues=[{"project_id": 2, "time_stats": {"total_time_spent": 1800}}],
                projects_all=[{"id": 1, "name_with_namespace": "grp/proj-a"}, {"id": 2, "name": "proj-b"}],
            ),
        )

        result = svc.get_intern_timelog_analytics(
            object(), "jdoe", since="2025-06-01", until="2025-06-03", name="Jane"
        )

        assert result["gitlab_username"] == "jdoe"
        assert result["name"] == "Jane"
        assert result["total_hours"] == 1.5
        assert result["daily_breakdown"] == [
            {"date": "2025-06-01", "hours": 1.0},
            {"date": "2025-06-02", "hours": 0.0},
            {"date": "2025-06-03", "hours": 0.5},
        ]
        assert result["category_breakdown"] == {"issues": 0.5, "mrs": 1.0}
        assert result["project_breakdown"] == [
            {"project_id": 1, "project_path": "grp/proj-a", "hours": 1.0},
            {"project_id": 2, "project_path": "proj-b", "hours": 0.5},
        ]
        assert result["expected_hours_target"] is None
        assert result["below_target"] is False

    def test_expected_target_is_prorated_and_flags_below_target(self, monkeypatch):
        monkeypatch.setattr(
            svc.compliance_service,
            "get_user_detail",
            _mock_detail(
                daily_time_spent={},
                daily_time_categorized={},
                total_seconds=0,
                mrs=[],
                issues=[],
                projects_all=[],
            ),
        )

        # 7-day range, expected_weekly_hours=14 -> target is exactly 14 hours; 0 logged -> below target.
        result = svc.get_intern_timelog_analytics(
            object(),
            "jdoe",
            since="2025-06-01",
            until="2025-06-07",
            expected_weekly_hours=14,
        )

        assert result["expected_hours_target"] == 14.0
        assert result["below_target"] is True


class TestBatchTimelogAnalytics:
    def test_aggregates_totals_and_respects_allowed_usernames(self, monkeypatch):
        per_user = {
            "alice": {"total_hours": 10.0, "below_target": False},
            "bob": {"total_hours": 4.0, "below_target": True},
        }

        def _fake_intern(_client, username, *, since, until, name="", expected_weekly_hours=None, **_kwargs):
            base = dict(per_user[username])
            base.update(
                gitlab_username=username,
                name=name or username,
                since=since,
                until=until,
                expected_hours_target=expected_weekly_hours,
                daily_breakdown=[],
                category_breakdown={"issues": 0.0, "mrs": 0.0},
                project_breakdown=[],
            )
            return base

        monkeypatch.setattr(svc, "get_intern_timelog_analytics", _fake_intern)

        interns = [_InternReq("alice", "Alice"), _InternReq("bob", "Bob"), _InternReq("carol", "Carol")]
        result = svc.get_batch_timelog_analytics(
            object(),
            interns,
            since="2025-06-01",
            until="2025-06-07",
            expected_weekly_hours=14,
            allowed_usernames=["alice", "bob"],
        )

        usernames = [row["gitlab_username"] for row in result["interns"]]
        assert usernames == ["alice", "bob"]
        assert result["batch_summary"] == {
            "total_hours": 14.0,
            "average_hours": 7.0,
            "expected_hours_target": 14,
            "below_target_count": 1,
        }

    def test_per_intern_failure_falls_back_to_empty_result(self, monkeypatch):
        def _fake_intern(_client, username, *, since, until, name="", expected_weekly_hours=None, **_kwargs):
            if username == "broken":
                raise RuntimeError("boom")
            return {
                "gitlab_username": username,
                "total_hours": 2.0,
                "below_target": False,
            }

        monkeypatch.setattr(svc, "get_intern_timelog_analytics", _fake_intern)

        interns = [_InternReq("broken"), _InternReq("ok")]
        result = svc.get_batch_timelog_analytics(
            object(), interns, since="2025-06-01", until="2025-06-01"
        )

        broken_row = next(r for r in result["interns"] if r["gitlab_username"] == "broken")
        assert broken_row["total_hours"] == 0.0
        assert broken_row["daily_breakdown"] == [{"date": "2025-06-01", "hours": 0.0}]
        assert result["batch_summary"]["total_hours"] == 2.0
