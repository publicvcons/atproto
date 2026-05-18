#!/usr/bin/env python3
"""PublicVCons ATPROTO publisher / Bluesky bot.

For each vCon in the corpus, build the custom-lexicon records
(org.publicvcons.record / .summary / .lifecycle / .party) and one
app.bsky.feed.post linking to the canonical page, validate them against
the lexicons in ../lexicons, and either:

  dry-run (default, offline): write the records under bot/out/<uuid>/
  live   (BLUESKY_HANDLE + BLUESKY_APP_PASSWORD set): create them via
         the atproto SDK against the self-hosted PDS
         (BLUESKY_PDS_URL, default https://pds.publicvcons.org) as
         @publicvcons.org

Idempotent: published vCon uuids are recorded in the state file on a
live run so the daily job (§7 "scheduled job" cadence) only publishes
what is new. The record-building and validation are fully exercised
offline by the dry-run; live posting additionally needs the
DNS-verified @publicvcons.org handle + an app password.

  publisher.py --corpus ../vcons --site https://publicvcons.org
  publisher.py --corpus ../vcons --only <uuid> --dry-run
"""
import argparse
import hashlib
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
LEXDIR = HERE.parent / "lexicons" / "org" / "publicvcons"
STATE = Path(os.environ.get(
    "PVCONS_ATPROTO_STATE",
    "/Volumes/publicvcons/state/atproto_posted.json"))


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def load_lexicon(nsid: str) -> dict:
    return json.loads((LEXDIR / f"{nsid}.json").read_text())


def validate(nsid: str, rec: dict) -> list:
    """Minimal structural check against the lexicon's record schema."""
    lex = load_lexicon(nsid)
    schema = lex["defs"]["main"]["record"]
    errs = []
    for r in schema.get("required", []):
        if r not in rec or rec[r] in (None, ""):
            errs.append(f"{nsid}: missing required '{r}'")
    for k, v in rec.items():
        if k == "$type":
            continue
        spec = schema["properties"].get(k)
        if not spec:
            errs.append(f"{nsid}: unknown field '{k}'")
            continue
        if spec.get("type") == "integer" and not isinstance(v, int):
            errs.append(f"{nsid}.{k}: expected integer")
        if spec.get("type") == "boolean" and not isinstance(v, bool):
            errs.append(f"{nsid}.{k}: expected boolean")
        if spec.get("enum") and v not in spec["enum"]:
            errs.append(f"{nsid}.{k}: {v!r} not in enum")
    return errs


