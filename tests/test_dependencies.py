import pytest
from fastapi import HTTPException

from app.dependencies import (
    require_faculty_or_admin,
    require_incharge_or_admin,
    require_mentor_or_admin,
    require_review_access,
)


class _FakeUser:
    def __init__(self, role: str):
        self.role = role


@pytest.mark.parametrize("role", ["faculty", "admin"])
def test_require_faculty_or_admin_allows(role):
    assert require_faculty_or_admin(user=_FakeUser(role)).role == role


@pytest.mark.parametrize("role", ["mentor", "incharge", "intern"])
def test_require_faculty_or_admin_denies(role):
    with pytest.raises(HTTPException) as exc:
        require_faculty_or_admin(user=_FakeUser(role))
    assert exc.value.status_code == 403


@pytest.mark.parametrize("role", ["incharge", "admin"])
def test_require_incharge_or_admin_allows(role):
    assert require_incharge_or_admin(user=_FakeUser(role)).role == role


@pytest.mark.parametrize("role", ["mentor", "faculty", "intern"])
def test_require_incharge_or_admin_denies(role):
    with pytest.raises(HTTPException) as exc:
        require_incharge_or_admin(user=_FakeUser(role))
    assert exc.value.status_code == 403


@pytest.mark.parametrize("role", ["mentor", "faculty", "incharge", "admin"])
def test_require_review_access_allows(role):
    assert require_review_access(user=_FakeUser(role)).role == role


def test_require_review_access_denies_intern():
    with pytest.raises(HTTPException) as exc:
        require_review_access(user=_FakeUser("intern"))
    assert exc.value.status_code == 403