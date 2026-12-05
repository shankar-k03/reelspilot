"""Check Instagram access-token validity and expiry without exposing credentials."""

import os
import sys
import time
import logging
import requests

API_VERSION = os.getenv("INSTAGRAM_API_VERSION", "v27.0")
BASE_URL = f"https://graph.facebook.com/{API_VERSION}"
WARNING_DAYS = 14
TIMEOUT = 30


def evaluate_token_expiry(debug_data, now=None):
    """Validate Meta debug data and return expiry information."""
    if not isinstance(debug_data, dict) or debug_data.get("is_valid") is not True:
        raise RuntimeError("Meta reports that the Instagram access token is invalid.")

    now = int(time.time() if now is None else now)
    result = {
        "expires_in_days": None,
        "data_access_expires_in_days": None,
        "warnings": [],
    }

    for field, output_key, label in (
        ("expires_at", "expires_in_days", "Access token"),
        ("data_access_expires_at", "data_access_expires_in_days", "Data access"),
    ):
        raw_value = debug_data.get(field)
        try:
            timestamp = int(raw_value or 0)
        except (TypeError, ValueError):
            timestamp = 0

        # Meta uses zero when it does not provide an expiry timestamp.
        if timestamp <= 0:
            continue

        days_left = int((timestamp - now) // 86400)
        result[output_key] = days_left
        if days_left < 0:
            raise RuntimeError(f"{label} has expired.")
        if days_left <= WARNING_DAYS:
            result["warnings"].append(
                f"{label} expires in {days_left} day(s). Renew/update the GitHub secret before expiry."
            )

    return result


def _get_json(url, params, action):
    response = requests.get(url, params=params, timeout=TIMEOUT)
    try:
        payload = response.json()
    except ValueError as error:
        raise RuntimeError(f"{action} returned a non-JSON response (HTTP {response.status_code}).") from error

    if not response.ok:
        error = payload.get("error", {}).get("message", "Unknown Meta API error")
        raise RuntimeError(f"{action} failed (HTTP {response.status_code}): {error}")
    return payload


def check_instagram_token():
    token = os.getenv("INSTAGRAM_ACCESS_TOKEN", "").strip()
    user_id = os.getenv("INSTAGRAM_USER_ID", "").strip()
    app_id = os.getenv("INSTAGRAM_APP_ID", "").strip()
    app_secret = os.getenv("INSTAGRAM_APP_SECRET", "").strip()

    missing = [
        name for name, value in (
            ("INSTAGRAM_ACCESS_TOKEN", token),
            ("INSTAGRAM_USER_ID", user_id),
            ("INSTAGRAM_APP_ID", app_id),
            ("INSTAGRAM_APP_SECRET", app_secret),
        ) if not value
    ]
    if missing:
        raise RuntimeError("Missing required GitHub Actions secrets: " + ", ".join(missing))

    # Meta's debugger requires an app access token from the same app as the
    # inspected token. Some Meta app configurations can reject this request
    # even while the publishing token remains usable. Do not block scheduled
    # publishing solely because expiry metadata is unavailable.
    expiry = None
    try:
        debug_payload = _get_json(
            f"{BASE_URL}/debug_token",
            {
                "input_token": token,
                "access_token": f"{app_id}|{app_secret}",
            },
            "Meta token inspection",
        )
        debug_data = debug_payload.get("data")
        if not isinstance(debug_data, dict):
            raise RuntimeError("Meta token inspection did not return token details.")

        returned_app_id = debug_data.get("app_id")
        if returned_app_id and str(returned_app_id) != app_id:
            raise RuntimeError("The Instagram token belongs to a different Meta app than INSTAGRAM_APP_ID.")

        expiry = evaluate_token_expiry(debug_data)
    except Exception as debug_error:
        print(
            "::warning title=Instagram expiry unavailable::Meta token debugger could not inspect expiry metadata. "
            "The workflow will verify the Instagram account directly and continue if the token is accepted. "
            f"Debugger detail: {debug_error}"
        )

    # Verify the token can still access the configured Instagram account.
    account = _get_json(
        f"{BASE_URL}/{user_id}",
        {"fields": "id,username", "access_token": token},
        "Instagram account verification",
    )
    if str(account.get("id", "")) != user_id:
        raise RuntimeError("Meta returned an Instagram account ID that does not match INSTAGRAM_USER_ID.")

    print("SUCCESS: Instagram token is valid and the configured account is accessible.")
    print("Instagram account ID:", user_id)
    print("Instagram username:", account.get("username", "Not returned"))

    if expiry is None:
        print("Access-token expiry: unavailable; direct account verification succeeded.")
    else:
        if expiry["expires_in_days"] is None:
            print("Access-token expiry: Meta did not provide an expiry timestamp.")
        else:
            print("Access-token expiry in days:", expiry["expires_in_days"])

        if expiry["data_access_expires_in_days"] is not None:
            print("Data-access expiry in days:", expiry["data_access_expires_in_days"])

        for warning in expiry["warnings"]:
            print(f"::warning title=Instagram token renewal needed::{warning}")

        if not expiry["warnings"]:
            print("Token expiry check: no renewal warning is currently required.")

    return expiry


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    try:
        check_instagram_token()
    except Exception as error:
        print(f"::error title=Instagram token check failed::{error}")
        sys.exit(1)
