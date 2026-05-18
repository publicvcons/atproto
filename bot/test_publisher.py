#!/usr/bin/env python3
"""Smoke test: build + lexicon-validate ATPROTO records for the corpus.

  ~/venvs/tools/bin/python seed/atproto/bot/test_publisher.py
Exits 0 if every record/summary/lifecycle/party for every corpus vCon
validates against the org.publicvcons lexicons and a post is built.
"""
import json
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from publisher import build_records, validate  # noqa: E402

CORPUS = Path(__file__).resolve().parents[2] / "vcons"


def main() -> int:
    vcons = sorted(CORPUS.rglob("vcon.json"))
    assert vcons, f"no vcons under {CORPUS}"
    total = 0
    for vp in vcons:
        recs = build_records(vp.parent, CORPUS, "https://publicvcons.org")
        errs = (validate("record", recs["record"])
                + validate("summary", recs["summary"]))
        for lc in recs["lifecycle"]:
            errs += validate("lifecycle", lc)
        for p in recs["parties"]:
            errs += validate("party", p)
        assert not errs, f"{vp}: {errs}"
        assert recs["post"]["$type"] == "app.bsky.feed.post"
        assert recs["post"]["facets"][0]["features"][0]["uri"] \
            .startswith("https://publicvcons.org/?vcon=")
        assert recs["lifecycle"], "expected lifecycle records"
        assert recs["record"]["vconSha256"], "missing vcon hash"
        total += 1
    print(f"atproto publisher: PASS ({total} vcon(s), "
          "4 record types + post, lexicon-valid)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
