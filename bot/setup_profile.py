#!/usr/bin/env python3
"""One-time(ish) setup of the @publicvcons.org Bluesky profile.

Writes the app.bsky.actor.profile record (rkey "self") on the
self-hosted PDS: display name, description, and optionally an
avatar/banner image. Idempotent and non-destructive — it reads the
existing profile first and only replaces the fields you pass, so
re-running with just a new description keeps the avatar.

Credentials come from the same env as the publisher:
  BLUESKY_HANDLE, BLUESKY_APP_PASSWORD,
  BLUESKY_PDS_URL (optional, default https://pds.publicvcons.org)

  setup_profile.py --dry-run
  setup_profile.py            # apply brand defaults
  setup_profile.py --avatar logo.png --description "..."
"""
import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

DEFAULT_NAME = "PublicVCons"
DEFAULT_DESC = (
    "US federal government conversations as verifiable IETF vCons: "
    "transcripts, neutral local-LLM analysis, lawful-basis + SCITT "
    "lifecycle receipts. Public-domain transparency archive. "
    "https://publicvcons.org"
)


def now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--display-name", default=DEFAULT_NAME)
    ap.add_argument("--description", default=DEFAULT_DESC)
    ap.add_argument("--avatar", help="path to an image (png/jpg)")
    ap.add_argument("--banner", help="path to an image (png/jpg)")
    ap.add_argument("--pds-url",
                    default=os.environ.get("BLUESKY_PDS_URL",
                                           "https://pds.publicvcons.org"))
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    if len(a.description) > 256:
        print(f"description is {len(a.description)} chars (max 256)")
        return 1

    handle = os.environ.get("BLUESKY_HANDLE")
    app_pw = os.environ.get("BLUESKY_APP_PASSWORD")
    if not a.dry_run and not (handle and app_pw):
        print("set BLUESKY_HANDLE and BLUESKY_APP_PASSWORD (or --dry-run)")
        return 1

    record = {
        "$type": "app.bsky.actor.profile",
        "displayName": a.display_name,
        "description": a.description,
        "createdAt": now(),
    }

    if a.dry_run:
        if a.avatar:
            record["avatar"] = f"<blob: {a.avatar}>"
        if a.banner:
            record["banner"] = f"<blob: {a.banner}>"
        print(json.dumps(record, indent=2))
        print("\n(dry-run — nothing written)")
        return 0

    from atproto import Client
    from atproto.exceptions import AtProtocolError

    client = Client(base_url=a.pds_url)
    did = client.login(handle, app_pw).did

    # Preserve existing avatar/banner + original createdAt unless new
    # images are supplied; profile is replace-in-place at rkey "self".
    existing = None
    try:
        existing = client.com.atproto.repo.get_record({
            "repo": did,
            "collection": "app.bsky.actor.profile",
            "rkey": "self",
        }).value
    except AtProtocolError:
        existing = None

    if existing is not None:
        prev = existing if isinstance(existing, dict) else existing.__dict__
        if prev.get("created_at") or prev.get("createdAt"):
            record["createdAt"] = prev.get("created_at") \
                or prev.get("createdAt")
        for k_in, k_out in (("avatar", "avatar"), ("banner", "banner")):
            v = prev.get(k_in)
            if v is not None:
                record[k_out] = v

    def put_blob(path: str):
        data = Path(path).read_bytes()
        return client.upload_blob(data).blob

    if a.avatar:
        record["avatar"] = put_blob(a.avatar)
    if a.banner:
        record["banner"] = put_blob(a.banner)

    from atproto import models
    client.com.atproto.repo.put_record(
        models.ComAtprotoRepoPutRecord.Data(
            repo=did,
            collection="app.bsky.actor.profile",
            rkey="self",
            record=record,
            validate_=False,
        ))
    print(f"profile updated for @{handle}: "
          f"name={a.display_name!r} "
          f"desc={len(a.description)} chars "
          f"avatar={'yes' if record.get('avatar') else 'no'} "
          f"banner={'yes' if record.get('banner') else 'no'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