def now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def build_records(vdir: Path, corpus: Path, site: str) -> dict:
    v = json.loads((vdir / "vcon.json").read_text())
    uuid = v["uuid"]
    rel = vdir.relative_to(corpus).as_posix()
    source = rel.split("/")[3] if len(rel.split("/")) >= 5 else "?"
    permalink = f"{site.rstrip('/')}/?vcon={rel}"
    lb = next((a["body"] for a in v.get("attachments", [])
               if a.get("purpose") == "lawful_basis"), {})
    tr = next((a for a in v.get("analysis", [])
               if a.get("type") == "transcript"), {})
    sm = next((a for a in v.get("analysis", [])
               if a.get("type") == "summary"), {})
    smb = sm.get("body", {})
    scitt = vdir / "scitt"
    receipts = sorted(scitt.glob("*.scitt-receipt.json"))

    record = {
        "$type": "org.publicvcons.record",
        "vconUuid": uuid,
        "subject": v.get("subject", "")[:256],
        "createdAt": v.get("created_at", now()),
        "indexedAt": now(),
        "source": source,
        "corpusPath": rel,
        "permalink": permalink,
        "vconSha256": sha256_file(vdir / "vcon.json"),
        "lawfulBasis": lb.get("lawful_basis"),
        "parties": len(v.get("parties", [])),
        "segments": len(tr.get("body", {}).get("segments", [])),
        "hasScittReceipts": bool(receipts),
    }
    strongref = {"uri": f"at://publicvcons.org/org.publicvcons.record/"
                        f"{uuid}", "cid": "<set-by-pds-on-create>"}
    summary = {
        "$type": "org.publicvcons.summary",
        "vconUuid": uuid,
        "subject": record["subject"],
        "neutral": (smb.get("neutral_editorial_summary", "")
                    or smb.get("summary", ""))[:500],
        "topics": smb.get("topics", [])[:12],
        "permalink": permalink,
        "record": strongref,
        "createdAt": now(),
    }
    lifecycle = []
    for i, rc in enumerate(receipts, 1):
        rcj = json.loads(rc.read_text())
        body = rcj.get("receipt", {})
        stmt_p = (rc.parent / rc.name.replace(
            ".scitt-receipt.json", ".scitt.json"))
        stmt = json.loads(stmt_p.read_text())
        lifecycle.append({
            "$type": "org.publicvcons.lifecycle",
            "vconUuid": uuid,
            "stage": body.get("stage"),
            "seq": i,
            "vconSha256": stmt["payload"].get("vcon_sha256"),
            "lawfulBasisSha256":
                stmt["payload"].get("lawful_basis_sha256"),
            "registry": stmt["payload"].get(
                "registry", "https://scitt.publicvcons.org"),
            "receiptRoot": body.get("root"),
            "receiptLeafIndex": body.get("leaf_index"),
            "issuerKid": stmt["protected"]["kid"],
            "serviceKid": rcj.get("service_kid"),
            "record": strongref,
            "createdAt": now(),
        })
    parties = []
    for i, p in enumerate(v.get("parties", [])):
        meta = p.get("meta", {})
        parties.append({
            "$type": "org.publicvcons.party",
            "vconUuid": uuid,
            "index": i,
            "name": p.get("name", f"Party {i}"),
            "role": p.get("role", ""),
            "identified": bool(meta.get("identified", False)),
            "diarizationLabel": meta.get("diarization_label", ""),
            "record": strongref,
            "createdAt": now(),
        })
    post_text = (f"{record['subject']}\n\n"
                 f"{summary['neutral'][:220]}\n\n{permalink}")
    tb = post_text.encode("utf-8")
    ub = permalink.encode("utf-8")
    ustart = tb.rfind(ub)
    post = {
        "$type": "app.bsky.feed.post",
        "text": post_text,
        "createdAt": now(),
        "facets": [{
            "index": {"byteStart": ustart, "byteEnd": ustart + len(ub)},
            "features": [{"$type": "app.bsky.richtext.facet#link",
                          "uri": permalink}],
        }],
        "langs": ["en"],
    }
    return {"record": record, "summary": summary,
            "lifecycle": lifecycle, "parties": parties, "post": post}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--corpus", required=True)
    ap.add_argument("--site", default="https://publicvcons.org")
    ap.add_argument("--only", help="single vcon uuid")
    ap.add_argument("--out", default=str(HERE / "out"))
    ap.add_argument("--dry-run", action="store_true",
                    help="force dry-run even if credentials are set")
    a = ap.parse_args()
    corpus = Path(a.corpus).resolve()

    posted = (json.loads(STATE.read_text())
              if STATE.is_file() else {"uuids": []})
    live = bool(not a.dry_run and os.environ.get("BLUESKY_HANDLE")
                and os.environ.get("BLUESKY_APP_PASSWORD"))
    client = did = None
    if live:
        client, did = _login()

    total_errs, n = [], 0
    for vp in sorted(corpus.rglob("vcon.json")):
        vdir = vp.parent
        uuid = json.loads(vp.read_text())["uuid"]
        if a.only and uuid != a.only:
            continue
        if uuid in posted["uuids"]:
            print(f"skip {uuid} (already published)")
            continue
        recs = build_records(vdir, corpus, a.site)
        errs = (validate("record", recs["record"])
                + validate("summary", recs["summary"]))
        for lc in recs["lifecycle"]:
            errs += validate("lifecycle", lc)
        for pty in recs["parties"]:
            errs += validate("party", pty)
        if errs:
            total_errs += errs
            print(f"INVALID {uuid}:\n  " + "\n  ".join(errs))
            continue

        if live:
            _publish_live(client, did, recs)  # cloud path
        else:
            od = Path(a.out) / uuid
            od.mkdir(parents=True, exist_ok=True)
            for name in ("record", "summary", "post"):
                (od / f"{name}.json").write_text(
                    json.dumps(recs[name], indent=2))
            (od / "lifecycle.json").write_text(
                json.dumps(recs["lifecycle"], indent=2))
            (od / "parties.json").write_text(
                json.dumps(recs["parties"], indent=2))
            print(f"dry-run wrote {od}  "
                  f"({len(recs['lifecycle'])} lifecycle, "
                  f"{len(recs['parties'])} parties)")
        posted["uuids"].append(uuid)
        n += 1

    if total_errs:
        print(f"\n{len(total_errs)} lexicon validation error(s)")
        return 1
    if n and live:
        STATE.parent.mkdir(parents=True, exist_ok=True)
        STATE.write_text(json.dumps(posted, indent=2))
    print(f"\n{'published' if live else 'dry-ran'} {n} vcon(s)"
          + ("" if live else "  (no DNS/creds — records emitted only)"))
    return 0


def _login():
    """Log into the self-hosted PDS as @publicvcons.org. Lazily imported
    so the SDK is not a hard dep for the offline dry-run."""
    from atproto import Client
    base = os.environ.get("BLUESKY_PDS_URL", "https://pds.publicvcons.org")
    client = Client(base_url=base)
    prof = client.login(os.environ["BLUESKY_HANDLE"],
                         os.environ["BLUESKY_APP_PASSWORD"])
    return client, prof.did


def _publish_live(client, did, recs):
    """Create the four org.publicvcons.* records + the feed post in the
    account repo. validate_=False because those custom lexicons are not
    published to the PDS. The record's real (uri, cid) becomes the
    strongref the dependent records point at."""
    from atproto import models

    def create(collection, record, rkey=None):
        return client.com.atproto.repo.create_record(
            models.ComAtprotoRepoCreateRecord.Data(
                repo=did, collection=collection, rkey=rkey,
                record=record, validate_=False))

    uuid = recs["record"]["vconUuid"]
    r = create("org.publicvcons.record", recs["record"], rkey=uuid)
    sref = {"uri": r.uri, "cid": r.cid}

    recs["summary"]["record"] = sref
    create("org.publicvcons.summary", recs["summary"], rkey=uuid)
    for lc in recs["lifecycle"]:
        lc["record"] = sref
        create("org.publicvcons.lifecycle", lc,
               rkey=f'{uuid}-{lc["seq"]}')
    for p in recs["parties"]:
        p["record"] = sref
        create("org.publicvcons.party", p,
               rkey=f'{uuid}-{p["index"]}')
    create("app.bsky.feed.post", recs["post"])   # PDS assigns the rkey


if __name__ == "__main__":
    raise SystemExit(main())
