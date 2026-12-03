# Phase 1 data archive

The December 2, 2026 local snapshot preserves both `data/raw/` and `data/processed/` in full. It includes original acquisition records, CAISO and NOAA data, external benchmark files, processed tables, frozen experiments and saved live runs. The backup was compared file-by-file against the working cache. All 14,627 files matched, totaling 4,029,798,582 source bytes. Known source gaps and archived-vintage limitations still apply.

| File | Purpose |
|---|---|
| `data/archives/phase1-2026-12-02.tar` | Full local archive, approximately 3.8 GiB |
| `data/archives/phase1-2026-12-02.tar.sha256` | SHA-256 checksum for verifying a copy |

Archive SHA-256: `2d1e19d66ab68ace3e33acb8bb701bf77ca561f764c0ac548183f27219e5b3fe`

On December 3, 2026, the historical HRRR forecast objects under `data/raw/weather/hrrr/sfc/` moved out of the working cache. All 11,184 files from 699 issue dates matched the archive byte for byte, totaling 3,902,215,254 source bytes. The full archive and its checksum remain the restore source. The processed weather features, market tables, and live-input cache are used by the dashboard. [Dashboard data use](#what-the-dashboard-loads)

The archive and working cache are local and ignored by Git. For a backup independent of this disk, copy the archive and checksum to a separate backup destination. A new source download can have revised data and publication timestamps, so use the archive for exact replay.

## Restore raw HRRR for an offline rebuild

From the repository root, verify the archive and restore the historical weather folder when regenerating historical weather features or rerunning the frozen experiment against original source bytes.

```sh
(cd data/archives && shasum -a 256 -c phase1-2026-12-02.tar.sha256)
tar -xf data/archives/phase1-2026-12-02.tar data/raw/weather/hrrr/sfc/
```

For a single date, use its directory, for example `data/raw/weather/hrrr/sfc/20261129/`. Extraction can replace files at those exact paths. Use a fresh checkout when you need to keep a currently populated raw cache separate.

## What the dashboard loads

| Feature | Working inputs |
|---|---|
| Explore the market and Battery scenarios | Local validated hourly and summary tables. The dates reflect available cache coverage. |
| Compare forecasts, archived results, and Predict next year | Local processed histories, published weather features, or saved predictions. A new observation alone cannot supply a historical training or test window. |
| Predict tomorrow | Retains processed training history. It can request recent CAISO observations and available NOAA forecasts, and stores them in the live workspace. Solar can fall back to the past-values model when weather is unavailable. [Live forecast method](LIVE_FORECAST.md) |
| Project valuation and Forecast project years | Deterministic model inputs and the checksummed Cambium and annual-history tables bundled under `reports/`. |

## Restore on another machine

Copy both archive files to `data/archives/` in a fresh checkout. Leave space for both the archive and the extracted dataset. From the checkout root:

```sh
(cd data/archives && shasum -a 256 -c phase1-2026-12-02.tar.sha256)
tar -xf data/archives/phase1-2026-12-02.tar
```

Extract only after the checksum reports `OK`. Use a fresh checkout because extraction can replace files with matching paths. Run the [offline rebuild and validation](M4_DELIVERABLES.md) with the restored cache. The repo also carries the M4 evidence snapshot for a quick briefing demo before data restoration.
