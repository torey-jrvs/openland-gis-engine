# Research sources

Checked on December 18, 2026. Each URL below returned a live page when checked. GIS Stack Exchange blocks direct downloads from this computer (HTTP 403), so those question pages were confirmed through the Stack Exchange API, which returned each question, and the projection and datum question was also opened through a page fetch.

## GIS Stack Exchange top questions

Ranked by votes through the Stack Exchange API on December 18, 2026.

1. [Measuring accuracy of latitude and longitude](https://gis.stackexchange.com/questions/8650/measuring-accuracy-of-latitude-and-longitude), the highest-voted question on the site (score 618).
2. [Difference between projection and datum](https://gis.stackexchange.com/questions/664/difference-between-projection-and-datum), score 263.
3. [Adding basemaps in QGIS](https://gis.stackexchange.com/questions/20191/adding-basemaps-in-qgis), score 225. Used for the first example in `task_schema.json`.

## USGS publications and training

4. [USGS Publications Warehouse](https://pubs.usgs.gov/), the index of USGS publications.
5. [Probability and volume of potential postwildfire debris flows in the 2011 Wallow burn area, eastern Arizona](https://pubs.usgs.gov/publication/ofr20111214), USGS Open-File Report 2011–1214.
6. [Lesson 10j1 - Importing and Visualizing 3DEP Point Cloud Data with QGIS](https://www.usgs.gov/media/videos/lesson-10j1-importing-and-visualizing-3dep-point-cloud-data-qgis), USGS National Map training, marked public domain. Used for the second example in `task_schema.json`.

## QGIS documentation

7. [QGIS User Manual 3.40](https://docs.qgis.org/3.40/en/docs/user_manual/)
8. [QGIS Training Manual 3.40](https://docs.qgis.org/3.40/en/docs/training_manual/)
9. [QGIS processing framework 3.40](https://docs.qgis.org/3.40/en/docs/user_manual/processing/index.html)

## geopandas and rasterio examples on GitHub

10. [geopandas example gallery](https://github.com/geopandas/geopandas/tree/main/doc/source/gallery), notebooks such as spatial joins, overlays and clipping. geopandas is BSD-3-Clause.
11. [rasterio examples](https://github.com/rasterio/rasterio/tree/main/examples), scripts such as `reproject.py`, `polygonize.py` and `rasterize_geometry.py`.
12. [geopandas/geodatasets](https://github.com/geopandas/geodatasets), sample spatial datasets.

## NIST benchmarks and evaluations

13. [Point Cloud City Open3D ML Repository](https://www.nist.gov/services-resources/software/point-cloud-city-open3d-ml-repository), NIST's annotated 3D point cloud datasets with segmentation tooling.
14. [Cross-Dataset Semantic Segmentation Performance Analysis: Unifying NIST Point Cloud City Datasets for 3D Deep Learning](https://www.nist.gov/publications/cross-dataset-semantic-segmentation-performance-analysis-unifying-nist-point-cloud-city), a NIST publication from February 23, 2026.
15. [Evaluation of Maps using Fixed Shapes: The Fiducial Map Metric](https://www.nist.gov/publications/evaluation-maps-using-fixed-shapes-fiducial-map-metric), a NIST publication on scoring map quality.

## Flagged

- These URLs were tried and returned "page not found" (HTTP 404), so they are not listed: `https://www.nist.gov/benchmarks`, `https://rasterio.readthedocs.io/en/stable/topics/cookbook.html`, `https://github.com/geopandas/geopandas-examples`, `https://github.com/rasterio/rasterio-notebooks`.
- `https://www.usgs.gov/publications` and `https://www.usgs.gov/3d-elevation-program` returned HTTP 403 to a direct download, so I could not confirm them and left them out.
- I did not find a NIST benchmark built specifically for aerial GIS tasks. The NIST entries above are the closest live NIST sources: point cloud segmentation data and map evaluation.
- Licenses for reusing content have not been checked for every source. GIS Stack Exchange content is under CC BY-SA, which requires attribution and share-alike. The rasterio license file says "Copyright (c) 2013-2021, Mapbox. All rights reserved.", and GitHub does not identify a standard license for it, so check it before reusing its code.
