# How to run this in Cursor (Mac, beginner)

These steps assume you have a Mac and have never run a Python GIS project.

## 1. Install Cursor and open the repo

1. Install Cursor from [https://cursor.com](https://cursor.com).
2. Open Cursor.
3. Choose **File → Open Folder** and pick the `gis-ai-engine` folder.
4. Keep the GitHub repo private. Do not publish it.

## 2. Install Apple command-line tools and Homebrew

Open the Terminal app, or Cursor’s terminal (**Terminal → New Terminal**), and run:

```bash
xcode-select --install
```

If Homebrew is not installed:

```bash
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
```

Then install Python and optional GIS helpers:

```bash
brew install python exiftool
```

ExifTool is optional. The engine still reads DJI / MicaSense tags without it.

## 3. Create a virtual environment

In the repo folder:

```bash
cd /path/to/gis-ai-engine
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -e ".[dev]"
```

The `(.venv)` prefix in the terminal means the environment is on.

## 4. Run the tests

```bash
pytest
```

You should see the tests pass. The tests build tiny fake LiDAR, DSM, thermal, and multispectral files. They do not need client data.

## 5. Run the demo

```bash
gis-engine demo --out outputs/demo
```

Open:

- `outputs/demo/results/report.md` for the plain-English report
- `outputs/demo/results/brief.md` for the AI-25 brief
- `outputs/demo/results/stockpile_volumes.csv` for pile volumes

## 6. Run it on a real folder

```bash
gis-engine inspect /path/to/one/file.las
gis-engine analyze /path/to/survey-folder --out outputs/job1 \
  --compare /path/to/later_dsm.tif \
  --checkpoints /path/to/checkpoints.csv
```

Useful extra files:

- `--final-grade` permitted landfill surface
- `--tickets` scale-house CSV with a `tons` column
- `--wells` gas well CSV with `o2` and `temp_f`
- `--centerline` haul-road GeoJSON
- `--weather` CSV with `wind_dir_deg`
- `--base-elevation` known pad height under a stockpile
- `--density` tonnes per cubic metre, only if you actually measured it

## 7. If something fails

- `gis-engine: command not found`: activate the venv again with `source .venv/bin/activate`.
- Rasterio / GDAL install errors: `pip install --upgrade rasterio` inside the venv. The Mac wheels usually include GDAL.
- A report says accuracy was skipped: add independent checkpoints. The engine will not invent RMSE.
- A volume looks wrong: check CRS units, vertical datum, and whether the stockpile base is flat.

## 8. Where to edit next

- New analytic: `src/gis_engine/analytics/`
- Task list: `docs/ai-tasks.md`
