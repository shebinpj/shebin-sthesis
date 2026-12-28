"""Build the QGIS project gis/Kochi_VRP.qgz from gis/kochi_vrp_layers.gpkg (supervisor comment 3).

Run with the Python interpreter that ships with QGIS (3.28 or newer), for example
  Linux:   QT_QPA_PLATFORM=offscreen python3 scripts/12_qgis_project.py
  Windows: "C:\\Program Files\\QGIS 3.34\\bin\\python-qgis-ltr.bat" scripts\\12_qgis_project.py
or paste it into the QGIS Python console. A preview image gis/Kochi_VRP_preview.png is also written.
"""
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from qgis.core import (QgsApplication, QgsProject, QgsVectorLayer, QgsRasterLayer, QgsCoordinateReferenceSystem,
                       QgsFillSymbol, QgsLineSymbol, QgsMarkerSymbol, QgsCategorizedSymbolRenderer,
                       QgsRendererCategory, QgsSingleSymbolRenderer, QgsPalLayerSettings, QgsTextFormat,
                       QgsVectorLayerSimpleLabeling, QgsSingleBandPseudoColorRenderer, QgsColorRampShader,
                       QgsRasterShader, QgsMapSettings, QgsMapRendererSequentialJob, QgsRectangle,
                       QgsCoordinateTransform, QgsTextBufferSettings)
from qgis.PyQt.QtGui import QColor, QFont
from qgis.PyQt.QtCore import QSize

ROOT = Path(__file__).resolve().parents[1]
GIS = ROOT / "gis"
GPKG = GIS / "kochi_vrp_layers.gpkg"
ROUTE_COLORS = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300", "#6250d6", "#e34948"]


def vlayer(name, layer, subset=None):
    lyr = QgsVectorLayer(f"{GPKG}|layername={layer}", name, "ogr")
    if subset:
        lyr.setSubsetString(subset)
    assert lyr.isValid(), layer
    return lyr


def label(lyr, field, size=7, color="#262624", buffer=True):
    s = QgsPalLayerSettings()
    s.fieldName = field
    f = QgsTextFormat()
    f.setFont(QFont("Arial"))
    f.setSize(size)
    f.setColor(QColor(color))
    if buffer:
        b = QgsTextBufferSettings()
        b.setEnabled(True)
        b.setSize(0.7)
        b.setColor(QColor("white"))
        f.setBuffer(b)
    s.setFormat(f)
    lyr.setLabeling(QgsVectorLayerSimpleLabeling(s))
    lyr.setLabelsEnabled(True)


def route_renderer(lyr, width="0.8"):
    cats = []
    for k in range(1, 11):
        sym = QgsLineSymbol.createSimple({"color": ROUTE_COLORS[(k - 1) % 8], "width": width, "capstyle": "round"})
        cats.append(QgsRendererCategory(k, sym, f"Route {k}"))
    lyr.setRenderer(QgsCategorizedSymbolRenderer("route", cats))


