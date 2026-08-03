"""Run end-to-end assistant workflow smoke checks against a local backend.

This script exercises the real HTTP/API path:

1. creates a small smoke-test company, project, owner, and site engineer
2. sends site messages through the generic WhatsApp-style webhook
3. confirms each assistant prompt with "Yes"
4. verifies that progress, manpower, material, and stock records were saved

It intentionally uses public backend routes instead of direct database writes.
Run it only against local/development environments because it creates test data.

Usage from the repository root:

    python scripts/run_assistant_workflow_smoke.py
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from uuid import uuid4


DEFAULT_API_BASE = "http://localhost:8000"
DEFAULT_PLATFORM_TOKEN = "local-dev-platform-admin-token"
DEFAULT_PASSWORD = "Demo12345!"
DEFAULT_PROVIDER_ACCOUNT_ID = "workflow-smoke-test"
DEFAULT_TELEGRAM_PROVIDER_ACCOUNT_ID = "local-telegram-bot"


@dataclass(frozen=True)
class SmokeContext:
    company: dict[str, Any]
    project: dict[str, Any]
    owner: dict[str, Any]
    site_engineer: dict[str, Any]
    owner_token: str


class ApiClient:
    def __init__(self, api_base: str, platform_token: str) -> None:
        self.api_base = api_base.rstrip("/")
        self.platform_token = platform_token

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
        use_platform_token: bool = True,
    ) -> Any:
        return self._request(
            "POST",
            path,
            payload,
            bearer_token=bearer_token,
            use_platform_token=use_platform_token,
        )

    def patch(
        self,
        path: str,
        payload: dict[str, Any],
        *,
        bearer_token: str | None = None,
        use_platform_token: bool = True,
    ) -> Any:
        return self._request(
            "PATCH",
            path,
            payload,
            bearer_token=bearer_token,
            use_platform_token=use_platform_token,
        )

    def delete(
        self,
        path: str,
        *,
        bearer_token: str | None = None,
        use_platform_token: bool = True,
    ) -> Any:
        return self._request(
            "DELETE",
            path,
            bearer_token=bearer_token,
            use_platform_token=use_platform_token,
        )

    def _request(
        self,
        method: str,
        path: str,
        payload: dict[str, Any] | None = None,
        *,
        bearer_token: str | None = None,
        use_platform_token: bool = True,
    ) -> Any:
        url = f"{self.api_base}{path}"
        body = json.dumps(payload).encode("utf-8") if payload is not None else None
        headers = {"Content-Type": "application/json"}
        if bearer_token:
            headers["Authorization"] = f"Bearer {bearer_token}"
        elif use_platform_token:
            headers["X-Platform-Admin-Token"] = self.platform_token

        request = Request(url, data=body, method=method, headers=headers)
        try:
            with urlopen(request, timeout=30) as response:
                content = response.read().decode("utf-8")
                return json.loads(content) if content else None
        except HTTPError as exc:
            detail = exc.read().decode("utf-8")
            raise RuntimeError(f"{method} {url} failed: {exc.code} {detail}") from exc
        except URLError as exc:
            raise RuntimeError(f"Could not reach {url}. Is the local backend running?") from exc


def main() -> int:
    parser = argparse.ArgumentParser(description="Run assistant workflow smoke checks.")
    parser.add_argument("--api-base", default=os.getenv("COGNOS_API_BASE", DEFAULT_API_BASE))
    parser.add_argument(
        "--token",
        default=os.getenv("PLATFORM_ADMIN_TOKEN", DEFAULT_PLATFORM_TOKEN),
        help="Platform admin token for local setup APIs.",
    )
    parser.add_argument(
        "--provider-account-id",
        default=os.getenv("COGNOS_SMOKE_PROVIDER_ACCOUNT_ID", DEFAULT_PROVIDER_ACCOUNT_ID),
    )
    args = parser.parse_args()

    client = ApiClient(args.api_base, args.token)
    print(f"Running assistant workflow smoke test against {args.api_base}...")
    assert_backend_is_healthy(client)

    context = create_smoke_context(client)
    print(f"Company: {context.company['name']} ({context.company['id']})")
    print(f"Project: {context.project['name']} ({context.project['code']})")
    print(f"Site user: {context.site_engineer['name']} ({context.site_engineer['phone']})")

    run_progress_workflow(client, context, args.provider_account_id)
    run_manpower_workflow(client, context, args.provider_account_id)
    run_material_workflows(client, context, args.provider_account_id)
    run_telegram_media_voice_workflows(client, context)
    run_admin_cleanup_workflows(client, context)

    print("\nAssistant workflow smoke: all checks passed")
    print("Open the dashboard and select the smoke-test company if you want to inspect the records.")
    return 0


def assert_backend_is_healthy(client: ApiClient) -> None:
    health = client.get("/health")
    if health.get("status") != "healthy":
        raise AssertionError(f"Backend is not healthy: {health}")


def create_smoke_context(client: ApiClient) -> SmokeContext:
    suffix = uuid4().hex[:8]
    phone_suffix = str(int(suffix, 16))[-6:].zfill(6)
    today = date.today()
    company = client.post(
        "/companies",
        {
            "name": f"Cognos Assistant Smoke {suffix}",
            "status": "active",
            "ai_key_mode": "platform_managed",
            "ai_subscription_enabled": True,
        },
    )
    owner = client.post(
        f"/companies/{company['id']}/users",
        {
            "name": "Smoke Owner",
            "phone": f"+918800{phone_suffix}",
            "email": f"smoke-owner-{suffix}@example.com",
            "password": DEFAULT_PASSWORD,
            "role": "owner",
        },
    )
    site_engineer = client.post(
        f"/companies/{company['id']}/users",
        {
            "name": "Smoke Site Engineer",
            "phone": f"+918801{phone_suffix}",
            "email": f"smoke-engineer-{suffix}@example.com",
            "password": DEFAULT_PASSWORD,
            "role": "site_engineer",
        },
    )
    project = client.post(
        f"/companies/{company['id']}/projects",
        {
            "name": "Smoke Tower Project",
            "code": f"SMK-{suffix.upper()}",
            "location": "Pune",
            "status": "active",
            "start_date": (today - timedelta(days=7)).isoformat(),
            "end_date": (today + timedelta(days=90)).isoformat(),
            "timezone": "Asia/Kolkata",
        },
    )
    for user, role, progress, manpower, materials in [
        (owner, "owner", True, True, True),
        (site_engineer, "site_engineer", True, True, True),
    ]:
        client.post(
            f"/companies/{company['id']}/projects/{project['id']}/users",
            {
                "user_id": user["id"],
                "role_on_project": role,
                "can_enter_progress": progress,
                "can_enter_manpower": manpower,
                "can_enter_materials": materials,
                "can_view_dashboard": True,
            },
        )

    owner_login = client.post(
        "/auth/login",
        {
            "identifier": owner["email"],
            "password": DEFAULT_PASSWORD,
        },
        use_platform_token=False,
    )

    return SmokeContext(
        company=company,
        project=project,
        owner=owner,
        site_engineer=site_engineer,
        owner_token=owner_login["access_token"],
    )


def run_progress_workflow(
    client: ApiClient,
    context: SmokeContext,
    provider_account_id: str,
) -> None:
    message = "3 footings casting done at Tower A size 2x2x.5"
    accepted = send_webhook_message(client, context, provider_account_id, message)
    assert_equal(accepted["processing_status"], "awaiting_confirmation", "progress prompt status")

    confirmed = send_webhook_message(client, context, provider_account_id, "Yes")
    assert_equal(confirmed["processing_status"], "saved_progress", "progress save status")

    entries = client.get(
        reporting_path(context, "progress-entries"),
        bearer_token=context.owner_token,
        query={"limit": 50},
    )
    entry = find_entry(entries, "original_text", message)
    assert_equal(entry["activity_name"], "footing casting", "progress activity")
    assert_decimal(entry["quantity"], 3, "progress count")
    assert_equal(entry["unit_symbol"], "nos", "progress unit")
    assert_decimal(entry["calculated_quantity"], 6, "progress calculated concrete volume")
    assert_equal(entry["calculated_unit_symbol"], "cum", "progress calculated unit")
    print("[PASS] Progress workflow saved footing count and calculated 6 cum")


def run_manpower_workflow(
    client: ApiClient,
    context: SmokeContext,
    provider_account_id: str,
) -> None:
    message = "15 masons and 8 helpers at Tower B today"
    accepted = send_webhook_message(client, context, provider_account_id, message)
    assert_equal(accepted["processing_status"], "awaiting_confirmation", "manpower prompt status")

    confirmed = send_webhook_message(client, context, provider_account_id, "Yes")
    assert_equal(confirmed["processing_status"], "saved_manpower", "manpower save status")

    entries = client.get(
        reporting_path(context, "manpower-entries"),
        bearer_token=context.owner_token,
        query={"limit": 50},
    )
    mason = find_entry(entries, "trade_name", "mason")
    helper = find_entry(entries, "trade_name", "helper")
    assert_equal(mason["worker_count"], 15, "mason count")
    assert_equal(helper["worker_count"], 8, "helper count")
    print("[PASS] Manpower workflow saved mason/helper counts")


def run_material_workflows(
    client: ApiClient,
    context: SmokeContext,
    provider_account_id: str,
) -> None:
    received_message = "Received 50 bags cement from Ultratech"
    accepted = send_webhook_message(client, context, provider_account_id, received_message)
    assert_equal(accepted["processing_status"], "awaiting_confirmation", "material received prompt")
    confirmed = send_webhook_message(client, context, provider_account_id, "Yes")
    assert_equal(confirmed["processing_status"], "saved_material_received", "material received save")

    issued_message = "Issued 20 bags cement for Tower A blockwork"
    accepted = send_webhook_message(client, context, provider_account_id, issued_message)
    assert_equal(accepted["processing_status"], "awaiting_confirmation", "material issued prompt")
    confirmed = send_webhook_message(client, context, provider_account_id, "Yes")
    assert_equal(confirmed["processing_status"], "saved_material_issued", "material issued save")

    transactions = client.get(
        reporting_path(context, "material-transactions"),
        bearer_token=context.owner_token,
        query={"limit": 50},
    )
    received = find_entry(transactions, "original_text", received_message)
    issued = find_entry(transactions, "original_text", issued_message)
    assert_equal(received["transaction_type"], "received", "received transaction type")
    assert_decimal(received["quantity"], 50, "received quantity")
    assert_equal(issued["transaction_type"], "issued", "issued transaction type")
    assert_decimal(issued["quantity"], 20, "issued quantity")

    stock_rows = client.get(
        reporting_path(context, "material-stock-balances"),
        bearer_token=context.owner_token,
        query={"limit": 50},
    )
    cement_stock = find_entry(stock_rows, "material_name", "cement")
    assert_decimal(cement_stock["total_received"], 50, "stock total received")
    assert_decimal(cement_stock["total_issued"], 20, "stock total issued")
    assert_decimal(cement_stock["current_balance"], 30, "stock current balance")
    print("[PASS] Material workflows saved received/issued transactions and 30 bags stock")


def run_telegram_media_voice_workflows(client: ApiClient, context: SmokeContext) -> None:
    telegram_user_id = str(770000000 + int(uuid4().hex[:6], 16) % 999999)
    telegram_chat_id = telegram_user_id
    client.post(
        f"/companies/{context.company['id']}/messaging-identities",
        {
            "user_id": context.site_engineer["id"],
            "provider_name": "telegram",
            "provider_user_id": telegram_user_id,
            "provider_chat_id": telegram_chat_id,
            "display_name": "Smoke Telegram Site Engineer",
            "status": "active",
        },
        bearer_token=context.owner_token,
        use_platform_token=False,
    )

    image_message_id = str(uuid4())
    image_result = send_telegram_update(
        client,
        {
            "update_id": int(uuid4().hex[:8], 16),
            "message": {
                "message_id": image_message_id,
                "from": {
                    "id": telegram_user_id,
                    "first_name": "Smoke",
                    "last_name": "Engineer",
                },
                "chat": {"id": telegram_chat_id, "type": "private"},
                "photo": [
                    {
                        "file_id": f"smoke-photo-small-{uuid4()}",
                        "width": 320,
                        "height": 240,
                        "file_size": 1024,
                    },
                    {
                        "file_id": f"smoke-photo-large-{uuid4()}",
                        "width": 1280,
                        "height": 960,
                        "file_size": 4096,
                    },
                ],
                "caption": "Concrete pour proof photo",
            },
        },
    )
    assert_equal(image_result["processing_status"], "media_stored", "Telegram image proof status")

    media_files = client.get(
        reporting_path(context, "media-files"),
        bearer_token=context.owner_token,
        query={"limit": 50},
    )
    proof = find_entry(media_files, "caption", "Concrete pour proof photo")
    assert_equal(proof["media_type"], "image", "Telegram proof media type")
    print("[PASS] Telegram image proof was saved to project media")

    transcript = "Received 5 bags cement from Telegram voice"
    voice_result = send_telegram_update(
        client,
        {
            "update_id": int(uuid4().hex[:8], 16),
            "message": {
                "message_id": str(uuid4()),
                "from": {"id": telegram_user_id, "first_name": "Smoke"},
                "chat": {"id": telegram_chat_id, "type": "private"},
                "voice": {
                    "file_id": f"smoke-voice-{uuid4()}",
                    "duration": 4,
                    "mime_type": "audio/ogg",
                    "transcript": transcript,
                },
            },
        },
    )
    assert_equal(
        voice_result["processing_status"],
        "awaiting_confirmation",
        "Telegram voice transcript prompt status",
    )

    confirmed = send_telegram_update(
        client,
        {
            "update_id": int(uuid4().hex[:8], 16),
            "message": {
                "message_id": str(uuid4()),
                "from": {"id": telegram_user_id, "first_name": "Smoke"},
                "chat": {"id": telegram_chat_id, "type": "private"},
                "text": "Yes",
            },
        },
    )
    assert_equal(
        confirmed["processing_status"],
        "saved_material_received",
        "Telegram voice transcript save status",
    )

    voice_notes = client.get(
        f"/companies/{context.company['id']}/whatsapp/voice-notes",
        bearer_token=context.owner_token,
    )
    voice_note = find_entry(voice_notes, "transcript_text", transcript)
    assert_equal(voice_note["transcription_status"], "transcribed", "Telegram voice transcript audit")
    print("[PASS] Telegram voice transcript entered the assistant workflow and was saved")


def run_admin_cleanup_workflows(client: ApiClient, context: SmokeContext) -> None:
    suffix = uuid4().hex[:8]
    temporary_user = client.post(
        f"/companies/{context.company['id']}/users",
        {
            "name": "Temporary Smoke Supervisor",
            "phone": f"+918802{str(int(suffix, 16))[-6:].zfill(6)}",
            "email": f"temporary-supervisor-{suffix}@example.com",
            "password": DEFAULT_PASSWORD,
            "role": "supervisor",
        },
        bearer_token=context.owner_token,
        use_platform_token=False,
    )
    assignment = client.post(
        f"/companies/{context.company['id']}/projects/{context.project['id']}/users",
        {
            "user_id": temporary_user["id"],
            "role_on_project": "supervisor",
            "can_enter_progress": True,
            "can_enter_manpower": False,
            "can_enter_materials": False,
            "can_view_dashboard": False,
        },
        bearer_token=context.owner_token,
        use_platform_token=False,
    )
    removed_assignment = client.delete(
        f"/companies/{context.company['id']}/projects/{context.project['id']}/users/{assignment['id']}",
        bearer_token=context.owner_token,
        use_platform_token=False,
    )
    assert_equal(removed_assignment["id"], assignment["id"], "removed assignment ID")

    deactivated_user = client.patch(
        f"/companies/{context.company['id']}/users/{temporary_user['id']}",
        {"is_active": False},
        bearer_token=context.owner_token,
        use_platform_token=False,
    )
    assert_equal(deactivated_user["is_active"], False, "deactivated user status")
    reactivated_user = client.patch(
        f"/companies/{context.company['id']}/users/{temporary_user['id']}",
        {"is_active": True},
        bearer_token=context.owner_token,
        use_platform_token=False,
    )
    assert_equal(reactivated_user["is_active"], True, "reactivated user status")
    print("[PASS] Admin cleanup workflow can remove assignments and toggle user status")


def send_webhook_message(
    client: ApiClient,
    context: SmokeContext,
    provider_account_id: str,
    message_text: str,
) -> dict[str, Any]:
    message_id = f"workflow-smoke-{uuid4()}"
    return client.post(
        "/webhooks/whatsapp/generic",
        {
            "message_id": message_id,
            "phone": context.site_engineer["phone"],
            "message_text": message_text,
            "provider_account_id": provider_account_id,
        },
        use_platform_token=False,
    )


def send_telegram_update(client: ApiClient, payload: dict[str, Any]) -> dict[str, Any]:
    return client.post(
        f"/webhooks/telegram/{DEFAULT_TELEGRAM_PROVIDER_ACCOUNT_ID}",
        payload,
        use_platform_token=False,
    )


def reporting_path(context: SmokeContext, section: str) -> str:
    return (
        f"/companies/{context.company['id']}/projects/"
        f"{context.project['id']}/reporting/{section}"
    )


def find_entry(entries: list[dict[str, Any]], field: str, expected_value: Any) -> dict[str, Any]:
    for entry in entries:
        if entry.get(field) == expected_value:
            return entry
    raise AssertionError(f"Could not find entry where {field} == {expected_value!r}: {entries}")


def clean_query(query: dict[str, Any] | None) -> dict[str, Any]:
    return {key: value for key, value in (query or {}).items() if value is not None}


def assert_equal(actual: Any, expected: Any, label: str) -> None:
    if actual != expected:
        raise AssertionError(f"{label}: expected {expected!r}, got {actual!r}")


def assert_decimal(actual: Any, expected: float, label: str) -> None:
    if actual is None or abs(float(actual) - expected) > 0.0001:
        raise AssertionError(f"{label}: expected {expected!r}, got {actual!r}")


if __name__ == "__main__":
    raise SystemExit(main())
