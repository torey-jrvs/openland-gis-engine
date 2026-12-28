# How the code is laid out

The repo still has the original rooms:

- `brain/` will hold the LangGraph planner later.
- `hands/` will hold QGIS / GDAL / PDAL connectors later.
- `face/` will hold the Gradio screen later.
- `data/` holds the inventory workbook and the Phase 1 task schema.
- `evals/` is reserved for later tests on real Landgazzer jobs.
- `docs/` holds notes.

The first working analytics live in a new Python package:

```
src/gis_engine/
  cli.py              command line
  pipeline.py         one-folder run
  detect.py           guess sensor type
  schema.py           common metadata record
  readers/            LiDAR, photos, thermal, multispectral, rasters
  qa/ingest.py        AI-01
  analytics/          one module per family of tasks
  synthetic.py        tiny demo files
```

To add a new analytic:

1. Write a function that returns `AnalyticResult`.
2. Register the task ID in `analytics/registry.py`.
3. Call it from `pipeline.py`.
4. Add a test that uses synthetic data from `synthetic.py`.
5. Update `docs/ai-tasks.md`.

Keep reports honest: compute a number or say it was not computed.
