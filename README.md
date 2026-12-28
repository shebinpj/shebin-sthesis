# Open-source and GIS-based vehicle routing for last-mile e-commerce deliveries in Kochi, India

Data, code, results and GIS files of the master thesis by Shebin Punnakuzhiyil Jolly
(Transport and Telecommunication Institute, Riga, 2026). Everything needed to rebuild the road
network, the delivery instances, the routing experiments, the statistical tests and the maps is
in this folder. No account, API key or paid software is required.

## 1. Folder structure

```
Kochi_VRP_Thesis_Package/
  README.md                  this file
  requirements.txt           exact library versions (OSMnx 2.1.1, NetworkX 3.6.1, OR-Tools 9.15)
  requirements-colab.txt     packages to add on Google Colab
  run_all.py                 runs the whole pipeline in order
  data/raw/                  frozen OpenStreetMap snapshot (1 Oct 2026) and WorldPop 2025 raster crop
  data/processed/            layers, road network (GraphML, GeoPackage), 50 delivery instances
  src/kvrp/                  Python package with all methods (see section 4)
  scripts/                   numbered scripts, one per step of the method
  notebooks/                 four Jupyter notebooks that also run on Google Colab
  results/                   all result tables (CSV/JSON); results/reference_run = run reported in the thesis
  figures/                   figures of the new analyses (300 dpi PNG)
  gis/                       QGIS project, GeoPackage, GeoJSON, KML and the population raster
  vendor/                    wheel files of OSMnx 2.1.1 and NetworkX 3.6.1 (offline installation)
```

## 2. Running the code

### On a computer (Windows, macOS or Linux, Python 3.11 to 3.13)

```
python -m venv venv
venv\Scripts\activate            (Windows)   or   source venv/bin/activate   (macOS/Linux)
pip install -r requirements.txt
python run_all.py --quick        about 6 minutes: data, network, instances, statistics, costs, figures, GIS
python run_all.py                adds the full routing experiment and the time study (about 2.5 hours on two cores)
```

Each step can also be run on its own from the `scripts` folder, for example
`python scripts/03_generate_demand.py`.

### On Google Colab

1. Upload the folder `Kochi_VRP_Thesis_Package` (or the zip file) to Google Drive.
2. Open a notebook from `notebooks/` in Colab (File, Open notebook, Google Drive).
3. In the first code cell either keep `DRIVE_FOLDER` pointing to the uploaded folder, or paste the
   shared Drive link of the zip file into `PACKAGE_ZIP_URL`.
4. Run all cells. The notebooks install OSMnx 2.1.1, NetworkX 3.6.1 and OR-Tools 9.15 and rebuild
   any missing processed data.

| Notebook | Thesis section | Content |
|---|---|---|
| 01_demand_generation.ipynb | 2.5 | population surface, three demand generators, seed reproducibility check |
| 02_vrp_ortools.ipynb | 2.6 to 2.8 | travel matrices, OR-Tools CVRPTW, nearest feasible neighbour, Euclidean planning, route map |
| 03_statistical_analysis.ipynb | 2.11 | diversion tests, paired Wilcoxon tests, computation time tests |
| 04_runtime_depots_costs.ipynb | 3.10 to 3.12 | computation time, alternative depots and route maps, operating costs |

## 3. Pipeline and thesis sections

