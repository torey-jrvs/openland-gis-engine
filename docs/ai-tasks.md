# AI Task map

This page maps the 25 aerial-survey engineering AI tasks to code in this repo.

Status meanings:

- **implemented**: a working first version runs on real or synthetic inputs and writes files.
- **implemented-basic**: the core math runs, but a harder piece (fragmentation, BIM solids, SCADA fusion) is still missing.
- **stub**: the task is registered, tested, and returns a clear “not yet” result with the inputs it will need.

The engine never invents accuracy numbers. If checkpoints or calibration data are missing, the report says so.

| Task ID | Priority | Status | Code |
| --- | --- | --- | --- |
| AI-01 | 1 - Wedge Now | implemented | `src/gis_engine/qa/ingest.py`, readers in `src/gis_engine/readers/` |
| AI-02 | 1 - Wedge Now | implemented | `src/gis_engine/analytics/checkpoint.py` |
| AI-03 | 1 - Wedge Now | implemented | `src/gis_engine/analytics/ground.py` |
| AI-04 | 1 - Wedge Now | implemented | `src/gis_engine/analytics/stockpile.py` |
| AI-05 | 1 - Wedge Now | implemented | `src/gis_engine/analytics/landfill.py` (`run_airspace`) |
| AI-06 | 1 - Wedge Now | implemented | `src/gis_engine/analytics/landfill.py` (`run_cover_thickness`) |
| AI-07 | 1 - Wedge Now | implemented | `src/gis_engine/analytics/landfill.py` (`run_change_detection`) and `terrain.py` |
| AI-08 | 1 - Wedge Now | implemented | `src/gis_engine/analytics/thermal_analytics.py` |
| AI-09 | 1 - Wedge Now | implemented | `src/gis_engine/analytics/haul_road.py` (needs a centerline GeoJSON) |
| AI-10 | 1 - Wedge Now | implemented-basic | `src/gis_engine/analytics/quarry.py` (`run_blast_bench`); steep-face screen only |
| AI-11 | 1 - Wedge Now | implemented | `src/gis_engine/analytics/quarry.py` (`run_reconciliation`) |
| AI-12 | 1 - Wedge Now | implemented | `src/gis_engine/analytics/hydrology.py` |
| AI-13 | 1 - Wedge Now | implemented | `src/gis_engine/analytics/wind.py` |
| AI-14 | 2 - Next | implemented-basic | `src/gis_engine/analytics/later.py` (`run_breaklines`); contour samples only |
| AI-15 | 2 - Next | implemented-basic | `src/gis_engine/analytics/landfill.py` (`run_cut_fill_task`) |
| AI-16 | 2 - Next | implemented-basic | `src/gis_engine/analytics/thermal_analytics.py` (same hotspot screen as AI-08) |
| AI-17 | 2 - Next | stub | `src/gis_engine/analytics/later.py` (`run_crack_stub`) |
| AI-18 | 2 - Next | stub | `src/gis_engine/analytics/later.py` (`run_powerline_stub`) |
| AI-19 | 2 - Next | implemented-basic | `src/gis_engine/analytics/later.py` (`run_lab_edd`); preserves non-detects |
| AI-20 | 2 - Next | stub | `src/gis_engine/analytics/later.py` (`run_permit_stub`) |
| AI-21 | 2 - Next | implemented | `src/gis_engine/analytics/indices.py` |
| AI-22 | 3 - Later | stub | `src/gis_engine/analytics/later.py` (`run_scada_stub`) |
| AI-23 | 3 - Later | stub | `src/gis_engine/analytics/later.py` (`run_energy_stub`) |
| AI-24 | 3 - Later | stub | `src/gis_engine/analytics/later.py` (`run_subsurface_stub`) |
| AI-25 | 1 - Wedge Now | implemented | `src/gis_engine/analytics/brief.py` |

## What “fully” means in this first version

Wedge tasks compute the engineering quantity named in the inventory: ingest flags, checkpoint RMSE, ground vs non-ground, stockpile volume, remaining airspace, cover thickness, cut/fill, slope, thermal hotspots, haul-road grade, drainage paths, wind attribution, and a plain-English brief.

They do **not** yet include trained vision models, HYSPLIT, PDAL SMRF, or a stamped ASPRS certificate. Each result lists its assumptions.

## How to see the live list

```bash
gis-engine tasks
```
