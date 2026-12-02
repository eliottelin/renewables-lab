# Phase 1 data archive

The December 2, 2026 local snapshot preserves both `data/raw/` and `data/processed/` in full. It includes original acquisition records, CAISO and NOAA data, external benchmark files, processed tables, frozen experiments and saved live runs. The backup was compared file-by-file against the working cache. All 14,627 files matched, totaling 4,029,798,582 source bytes. Known source gaps and archived-vintage limitations still apply.

| File | Purpose |
|---|---|
| `data/archives/phase1-2026-12-02.tar` | Full local archive, approximately 3.8 GiB |
| `data/archives/phase1-2026-12-02.tar.sha256` | SHA-256 checksum for verifying a copy |

Archive SHA-256: `2d1e19d66ab68ace3e33acb8bb701bf77ca561f764c0ac548183f27219e5b3fe`

The archive and working cache are both local and ignored by Git. For a backup independent of this disk, copy both files to a separate backup destination. A new source download can have revised data and publication timestamps, so use the archive for exact replay.

## Restore on another machine

Copy both archive files to `data/archives/` in a fresh checkout. Leave space for both the archive and the extracted dataset. From the checkout root:

```sh
(cd data/archives && shasum -a 256 -c phase1-2026-12-02.tar.sha256)
tar -xf data/archives/phase1-2026-12-02.tar
```

Extract only after the checksum reports `OK`. Use a fresh checkout because extraction can replace files with matching paths. Run the [offline rebuild and validation](M4_DELIVERABLES.md) with the restored cache. The repo also carries the M4 evidence snapshot for a quick briefing demo before data restoration.