| Script | Thesis | Output |
|---|---|---|
| 00_download_osm.py (optional) | 2.3 | fresh Overpass extract for any date in data/raw_refresh (the frozen snapshot stays the reference) |
| 01_prepare_layers.py | 2.2, 2.3 | data/processed/kochi_layers.gpkg, buildings.gpkg |
| 02_build_network.py | 2.4 | kochi_drive_lscc.graphml, network.gpkg, net_arrays.npz, results/network_stats.json |
| 03_generate_demand.py | 2.5 | instances.pkl, customers_all_instances.csv, results/instance_summary.csv |
| 04_run_experiments.py | 2.7 to 2.9, 3.3 to 3.8 | results/results_all.csv and routes (about 75 min) |
| 05_statistics.py | 2.11, 3.1, 3.2, 3.9, 3.10 | results/stats_*.csv, stats_summary.json |
| 06_runtime_study.py | 3.10 | results/runtime_study.csv, runtime_convergence.pkl (about 40 min) |
| 07_depot_study.py | 3.11 | results/depot_study.csv, depot_routes.pkl (about 15 min); with --summary: depot_access.csv, depot_tests.json |
| 08_scenario_routes.py | 3.11 | results/scenario_routes_rep1.csv/.pkl |
| 09_costs.py | 2.12, 3.12 | results/costs_*.csv |
| 10_new_figures.py | 3.10 to 3.12 | figures/*.png |
| 11_gis_export.py | Annex 1 | gis/kochi_vrp_layers.gpkg, gis/geojson/*.geojson, gis/kochi_vrp_routes.kml |
| 12_qgis_project.py | Annex 1 | gis/Kochi_VRP.qgz (needs QGIS 3.28 or newer with its Python) |

## 4. Source modules (src/kvrp)

| Module | Content |
|---|---|
| config.py | paths, OSM snapshot date, depot, speeds and congestion factors, demand parameters, scenarios |
| layers.py | parsing of the Overpass JSON into boundary, wards, water, railway and building layers |
| network.py | OSMnx graph from the OSM XML, 2 km buffer clip, largest strongly connected component, speeds |
| demand.py | population weighted, building uniform and area uniform demand generators (Section 2.5) |
| routing.py | Dijkstra travel matrices, OR-Tools CVRP/CVRPTW, nearest feasible neighbour, schedule evaluator |
| experiments.py | one scenario and replication with all five routing approaches |
| stats.py | Wilcoxon, Kruskal-Wallis, Dunn-Holm, Friedman, clustered OLS, Spearman, computation time tests |
| costs.py | operating cost model in INR with unit values and sources |
| maps.py | route geometry along the network and map drawing |

## 5. Data and reproducibility

* **OpenStreetMap.** All OSM data were downloaded from the Overpass API with an attic query fixed at
  `2026-10-01T11:46:00Z`, so later edits of the map do not change the input. The raw responses are
  kept unchanged in `data/raw` (ODbL licence, © OpenStreetMap contributors).
* **Population.** WorldPop Global2 R2025A constrained population 2025, 100 m, India
  (doi:10.5258/SOTON/WP00839, CC BY 4.0), cropped to 76.19 to 76.38 E and 9.85 to 10.09 N.
* **Checks after re-running the package.** The network has 21,644 nodes and 51,100 directed edges after
  removing 216 nodes in 69 minor components; the corporation covers 99.38 km2 of which 78.78 km2 is
  land; the 50 instances are identical to the thesis instances (same parcels, same snapped nodes); the
  nearest feasible neighbour plans, which are deterministic, reproduce the thesis values.
* **OR-Tools.** The guided local search stops on a time limit, so routes and objective values can
  differ slightly between computers and runs. Re-running the ten base replications on the same machine
  reproduced three of them exactly; the others differed by minus 0.9 to plus 4.7 percent in distance
  (mean 250.5 km against 248.7 km in the reference run). The values reported in the thesis are in
  `results/reference_run/all_results.csv`, which the statistics and cost scripts use by default.
* **Software.** The thesis results were produced with Python 3.11 and SciPy 1.17.1; this package was
  re-run with Python 3.13 and the versions in `requirements.txt`, with identical network and instances.
  The computation time study (`06_runtime_study.py`) was measured on a Linux machine with two CPU
  cores and 8 GB RAM; absolute times depend on the computer.

## 6. GIS files

* `gis/Kochi_VRP.qgz`: QGIS project with styled layers (open with QGIS 3.28 or newer).
* `gis/kochi_vrp_layers.gpkg`: all vector layers in one GeoPackage (EPSG:4326).
* `gis/geojson/`: the same layers as GeoJSON, for example for uMap or geojson.io.
* `gis/kochi_vrp_routes.kml`: routes, depots and customers for Google Earth or Google My Maps.
* `gis/worldpop_2025_kochi_100m.tif`: population raster crop.

To publish an interactive web map on uMap (https://umap.openstreetmap.fr): create a map, choose
*Import data*, upload the four small files in `gis/umap/` (routes with colours, depots, corporation
boundary, customers of the base instance), save, and share the map link.

## 7. Licence

Code: MIT licence. OpenStreetMap data: ODbL 1.0. WorldPop data: CC BY 4.0.
