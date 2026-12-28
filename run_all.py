"""Run the complete pipeline. Usage: python run_all.py [--quick] [--workers N]

--quick skips the long routing runs (04 full experiment, 06 time study, 07 depot study) and uses the
stored results for them, so that data, network, instances, statistics, costs, figures and GIS files
are rebuilt in about 6 minutes on two cores.
"""
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
S = ROOT / "scripts"
quick = "--quick" in sys.argv
workers = sys.argv[sys.argv.index("--workers") + 1] if "--workers" in sys.argv else "2"

steps = [["01_prepare_layers.py"], ["02_build_network.py"], ["03_generate_demand.py"]]
if not quick:
    steps += [["04_run_experiments.py", "all", workers], ["06_runtime_study.py", workers], ["07_depot_study.py", workers]]
steps += [["07_depot_study.py", "--summary"], ["08_scenario_routes.py"], ["05_statistics.py"], ["09_costs.py"], ["10_new_figures.py"], ["11_gis_export.py"]]

for st in steps:
    t0 = time.time()
    print(f"\n=== {' '.join(st)}", flush=True)
    subprocess.run([sys.executable, str(S / st[0])] + st[1:], check=True, cwd=S)
    print(f"=== finished in {time.time() - t0:.0f} s", flush=True)
print("\nAll steps finished. The QGIS project is rebuilt with scripts/12_qgis_project.py inside QGIS Python.")
