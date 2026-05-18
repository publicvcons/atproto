# publicvcons/atproto

ATPROTO lexicon, PDS configuration, and Bluesky bot for PublicVCons.

Part of the PublicVCons project.

## What is here

- `lexicons/`: JSON lexicon records under the `org.publicvcons` NSID
  - `org.publicvcons.record`: the canonical vcon record
  - `org.publicvcons.summary`: short Bluesky friendly summary linking to the full record
  - `org.publicvcons.lifecycle`: a SCITT statement reference
  - `org.publicvcons.party`: a participant record
- `pds/`: configuration for the bluesky-social/pds Docker image deployed at pds.publicvcons.org
- `bot/publisher.py`: builds the four custom-lexicon records + one
  `app.bsky.feed.post` per vCon from the corpus, validates them against
  `lexicons/`, and either dry-runs to `bot/out/<uuid>/` (default,
  offline) or — when `BLUESKY_HANDLE` + `BLUESKY_APP_PASSWORD` are set
  — posts as `@publicvcons.org` via the atproto SDK. Idempotent (a
  state file records published uuids → daily-cron friendly, §7).
- `bot/test_publisher.py`: builds + lexicon-validates every corpus
  vCon's records.

Lexicons are under `lexicons/org/publicvcons/`. The lifecycle record
carries the SCITT receipt anchor (Merkle root, leaf index, issuer +
service keys) so an AT client can cross-verify against the
transparency log.

The Bluesky bot is the short-term publishing path; the custom lexicon
plus a PDS is the long-term path.

### Status

Lexicons + publisher complete and exercised offline (dry-run + test,
both corpus vCons valid). **Live posting is not done**: needs the
DNS-verified `@publicvcons.org` handle, app credentials, and
`pds.publicvcons.org` — cloud steps the offline mini cannot do (§8).
`bot/out/` is generated and gitignored.

## License

Apache 2.0.
