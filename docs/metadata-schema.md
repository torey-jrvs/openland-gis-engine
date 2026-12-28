# Common metadata schema

Every reader fills the same record, `SensorMetadata` in `src/gis_engine/schema.py`. Analytics and QA read that record. They do not each invent their own tag names.

## Fields that matter on every file

| Field | Plain-English meaning |
| --- | --- |
| `sensor_family` | lidar, photogrammetry, thermal, or multispectral |
| `product_type` | point_cloud, dsm, dtm, orthomosaic, raw_image, thermal, multispectral, … |
| `platform_make` / `sensor_model` | Who made the drone or camera |
| `crs_epsg` / `crs_wkt` | Map coordinate system |
| `horizontal_unit_code` | `m`, `ftUS` (US survey foot), `ft` (international foot), or `deg` |
| `vertical_crs_name` / `height_type` | Sea-level (orthometric), GPS globe (ellipsoidal), or unknown |
| `geoid_model` | GEOID18, GEOID12B, and so on, when tagged |
| `timestamp_utc` | Capture time in UTC when the source made that possible |
| `accuracy` | Only numbers that came from the file or from a checkpoint test |
| `missing_fields` / `warnings` | What the engine refused to guess |

## Sensor extras

- **LiDAR:** point count, LAS version, point format, classification counts, scanner / software strings.
- **Photos:** GPS, RTK flag, gimbal angles, focal length, sensor size, GSD estimate.
- **Thermal:** emissivity, units, whether pixels are already temperatures.
- **Multispectral:** band names, irradiance, whether reflectance calibration is confirmed.

## Flags the ingest check looks for

- Missing CRS
- US survey feet mixed with international feet
- Metres mixed with feet
- Missing vertical datum
- Ellipsoid height mixed with sea-level height
- Two different geoid models
- Undeclared NoData
- Timestamps with no time zone
- RTK Float / Single / failed

Southern California note from the inventory: ellipsoid height and sea-level height differ by about 30–35 metres. Mixing US survey feet and international feet can shift State Plane coordinates by several feet.
