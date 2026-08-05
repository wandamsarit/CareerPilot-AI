from __future__ import annotations

import asyncio
import json
import re
from pathlib import Path
from urllib.parse import quote

import httpx
from google.auth.transport.requests import Request
from google.oauth2 import service_account

from app.config import get_settings
from app.domain.schemas import ApplicationCreate

HEADERS = [
    "Application Date", "Job Title", "Company", "Location", "Job URL",
    "Match Score (1-10)", "Match Score (0-100)", "Notes", "Status",
    "Resume Version ID", "Source", "Next Follow-up Date", "Recruiter / Contact",
    "Interview Date", "Result", "Published Date", "First Seen Date",
]


class GoogleSheetsService:
    def __init__(self):
        self.settings = get_settings()

    @staticmethod
    def spreadsheet_id(url: str) -> str:
        match = re.search(r"/spreadsheets/d/([a-zA-Z0-9_-]+)", url)
        if not match:
            raise ValueError("Enter a valid Google Sheets link.")
        return match.group(1)

    def _credentials_info(self) -> dict:
        raw = self.settings.google_sheets_credentials_json.strip()
        if not raw:
            raise ValueError("Google Sheets is not configured. Add GOOGLE_SHEETS_CREDENTIALS_JSON to .env.")
        if raw.startswith("{"):
            return json.loads(raw)
        path = Path(raw)
        if not path.exists():
            raise ValueError("The configured Google service-account credentials file was not found.")
        return json.loads(path.read_text(encoding="utf-8"))

    async def append(self, sheet_url: str, application: ApplicationCreate, tab_name: str = "Applications") -> str:
        spreadsheet_id = self.spreadsheet_id(sheet_url)
        info = self._credentials_info()
        credentials = service_account.Credentials.from_service_account_info(
            info, scopes=["https://www.googleapis.com/auth/spreadsheets"]
        )
        await asyncio.to_thread(credentials.refresh, Request())
        headers = {"Authorization": f"Bearer {credentials.token}", "Content-Type": "application/json"}
        base = f"https://sheets.googleapis.com/v4/spreadsheets/{spreadsheet_id}/values"
        tab = quote(tab_name, safe="")
        row = [[
            application.application_date.isoformat(), application.job_title, application.company,
            application.location or "", application.job_url or "", application.match_score or "",
            application.match_score_100 or "", application.notes or "", application.status,
            str(application.resume_version_id or ""), application.source or "",
            application.next_follow_up_date.isoformat() if application.next_follow_up_date else "",
            application.recruiter_contact or "",
            application.interview_date.isoformat() if application.interview_date else "",
            application.result or "",
            application.published_date.isoformat() if application.published_date else "",
            application.first_seen_date.isoformat() if application.first_seen_date else "",
        ]]
        async with httpx.AsyncClient(timeout=20) as client:
            check = await client.get(f"{base}/{tab}!A1:Q1", headers=headers)
            if check.status_code == 403:
                email = info.get("client_email", "the configured service account")
                raise ValueError(f"Share this Google Sheet with {email} as an Editor, then try again.")
            if check.status_code == 400 and "Unable to parse range" in check.text:
                raise ValueError(f"The sheet needs a tab named '{tab_name}'.")
            check.raise_for_status()
            if not check.json().get("values"):
                write_headers = await client.put(
                    f"{base}/{tab}!A1:Q1?valueInputOption=RAW", headers=headers,
                    json={"values": [HEADERS]},
                )
                write_headers.raise_for_status()
            response = await client.post(
                f"{base}/{tab}!A:Q:append?valueInputOption=USER_ENTERED&insertDataOption=INSERT_ROWS",
                headers=headers, json={"values": row},
            )
            if response.status_code == 403:
                email = info.get("client_email", "the configured service account")
                raise ValueError(f"Share this Google Sheet with {email} as an Editor, then try again.")
            response.raise_for_status()
        return spreadsheet_id
