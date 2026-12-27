"""Functional smoke test against a *running* Personal Growth OS API instance.

Why: unit tests mock the FastAPI app, so they cannot catch deployment-level
breakage (health reporting the wrong providers, a server that boots without its
DB layer and then 500s on login, static shell missing from the image).  This
script talks HTTP to a live process and checks the parts an operator or the GUI
depends on.

Usage::

    python scripts/functional_smoke.py --base-url http://127.0.0.1:8000
    python scripts/functional_smoke.py --base-url http://127.0.0.1:8000 \
        --username admin --password "$CONSOLE_PASSWORD" --start-workflow

Exit code is 0 unless a check FAILs (deployment gaps without a DB are reported
as BLOCKED, because a graph-only dev server is a valid mode — it just cannot
serve the authenticated console).

Checks
  1. /health and /api/system/health answer 200, keep the ApiResponse envelope and
     report llm_providers (incl. magpie), database (incl. app_db) and memory_store.
  2. Public endpoints: showcase list 200, unknown public id 404 (no 500).
  3. Static shell: / serves HTML (the GUI is reachable).
  4. Auth boundary: a protected route answers 401 without a token.
  5. With --username/--password: login. If the deployment has no app DB it
     answers 503 ERROR_DB_UNAVAILABLE -> the authenticated section is BLOCKED.
     Otherwise: authenticated reads must not 5xx, and with --start-workflow the
     lifecycle start -> status -> pause -> resume -> cancel -> delete is probed.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any, Literal

Status = Literal["PASS", "FAIL", "BLOCKED", "SKIP"]

DB_UNAVAILABLE_CODE = "ERROR_DB_UNAVAILABLE"


@dataclass
class Result:
    name: str
    status: Status
    detail: str = ""


@dataclass
class HttpResponse:
    status: int
    content_type: str
    payload: Any
    headers: dict[str, str] | None = None


def _call(
    base_url: str,
    method: str,
    path: str,
    *,
    payload: dict[str, Any] | None = None,
    token: str | None = None,
    timeout: float = 15.0,
    headers: dict[str, str] | None = None,
) -> HttpResponse:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    request = urllib.request.Request(base_url.rstrip("/") + path, data=data, method=method)
    request.add_header("Content-Type", "application/json")
    if token:
        request.add_header("Authorization", f"Bearer {token}")
    for key, value in (headers or {}).items():
        request.add_header(key, value)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310
            raw = response.read().decode("utf-8", "replace")
            headers = {key.lower(): value for key, value in response.headers.items()}
            content_type = response.headers.get("Content-Type", "")
            try:
                return HttpResponse(response.status, content_type, json.loads(raw), headers)
            except json.JSONDecodeError:
                # Keep HTML/JS bodies intact: the index shell can be large and
                # its asset references live past the first few hundred chars.
                return HttpResponse(response.status, content_type, raw, headers)
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", "replace")
        headers = {key.lower(): value for key, value in exc.headers.items()} if exc.headers else {}
        content_type = exc.headers.get("Content-Type", "") if exc.headers else ""
        try:
            return HttpResponse(exc.code, content_type, json.loads(raw), headers)
        except json.JSONDecodeError:
            return HttpResponse(exc.code, content_type, raw[:400], headers)
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return HttpResponse(0, "", f"unreachable: {exc}", {})


def _error_code(response: HttpResponse) -> str | None:
    if isinstance(response.payload, dict):
        error = response.payload.get("error")
        if isinstance(error, dict):
            code = error.get("code")
            return str(code) if code else None
    return None


def _call_with_retry(
    base_url: str,
    method: str,
    path: str,
    *,
    attempts: int = 2,
    timeout: float = 60.0,
    **kwargs: Any,
) -> HttpResponse:
    """Lifecycle calls can stall while the runner writes checkpoints.

    On a real Postgres deployment the status endpoint was measured at ~12.5 s
    right after a start (checkpoint read while the runner commits).  That is a
    performance question, not an endpoint failure, so a single transient network
    error is retried instead of failing the smoke run.
    """
    response = _call(base_url, method, path, timeout=timeout, **kwargs)
    for _ in range(attempts - 1):
        if response.status != 0:
            return response
        response = _call(base_url, method, path, timeout=timeout, **kwargs)
    return response


def check_health(base_url: str) -> list[Result]:
    results: list[Result] = []
    for path in ("/health", "/api/system/health"):
        response = _call(base_url, "GET", path)
        if response.status != 200:
            results.append(Result(f"health {path}", "FAIL", f"HTTP {response.status}"))
            continue
        if not isinstance(response.payload, dict) or response.payload.get("success") is not True:
            results.append(Result(f"health {path}", "FAIL", "missing ApiResponse envelope"))
            continue
        results.append(Result(f"health {path}", "PASS", ""))

    response = _call(base_url, "GET", "/api/system/health")
    data = response.payload.get("data") if isinstance(response.payload, dict) else None
    checks = data.get("checks") if isinstance(data, dict) else None
    if isinstance(checks, dict):
        llm = checks.get("llm_providers")
        providers = llm.get("providers") if isinstance(llm, dict) else None
        if not isinstance(providers, dict) or "magpie" not in providers:
            results.append(
                Result(
                    "health llm_providers",
                    "FAIL",
                    "magpie is not reported (#756 made it the only egress)",
                )
            )
        elif providers["magpie"].get("configured"):
            results.append(Result("health llm_providers", "PASS", "magpie configured"))
        else:
            results.append(
                Result("health llm_providers", "FAIL", "magpie not configured in the deployment")
            )

        database = checks.get("database")
        app_db = database.get("app_db") if isinstance(database, dict) else None
        if app_db == "ready":
            results.append(Result("health database", "PASS", "app DB ready"))
        elif app_db == "unavailable":
            results.append(
                Result(
                    "health database",
                    "PASS",
                    "app DB unavailable (graph-only mode; login answers 503)",
                )
            )
        else:
            results.append(Result("health database", "FAIL", "app_db not reported"))
    else:
        results.append(Result("health checks", "FAIL", "no checks payload"))

    return results


def check_public(base_url: str) -> list[Result]:
    results: list[Result] = []
    response = _call(base_url, "GET", "/api/public/showcase/cases")
    data = response.payload.get("data") if isinstance(response.payload, dict) else None
    if response.status == 200 and isinstance(data, dict) and "cases" in data:
        results.append(Result("public showcase", "PASS", ""))
    else:
        results.append(Result("public showcase", "FAIL", f"HTTP {response.status}"))

    missing = _call(base_url, "GET", "/api/public/showcase/cases/does-not-exist")
    if missing.status == 404:
        results.append(Result("public 404 handling", "PASS", ""))
    else:
        results.append(Result("public 404 handling", "FAIL", f"HTTP {missing.status}"))

    shell = _call(base_url, "GET", "/")
    content_type = (shell.content_type or "").lower()
    if shell.status == 200 and "text/html" in content_type:
        results.append(Result("static shell /", "PASS", ""))
    else:
        results.append(
            Result("static shell /", "FAIL", f"HTTP {shell.status} ({shell.content_type})")
        )

    unauth = _call(base_url, "GET", "/api/workflow/list")
    if unauth.status == 401:
        results.append(Result("auth boundary", "PASS", "401 without token"))
    else:
        results.append(Result("auth boundary", "FAIL", f"HTTP {unauth.status}, expected 401"))
    return results


def check_deployment_surface(base_url: str) -> list[Result]:
    """Static assets, OpenAPI, and the router-level error contract."""
    results: list[Result] = []

    spec = _call(base_url, "GET", "/openapi.json")
    if spec.status == 200 and isinstance(spec.payload, dict) and spec.payload.get("paths"):
        results.append(Result("openapi", "PASS", f"{len(spec.payload['paths'])} paths"))
    else:
        results.append(Result("openapi", "FAIL", f"HTTP {spec.status}"))

    docs = _call(base_url, "GET", "/docs")
    if docs.status == 200 and "text/html" in (docs.content_type or "").lower():
        results.append(Result("api docs", "PASS", ""))
    else:
        results.append(Result("api docs", "FAIL", f"HTTP {docs.status}"))

    index = _call(base_url, "GET", "/")
    html = index.payload if isinstance(index.payload, str) else ""
    assets = sorted(set(re.findall(r'(?:src|href)="(/assets/[^"]+)"', html)))
    missing = [asset for asset in assets if _call(base_url, "GET", asset).status != 200]
    if not assets:
        results.append(Result("static assets", "FAIL", "index references no /assets/ files"))
    elif missing:
        results.append(Result("static assets", "FAIL", f"missing: {missing[:3]}"))
    else:
        results.append(Result("static assets", "PASS", f"{len(assets)} assets"))

    unknown = _call(base_url, "GET", "/api/functional-smoke-does-not-exist")
    code = _error_code(unknown)
    if unknown.status == 404 and isinstance(unknown.payload, dict) and code:
        results.append(Result("unknown api route", "PASS", f"404 {code}"))
    else:
        results.append(
            Result(
                "unknown api route",
                "FAIL",
                f"HTTP {unknown.status}, body is not an error envelope",
            )
        )

    wrong_method = _call(base_url, "POST", "/api/system/health")
    if wrong_method.status == 405:
        results.append(Result("method not allowed", "PASS", "405"))
    else:
        results.append(Result("method not allowed", "FAIL", f"HTTP {wrong_method.status}"))

    compressed = _call(base_url, "GET", "/api/system/health", headers={"Accept-Encoding": "gzip"})
    encoding = (compressed.headers or {}).get("content-encoding", "")
    if compressed.status == 200 and encoding == "gzip":
        results.append(Result("gzip", "PASS", ""))
    else:
        results.append(Result("gzip", "FAIL", f"content-encoding={encoding or 'none'}"))

    preflight = _call(
        base_url,
        "OPTIONS",
        "/api/workflow/list",
        headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "GET"},
    )
    allow_origin = (preflight.headers or {}).get("access-control-allow-origin")
    if preflight.status == 200 and allow_origin:
        results.append(Result("cors preflight", "PASS", allow_origin))
    else:
        results.append(Result("cors preflight", "FAIL", f"HTTP {preflight.status}"))
    return results


def _ensure_account(base_url: str, token: str) -> tuple[str | None, Result]:
    """Return an owned account id, creating one only when the console has none.

    ``POST /api/workflow/start`` is account-scoped and answers 404
    ERROR_ACCOUNT_NOT_FOUND for an unknown id; a fresh console has no accounts at
    all (``GET /api/workflow/list`` even answers 400 "create an account first"),
    so the lifecycle section must provision one before testing.
    """
    listed = _call(base_url, "GET", "/api/accounts", token=token)
    data = listed.payload.get("data") if isinstance(listed.payload, dict) else None
    items = data if isinstance(data, list) else None
    if items is None and isinstance(data, dict):
        items = data.get("accounts") if isinstance(data.get("accounts"), list) else None
    if items:
        first = items[0]
        account_id = first.get("id") if isinstance(first, dict) else None
        if account_id:
            return str(account_id), Result("account", "PASS", "reused existing account")

    created = _call(
        base_url, "POST", "/api/accounts", payload={"name": "functional-smoke"}, token=token
    )
    account = created.payload.get("data") if isinstance(created.payload, dict) else None
    account_id = account.get("id") if isinstance(account, dict) else None
    if created.status < 400 and account_id:
        return str(account_id), Result("account", "PASS", f"created {account_id}")
    return None, Result(
        "account",
        "FAIL",
        f"HTTP {created.status} {_error_code(created) or ''}",
    )


def _delete_account(base_url: str, token: str, account_id: str) -> Result:
    deleted = _call(base_url, "DELETE", f"/api/accounts/{account_id}", token=token)
    if 0 < deleted.status < 400:
        return Result("account cleanup", "PASS", f"HTTP {deleted.status}")
    return Result("account cleanup", "FAIL", f"HTTP {deleted.status}")


def _authenticated_reads(base_url: str, token: str) -> list[Result]:
    results: list[Result] = []
    for path in (
        "/api/auth/me",
        "/api/workflow/list",
        "/api/accounts/active",
        "/api/system-config",
    ):
        response = _call(base_url, "GET", path, token=token)
        if response.status >= 500:
            results.append(Result(f"auth read {path}", "FAIL", f"HTTP {response.status}"))
        elif response.status in (200, 403, 404):
            results.append(Result(f"auth read {path}", "PASS", f"HTTP {response.status}"))
        else:
            results.append(Result(f"auth read {path}", "FAIL", f"HTTP {response.status}"))
    return results


def _workflow_lifecycle(base_url: str, token: str, account_id: str) -> list[Result]:
    results: list[Result] = []
    started = _call(
        base_url,
        "POST",
        "/api/workflow/start",
        payload={
            "account_id": account_id,
            "async_mode": True,
            "dry_run": True,
            "topic": "functional smoke",
            # Fresh consoles have no niche history; pass it so the start does not
            # fail D2's niche resolution for a test-only account.
            "niche": "家居",
        },
        token=token,
    )
    data = started.payload.get("data") if isinstance(started.payload, dict) else None
    thread_id = None
    if isinstance(data, dict):
        thread_id = data.get("thread_id") or data.get("id")
    if started.status in (200, 202) and thread_id:
        results.append(Result("workflow start", "PASS", f"thread {thread_id}"))
    else:
        results.append(
            Result("workflow start", "FAIL", f"HTTP {started.status} {_error_code(started) or ''}")
        )
        return results

    status = _call_with_retry(base_url, "GET", f"/api/workflow/status/{thread_id}", token=token)
    if status.status == 200:
        results.append(Result("workflow status", "PASS", ""))
    else:
        results.append(Result("workflow status", "FAIL", f"HTTP {status.status}"))

    for action in ("pause", "resume", "cancel"):
        response = _call_with_retry(
            base_url, "POST", f"/api/workflow/{action}/{thread_id}", token=token
        )
        # 404/409 means the dry-run finished before the action landed — the
        # endpoint answered, which is what this section tests.  A 0 means the
        # connection failed (e.g. the server restarted mid-run) and must fail.
        if 0 < response.status < 500:
            results.append(Result(f"workflow {action}", "PASS", f"HTTP {response.status}"))
        else:
            results.append(Result(f"workflow {action}", "FAIL", f"HTTP {response.status}"))

    deleted = _call_with_retry(base_url, "DELETE", f"/api/workflow/{thread_id}", token=token)
    if deleted.status == 400:
        # cancel() returns before the runner finishes unwinding; a just-cancelled
        # workflow refuses deletion ("Cancel it first"). One short retry avoids
        # leaving an orphan in the history.
        time.sleep(2)
        deleted = _call_with_retry(base_url, "DELETE", f"/api/workflow/{thread_id}", token=token)
    if 0 < deleted.status < 500:
        results.append(Result("workflow delete", "PASS", f"HTTP {deleted.status}"))
    else:
        results.append(Result("workflow delete", "FAIL", f"HTTP {deleted.status}"))
    return results


def check_login(
    base_url: str, *, username: str, password: str, start_workflow: bool, account_id: str
) -> list[Result]:
    response = _call(
        base_url, "POST", "/api/auth/login", payload={"username": username, "password": password}
    )
    if response.status == 200:
        data = response.payload.get("data") if isinstance(response.payload, dict) else None
        token = data.get("token") if isinstance(data, dict) else None
        if not token:
            return [Result("login", "FAIL", "200 without a token")]
        results = [Result("login", "PASS", "")]
        account_id, account_result = _ensure_account(base_url, token)
        results.append(account_result)
        results.extend(_authenticated_reads(base_url, token))
        if start_workflow and account_id:
            results.extend(_workflow_lifecycle(base_url, token, account_id))
            results.append(_delete_account(base_url, token, account_id))
        elif start_workflow:
            results.append(
                Result("workflow lifecycle", "SKIP", "no owned account to start a workflow with")
            )
        return results

    if response.status == 503 and _error_code(response) == DB_UNAVAILABLE_CODE:
        return [
            Result(
                "login",
                "BLOCKED",
                "deployment has no app DB (POSTGRES_URI unset); "
                "authenticated console needs Postgres",
            )
        ]
    return [Result("login", "FAIL", f"HTTP {response.status} {_error_code(response) or ''}")]


def run_checks(args: argparse.Namespace) -> list[Result]:
    results = check_health(args.base_url)
    results.extend(check_public(args.base_url))
    results.extend(check_deployment_surface(args.base_url))
    if args.username and args.password:
        results.extend(
            check_login(
                args.base_url,
                username=args.username,
                password=args.password,
                start_workflow=args.start_workflow,
                account_id=args.account_id,
            )
        )
    else:
        results.append(
            Result(
                "authenticated section",
                "SKIP",
                "pass --username/--password to test login and the workflow lifecycle",
            )
        )
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Functional smoke test for a running API instance")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--username", default="")
    parser.add_argument("--password", default="")
    parser.add_argument("--start-workflow", action="store_true")
    parser.add_argument("--account-id", default="functional-smoke")
    options = parser.parse_args(argv)

    results = run_checks(options)
    failed = 0
    for result in results:
        if result.status == "FAIL":
            failed += 1
        suffix = f" — {result.detail}" if result.detail else ""
        print(f"[{result.status}] {result.name}{suffix}")

    blocked = sum(1 for r in results if r.status == "BLOCKED")
    skipped = sum(1 for r in results if r.status == "SKIP")
    print(
        f"\n{len(results)} checks: "
        f"{sum(1 for r in results if r.status == 'PASS')} pass, {failed} fail, "
        f"{blocked} blocked, {skipped} skip"
    )
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
