"""Check whether a company/project is ready for a pilot.

This script uses the same HTTP APIs as the dashboard. It does not read the
database directly.

Example:

    python scripts/check_pilot_readiness.py \
      --company-id <company-id> \
      --project-id <project-id> \
      --login-identifier owner@example.com \
      --password Demo12345!

Exit code:

- 0 when there are no blocking failures
- 1 when one or more blocking failures are found

Warnings are shown but do not fail the script unless a stricter flag is used.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from dataclasses import dataclass
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


DEFAULT_API_BASE = "http://localhost:8000"
ADMIN_ROLES = {"owner", "admin", "company_admin"}
FIELD_ROLES = {"project_manager", "site_engineer", "supervisor", "storekeeper"}


@dataclass
class CheckResult:
    status: str
    title: str
    detail: str


class ApiClient:
    def __init__(self, api_base: str) -> None:
        self.api_base = api_base.rstrip("/")

    def get(
        self,
        path: str,
        *,
        bearer_token: str | None = None,
        query: dict[str, Any] | None = None,
    ) -> Any:
        suffix = f"?{urlencode(clean_query(query))}" if query else ""
        return self._request("GET", f"{path}{suffix}", bearer_token=bearer_token)

    def post(
        self,
        path: str,
        payload: dict[str, Any],
        *,
        bearer_token: str | None = None,
    ) -> Any:
        return self._request("POST", path, payload, bearer_token=bearer_token)

    def _request(
        self,
        method: str,
        path: str,
        payload: dict[str, Any] | None = None,
        *,
        bearer_token: str | None = None,
    ) -> Any:
        url = f"{self.api_base}{path}"
        body = json.dumps(payload).encode("utf-8") if payload is not None else None
        headers = {"Content-Type": "application/json"}
        if bearer_token:
            headers["Authorization"] = f"Bearer {bearer_token}"

        request = Request(url, data=body, method=method, headers=headers)
        try:
            with urlopen(request, timeout=30) as response:
                content = response.read().decode("utf-8")
                return json.loads(content) if content else None
        except HTTPError as exc:
            detail = exc.read().decode("utf-8")
            raise RuntimeError(f"{method} {url} failed: {exc.code} {detail}") from exc
        except URLError as exc:
            raise RuntimeError(f"Could not reach {url}. Is the backend running?") from exc


def main() -> int:
    parser = argparse.ArgumentParser(description="Check Cognos AI pilot readiness.")
    parser.add_argument("--api-base", default=os.getenv("COGNOS_API_BASE", DEFAULT_API_BASE))
    parser.add_argument("--company-id", required=True)
    parser.add_argument("--project-id", required=True)
    parser.add_argument("--login-identifier", required=True, help="Owner/admin email or phone.")
    parser.add_argument("--password", required=True)
    parser.add_argument(
        "--require-provider",
        action="store_true",
        help="Fail if no active messaging provider account is configured.",
    )
    parser.add_argument(
        "--require-knowledgebase",
        action="store_true",
        help="Fail if key knowledgebase sections are empty instead of only warning.",
    )
    args = parser.parse_args()

    client = ApiClient(args.api_base)
    results: list[CheckResult] = []

    try:
        health = client.get("/health")
        add_result(
            results,
            "pass" if health.get("status") == "healthy" else "fail",
            "Backend health",
            f"Backend returned status: {health.get('status')}",
        )

        login = client.post(
            "/auth/login",
            {"identifier": args.login_identifier, "password": args.password},
        )
        token = login["access_token"]
        user = login["user"]
        add_result(
            results,
            "pass" if user["company_id"] == args.company_id else "fail",
            "Admin login",
            f"Signed in as {user['name']} ({user['role']}).",
        )

        company = client.get(f"/companies/{args.company_id}", bearer_token=token)
        add_result(
            results,
            "pass" if company.get("status") == "active" else "fail",
            "Company status",
            f"{company.get('name')} is {company.get('status')}.",
        )

        projects = client.get(f"/companies/{args.company_id}/projects", bearer_token=token)
        project = find_by_id(projects, args.project_id)
        add_result(
            results,
            "pass" if project else "fail",
            "Project exists",
            project_detail(project),
        )

        users = client.get(f"/companies/{args.company_id}/users", bearer_token=token)
        active_users = [candidate for candidate in users if candidate.get("is_active")]
        admin_users = [candidate for candidate in active_users if candidate.get("role") in ADMIN_ROLES]
        field_users = [candidate for candidate in active_users if candidate.get("role") in FIELD_ROLES]
        add_result(
            results,
            "pass" if admin_users else "fail",
            "Admin user",
            f"{len(admin_users)} active owner/admin user(s).",
        )
        add_result(
            results,
            "pass" if field_users else "warn",
            "Field users",
            f"{len(field_users)} active field user(s).",
        )

        assignments = client.get(
            f"/companies/{args.company_id}/projects/{args.project_id}/users",
            bearer_token=token,
        )
        add_assignment_checks(results, assignments, active_users)

        provider_accounts = client.get(
            f"/companies/{args.company_id}/whatsapp/provider-accounts",
            bearer_token=token,
        )
        add_provider_checks(results, provider_accounts, args.require_provider)

        telegram_identities = client.get(
            f"/companies/{args.company_id}/messaging-identities",
            bearer_token=token,
            query={"provider_name": "telegram"},
        )
        add_telegram_checks(results, provider_accounts, telegram_identities)

        add_knowledgebase_checks(
            results,
            client,
            token,
            args.company_id,
            args.project_id,
            strict=args.require_knowledgebase,
        )
        add_daily_summary_checks(results, client, token, args.company_id, args.project_id)

    except Exception as exc:  # noqa: BLE001 - one clear readiness report is better than a traceback.
        add_result(results, "fail", "Readiness check crashed", str(exc))

    print_results(results)
    failed = [result for result in results if result.status == "fail"]
    if failed:
        print(f"\nPilot readiness: {len(failed)} blocking issue(s) found")
        return 1
    print("\nPilot readiness: no blocking issues found")
    return 0


def add_assignment_checks(
    results: list[CheckResult],
    assignments: list[dict[str, Any]],
    active_users: list[dict[str, Any]],
) -> None:
    active_user_ids = {user["id"] for user in active_users}
    active_assignments = [
        assignment for assignment in assignments if assignment.get("user_id") in active_user_ids
    ]
    add_result(
        results,
        "pass" if active_assignments else "fail",
        "Project assignments",
        f"{len(active_assignments)} active assigned user(s).",
    )
    permission_checks = [
        ("Progress entry permission", "can_enter_progress"),
        ("Manpower entry permission", "can_enter_manpower"),
        ("Material entry permission", "can_enter_materials"),
        ("Dashboard view permission", "can_view_dashboard"),
    ]
    for title, field in permission_checks:
        count = sum(1 for assignment in active_assignments if assignment.get(field))
        add_result(
            results,
            "pass" if count else "fail",
            title,
            f"{count} assigned user(s) have {field}.",
        )


def add_provider_checks(
    results: list[CheckResult],
    provider_accounts: list[dict[str, Any]],
    require_provider: bool,
) -> None:
    active_accounts = [account for account in provider_accounts if account.get("status") == "active"]
    providers = ", ".join(sorted({account.get("provider_name", "-") for account in active_accounts}))
    add_result(
        results,
        "pass" if active_accounts else "fail" if require_provider else "warn",
        "Messaging provider account",
        (
            f"{len(active_accounts)} active provider account(s): {providers or 'none'}."
            " Generic/Telegram is acceptable for testing; WhatsApp/Meta is needed for production pilot."
        ),
    )


def add_telegram_checks(
    results: list[CheckResult],
    provider_accounts: list[dict[str, Any]],
    telegram_identities: list[dict[str, Any]],
) -> None:
    has_telegram_provider = any(
        account.get("provider_name") == "telegram" and account.get("status") == "active"
        for account in provider_accounts
    )
    if not has_telegram_provider:
        return
    active_mappings = [
        identity for identity in telegram_identities if identity.get("status") == "active"
    ]
    add_result(
        results,
        "pass" if active_mappings else "warn",
        "Telegram user mappings",
        f"{len(active_mappings)} active Telegram mapping(s).",
    )


def add_knowledgebase_checks(
    results: list[CheckResult],
    client: ApiClient,
    token: str,
    company_id: str,
    project_id: str,
    *,
    strict: bool,
) -> None:
    checks = [
        ("Units", f"/companies/{company_id}/units"),
        ("Activities", f"/companies/{company_id}/activities"),
        ("Areas/sub-areas", f"/companies/{company_id}/projects/{project_id}/locations"),
        ("BOQ/materials", f"/companies/{company_id}/projects/{project_id}/boq-items"),
        ("Schedule", f"/companies/{company_id}/projects/{project_id}/schedule-items"),
    ]
    for title, path in checks:
        rows = client.get(path, bearer_token=token)
        add_result(
            results,
            "pass" if rows else "fail" if strict else "warn",
            f"Knowledgebase: {title}",
            f"{len(rows)} row(s) found.",
        )


def add_daily_summary_checks(
    results: list[CheckResult],
    client: ApiClient,
    token: str,
    company_id: str,
    project_id: str,
) -> None:
    settings = client.get(
        f"/companies/{company_id}/projects/{project_id}/daily-summary/settings",
        bearer_token=token,
    )
    preview = client.get(
        f"/companies/{company_id}/projects/{project_id}/daily-summary/preview",
        bearer_token=token,
    )
    add_result(
        results,
        "pass" if settings.get("enabled") else "warn",
        "Daily summary settings",
        (
            f"Enabled={settings.get('enabled')}, time={settings.get('send_time_local')}, "
            f"timezone={settings.get('timezone')}."
        ),
    )
    add_result(
        results,
        "pass" if preview.get("recipient_count", 0) > 0 else "warn",
        "Daily summary recipients",
        f"{preview.get('recipient_count', 0)} recipient(s) found.",
    )


def find_by_id(rows: list[dict[str, Any]], row_id: str) -> dict[str, Any] | None:
    return next((row for row in rows if row.get("id") == row_id), None)


def project_detail(project: dict[str, Any] | None) -> str:
    if not project:
        return "Project was not found for this company."
    return (
        f"{project.get('name')} ({project.get('code') or 'no code'}) is "
        f"{project.get('status')} in timezone {project.get('timezone')}."
    )


def clean_query(query: dict[str, Any] | None) -> dict[str, Any]:
    return {key: value for key, value in (query or {}).items() if value is not None}


def add_result(results: list[CheckResult], status: str, title: str, detail: str) -> None:
    results.append(CheckResult(status=status, title=title, detail=detail))


def print_results(results: list[CheckResult]) -> None:
    for result in results:
        label = {"pass": "PASS", "warn": "WARN", "fail": "FAIL"}[result.status]
        print(f"[{label}] {result.title}: {result.detail}")


if __name__ == "__main__":
    raise SystemExit(main())
