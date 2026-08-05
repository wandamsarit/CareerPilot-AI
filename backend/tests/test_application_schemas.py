from datetime import date

import pytest
from pydantic import ValidationError

from app.domain.schemas import ApplicationCreate, ApplicationStatusUpdate
from app.infrastructure.google_sheets import GoogleSheetsService


def valid_application(**overrides):
    data = {
        "application_date": date(2026, 8, 5),
        "job_title": "Backend Engineer",
        "company": "Example Co",
        "match_score": 8.4,
        "match_score_100": 84,
        "status": "applied",
    }
    data.update(overrides)
    return ApplicationCreate(**data)


def test_application_requires_date_title_and_company():
    with pytest.raises(ValidationError):
        ApplicationCreate(job_title="", company="", status="applied")


@pytest.mark.parametrize("score", [0.9, 10.1])
def test_display_score_must_be_between_one_and_ten(score):
    with pytest.raises(ValidationError):
        valid_application(match_score=score)


@pytest.mark.parametrize("score", [-1, 101])
def test_internal_score_must_be_between_zero_and_one_hundred(score):
    with pytest.raises(ValidationError):
        valid_application(match_score_100=score)


def test_application_defaults_to_applied():
    application = valid_application()
    assert application.status == "applied"


def test_rejects_unknown_status():
    with pytest.raises(ValidationError):
        ApplicationStatusUpdate(status="maybe")


def test_all_tracker_statuses_are_accepted():
    statuses = (
        "saved", "preparing", "applied", "recruiter_contact", "phone_screen",
        "technical_interview", "home_assignment", "final_interview", "offer",
        "rejected", "withdrawn", "closed",
    )
    assert [ApplicationStatusUpdate(status=value).status for value in statuses] == list(statuses)


def test_google_sheet_id_is_parsed_from_shared_link():
    assert GoogleSheetsService.spreadsheet_id(
        "https://docs.google.com/spreadsheets/d/abc_123-XYZ/edit#gid=0"
    ) == "abc_123-XYZ"


def test_invalid_google_sheet_link_is_rejected():
    with pytest.raises(ValueError, match="valid Google Sheets link"):
        GoogleSheetsService.spreadsheet_id("https://example.com/not-a-sheet")
