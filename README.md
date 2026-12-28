# GIS AI Engine

Owner: Torey Thompson, Landgazzer (landgazzer.com). Started December 18, 2026.

## North star

From the master roadmap:

> Goal: AI engine that operates inside existing GIS platforms (doesn't replace them), trained on real engineering corrections, sellable.

In plain words: the engine works inside GIS programs that engineers already use, learns from the fixes engineers make to its work, and is built to be sold.

## Three rooms

- **Brain:** the thinking part, written in Python with LangGraph, which remembers what happened earlier in a task.
- **Hands:** the part that operates real GIS programs (QGIS, GDAL and PDAL) through MCP servers, which are connectors that let the AI use a program's tools.
- **Face:** the screen people use, a Gradio app on Hugging Face Spaces that opens from one web address.

The first working analytics package lives in `src/gis_engine/`. Brain, Hands, and Face can call it later.

## Roadmap

- **Phase 0 (this week):** repo skeleton, LangSmith account and key, and a Gradio hello-world Space with `mcp_server=True`.
- **Phase 1 (through January 31):** task schema with 2 examples and 15 verified sources. A research agent collects sources daily at 02:00 UTC through the GIS Research Runner bot. Torey reviews 10 samples each week.
- **Phase 2 (February):** a pipeline that measures how much earth moved between two dates, using a GDAL/rasterio MCP server, a LangGraph graph, 3 real Landgazzer datasets and an evaluation setup.
- **Phase 3 (March to April):** save engineer corrections as pairs of preferred and rejected answers, fine-tune with LoRA (a small add-on that teaches a model new habits), and add a QGIS MCP server as a second platform.
- **Phase 4 (May to June):** logins for multiple users, pricing, case studies and an acquisition pitch.
- **Phase 5 (second half of 2027):** branch into CAD and scan-to-BIM, environmental and mechanical work.

## Folders

| Folder | Contents |
| --- | --- |
| `brain/` | The LangGraph thinking part. |
| `hands/` | MCP servers for QGIS, GDAL and PDAL. |
| `face/` | The Gradio screen on Hugging Face Spaces. |
| `src/gis_engine/` | First analytics package: metadata readers, QA, volumes, and the CLI. |
| `data/` | Inventory workbook, `task_schema.json`, and `research_sources.md`. |
| `tests/` | Automated tests that build tiny synthetic survey files. |
| `evals/` | Later tests on real Landgazzer jobs. |
| `docs/` | Notes, setup, task map, and dependency licenses. |

## What the analytics package does today

1. Reads LiDAR (LAS/LAZ/COPC, E57), photogrammetry rasters and drone photos, thermal rasters, and multispectral stacks.
2. Normalizes metadata into one schema and flags missing CRS, vertical datum, US survey feet vs international feet, NoData, and time-zone problems.
3. Runs the wedge analytics: checkpoint RMSE, ground classification, stockpile volume, airspace, cover thickness, cut/fill, slope, thermal hotspots, drainage, and a plain-English brief.
4. Writes GeoTIFF, GeoJSON, CSV, JSON, and Markdown outputs.

Task-by-task status is in `docs/ai-tasks.md`.

## How to run this in Cursor

Beginner Mac steps are in `docs/how-to-run-in-cursor.md`. Short version:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
pytest
gis-engine demo --out outputs/demo
```

Then open `outputs/demo/results/report.md`.

On a real folder:

```bash
gis-engine inspect path/to/file.las
gis-engine analyze path/to/survey-folder --out outputs/job1 --checkpoints checkpoints.csv --compare later_dsm.tif
```

The engine does not invent accuracy statistics. If checkpoints are missing, the report says accuracy was not certified.

## Status

Phase 0 skeleton plus the first working analytics package. The GitHub copy is private.
