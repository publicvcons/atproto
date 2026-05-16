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
- `bot/`: scheduled worker that posts new vcons to Bluesky as @publicvcons.org with a permalink to publicvcons.org

The Bluesky bot is the short term publishing path. The custom lexicon plus PDS is the long term path.

## License

Apache 2.0.