def main():
    app = QgsApplication([], False)
    app.initQgis()
    prj = QgsProject.instance()
    prj.clear()
    prj.setCrs(QgsCoordinateReferenceSystem("EPSG:32643"))
    prj.setTitle("Kochi last-mile vehicle routing (OpenStreetMap 1 October 2026)")
    root = prj.layerTreeRoot()

    # base map --------------------------------------------------------------------------------
    gb = root.addGroup("Study area and network")
    rl = QgsRasterLayer(str(GIS / "worldpop_2025_kochi_100m.tif"), "Population 2025 (WorldPop, 100 m)")
    sh = QgsRasterShader()
    ramp = QgsColorRampShader(0, 400)
    ramp.setColorRampType(QgsColorRampShader.Interpolated)
    ramp.setColorRampItemList([QgsColorRampShader.ColorRampItem(0, QColor(255, 255, 255, 0), "0"),
                               QgsColorRampShader.ColorRampItem(50, QColor("#cde2fb"), "50"),
                               QgsColorRampShader.ColorRampItem(150, QColor("#6da7ec"), "150"),
                               QgsColorRampShader.ColorRampItem(400, QColor("#104281"), "400 and more")])
    sh.setRasterShaderFunction(ramp)
    rl.setRenderer(QgsSingleBandPseudoColorRenderer(rl.dataProvider(), 1, sh))
    rl.setOpacity(0.8)

    water = vlayer("Water bodies", "water_bodies")
    water.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple({"color": "#dbe9f6", "outline_style": "no"})))
    kmc = vlayer("Kochi Municipal Corporation", "kmc_boundary")
    kmc.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple(
        {"style": "no", "outline_color": "#52514e", "outline_width": "0.6"})))
    wards = vlayer("Wards (73)", "wards")
    wards.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple(
        {"style": "no", "outline_color": "#9a9890", "outline_width": "0.2", "outline_style": "dash"})))
    label(wards, "name", 6, "#52514e")
    roads = vlayer("Road network (OSMnx, largest strongly connected component)", "road_network")
    cats = []
    for rc, col, w in [("trunk", "#52514e", "0.7"), ("primary", "#6e6d68", "0.55"), ("secondary", "#85847e", "0.45"),
                       ("tertiary", "#a3a29b", "0.35"), ("unclassified", "#c9c8c2", "0.25"),
                       ("residential", "#d9d8d3", "0.2"), ("living_street", "#e3e2dd", "0.2")]:
        cats.append(QgsRendererCategory(rc, QgsLineSymbol.createSimple({"color": col, "width": w}), rc))
    roads.setRenderer(QgsCategorizedSymbolRenderer("road_class", cats))
    rail = vlayer("Railway and ferry", "railway_ferry")
    rcats = [QgsRendererCategory("rail", QgsLineSymbol.createSimple({"color": "#262624", "width": "0.5", "line_style": "dash"}), "Railway"),
             QgsRendererCategory("subway", QgsLineSymbol.createSimple({"color": "#6250d6", "width": "0.5"}), "Kochi Metro"),
             QgsRendererCategory("", QgsLineSymbol.createSimple({"color": "#2a78d6", "width": "0.4", "line_style": "dot"}), "Ferry")]
    rail.setRenderer(QgsCategorizedSymbolRenderer("rail", rcats))
    depots = vlayer("Depot sites", "depots")
    depots.setRenderer(QgsSingleSymbolRenderer(QgsMarkerSymbol.createSimple(
        {"name": "star", "color": "#e34948", "outline_color": "black", "size": "5"})))
    label(depots, "depot", 8)
    for lyr in [depots, rail, kmc, wards, roads, water, rl]:
        prj.addMapLayer(lyr, False)
        gb.addLayer(lyr)
    root.findLayer(wards.id()).setItemVisibilityChecked(False)
    root.findLayer(rl.id()).setItemVisibilityChecked(False)

    # demand ------------------------------------------------------------------------------------
    gd = root.insertGroup(0, "Demand")
    cust = vlayer("Customers, base instance replication 1", "customers_base_rep1")
    cust.setRenderer(QgsSingleSymbolRenderer(QgsMarkerSymbol.createSimple(
        {"name": "circle", "color": "#2a78d6", "outline_color": "white", "size": "1.8"})))
    pc = vlayer("Population cells 2025", "population_cells_2025")
    pc.setRenderer(QgsSingleSymbolRenderer(QgsMarkerSymbol.createSimple(
        {"name": "square", "color": "#86b6ef", "outline_style": "no", "size": "0.6"})))
    for lyr in [cust, pc]:
        prj.addMapLayer(lyr, False)
        gd.addLayer(lyr)
    root.findLayer(pc.id()).setItemVisibilityChecked(False)
    gd.setItemVisibilityChecked(False)

    # routes by scenario ------------------------------------------------------------------------
    import sqlite3
    con = sqlite3.connect(GPKG)
    combos = con.execute("select distinct scenario, method, depot from routes").fetchall()
    con.close()
    gr = root.insertGroup(0, "Optimised routes by scenario (replication 1)")
    gdp = root.insertGroup(1, "NET CVRPTW routes by depot location (base case, replication 1)")
    first = True
    for scen, meth, dep in combos:
        sub = f"\"scenario\" = '{scen}' AND \"method\" = '{meth}'"
        name = f"{scen}, {meth}" if "depot" not in scen else f"Depot {dep}"
        lyr = vlayer(name, "routes", sub)
        route_renderer(lyr)
        prj.addMapLayer(lyr, False)
        node = (gdp if "depot" in scen else gr).addLayer(lyr)
        node.setItemVisibilityChecked(first)
        node.setExpanded(False)
        first = False
    gdp.setItemVisibilityChecked(False)
    st = vlayer("Route stops with visit order (filter: base case, NET CVRPTW)", "route_stops",
                "\"scenario\" = 'S01 Base case' AND \"method\" = 'NET CVRPTW'")
    st.setRenderer(QgsSingleSymbolRenderer(QgsMarkerSymbol.createSimple(
        {"name": "circle", "color": "white", "outline_color": "#262624", "size": "1.6"})))
    label(st, "seq", 5.5)
    prj.addMapLayer(st, False)
    gr.insertLayer(0, st)

    prj.setFileName(str(GIS / "Kochi_VRP.qgz"))
    prj.writeEntry("Paths", "/Absolute", False)
    ok = prj.write()
    print("project written:", ok)

    # preview
    ms = QgsMapSettings()
    vis = [l for l in prj.layerTreeRoot().checkedLayers()]
    ms.setLayers(vis)
    ms.setDestinationCrs(prj.crs())
    tr = QgsCoordinateTransform(kmc.crs(), prj.crs(), prj)
    ext = tr.transformBoundingBox(kmc.extent())
    ext.grow(800)
    ms.setExtent(ext)
    ms.setOutputSize(QSize(1100, 1400))
    ms.setBackgroundColor(QColor("white"))
    job = QgsMapRendererSequentialJob(ms)
    job.start()
    job.waitForFinished()
    job.renderedImage().save(str(GIS / "Kochi_VRP_preview.png"))
    app.exitQgis()


if __name__ == "__main__":
    main()
