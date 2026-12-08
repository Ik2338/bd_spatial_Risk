"""Build the styled QGIS project; run with the Python bundled with QGIS."""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from seismic_risk.config import settings

try:
    from qgis.PyQt.QtGui import QColor, QFont
    from qgis.core import (
        QgsApplication,
        QgsCategorizedSymbolRenderer,
        QgsCoordinateReferenceSystem,
        QgsDataSourceUri,
        QgsFillSymbol,
        QgsLayoutExporter,
        QgsLayoutItemLabel,
        QgsLayoutItemMap,
        QgsLayoutItemScaleBar,
        QgsLayoutPoint,
        QgsLayoutSize,
        QgsMarkerSymbol,
        QgsPalLayerSettings,
        QgsProperty,
        QgsPrintLayout,
        QgsProject,
        QgsRectangle,
        QgsReferencedRectangle,
        QgsRendererCategory,
        QgsSingleSymbolRenderer,
        QgsTextBufferSettings,
        QgsTextFormat,
        QgsUnitTypes,
        QgsVectorLayer,
        QgsVectorLayerSimpleLabeling,
    )
except ImportError as exc:
    raise SystemExit("Ce script doit être lancé par Python/QGIS (PyQGIS non trouvé).") from exc


def make_layer(schema: str, table: str, geometry: str, key: str, title: str,
               subset: str = "") -> QgsVectorLayer:
    uri = QgsDataSourceUri()
    uri.setConnection(
        settings.db_host,
        str(settings.db_port),
        settings.db_name,
        settings.db_user,
        settings.db_password,
        QgsDataSourceUri.SslDisable,
    )
    uri.setDataSource(schema, table, geometry, subset, key)
    layer = QgsVectorLayer(uri.uri(False), title, "postgres")
    if not layer.isValid():
        print(f"Couche PostGIS en attente de connexion: {title}")
    QgsProject.instance().addMapLayer(layer)
    return layer


def set_symbol(layer: QgsVectorLayer, symbol) -> None:
    renderer = layer.renderer()
    if renderer is None:
        layer.setRenderer(QgsSingleSymbolRenderer(symbol))
    else:
        renderer.setSymbol(symbol)


def add_label(layout, text: str, x: float, y: float, width: float, height: float,
              size: float = 9, color: str = "#24313d", bold: bool = False) -> QgsLayoutItemLabel:
    label = QgsLayoutItemLabel(layout)
    label.setText(text)
    label.setFont(QFont("Arial", int(size), QFont.Bold if bold else QFont.Normal))
    label.setFontColor(QColor(color))
    label.setMargin(0)
    layout.addLayoutItem(label)
    label.attemptMove(QgsLayoutPoint(x, y))
    label.attemptResize(QgsLayoutSize(width, height))
    return label


def make_map_item(layout, layers, extent: QgsRectangle, x: float, y: float,
                  width: float, height: float) -> QgsLayoutItemMap:
    item = QgsLayoutItemMap(layout)
    layout.addLayoutItem(item)
    # Give the map a nonzero frame before setting its geographic extent so
    # QGIS can compute a valid scale; then restore the intended frame size.
    item.attemptMove(QgsLayoutPoint(x, y))
    item.attemptResize(QgsLayoutSize(width, height))
    item.setCrs(QgsCoordinateReferenceSystem("EPSG:4326"))
    item.setLayers(layers)
    item.setKeepLayerSet(True)
    item.setExtent(extent)
    item.attemptMove(QgsLayoutPoint(x, y))
    item.attemptResize(QgsLayoutSize(width, height))
    item.setBackgroundColor(QColor("#f7f8fa"))
    item.setBackgroundEnabled(True)
    item.setFrameEnabled(True)
    return item


def add_morocco_layout(project, detail_layers, countries_layer, cities_layer, export_preview: bool) -> QgsPrintLayout:
    layout = QgsPrintLayout(project)
    layout.initializeDefaults()
    layout.setName("Carte du Maroc - risque sismique")
    page = layout.pageCollection().pages()[0]
    page.setPageSize(QgsLayoutSize(297, 210, QgsUnitTypes.LayoutMillimeters))

    add_label(layout, "CARTE DES RISQUES SISMIQUES AU MAROC", 12, 7, 273, 12, 19, "#17324d", True)
    add_label(layout, "Analyse de l’exposition des écoles et hôpitaux | Périmètre national marocain",
              12, 21, 273, 8, 9, "#52616d")
    add_label(layout, "SÉISMES USGS ET EXPOSITIONS AU MAROC", 12, 32, 168, 7, 9, "#286a9b", True)
    add_label(layout, "VILLES ET FRONTIÈRES", 188, 32, 97, 7, 9, "#286a9b", True)

    country_extent = QgsRectangle(-18.0, 19.0, -0.5, 37.0)
    detail_map = make_map_item(layout, detail_layers + [cities_layer, countries_layer], country_extent, 12, 40, 168, 144)
    make_map_item(layout, [cities_layer, countries_layer], country_extent, 188, 40, 97, 112)

    add_label(layout, "LÉGENDE DES COUCHES", 188, 154, 97, 5, 8, "#17324d", True)
    add_label(layout, "SIMULATED : étoiles jaunes, cercles magenta", 188, 160, 97, 8, 6.5, "#a00075")
    add_label(layout, "Zones USGS : couleur selon magnitude", 188, 168, 97, 8, 6.5, "#641e4b")
    add_label(layout, "Écoles exposées : triangles rouges", 188, 176, 97, 8, 6.5, "#c00035")
    add_label(layout, "Hôpitaux exposés : croix rouges", 188, 184, 97, 8, 6.5, "#c00035")
    add_label(layout, "Établissements hors rayon masqués", 188, 192, 97, 7, 6.3, "#24313d")

    scale = QgsLayoutItemScaleBar(layout)
    scale.setStyle("Single Box")
    scale.setLinkedMap(detail_map)
    scale.setUnits(QgsUnitTypes.DistanceKilometers)
    scale.setUnitsPerSegment(25)
    scale.setNumberOfSegments(2)
    scale.setNumberOfSegmentsLeft(0)
    scale.setUnitLabel("km")
    scale.setFont(QFont("Arial", 8))
    scale.setFontColor(QColor("#24313d"))
    layout.addLayoutItem(scale)
    scale.attemptMove(QgsLayoutPoint(16, 185))

    add_label(layout,
              "Sources : USGS, OpenStreetMap et Natural Earth 5.1.1 (frontières régionales, villes). "
              "Les rayons sont des paramètres de scénario et ne prédisent pas les dommages.",
              12, 202, 273, 5, 7.2, "#5b6873")
    project.layoutManager().addLayout(layout)

    if export_preview:
        output = Path(__file__).resolve().parents[1] / "qgis" / "Apercu_carte_risque_maroc.png"
        output.unlink(missing_ok=True)
        exporter = QgsLayoutExporter(layout)
        image_settings = QgsLayoutExporter.ImageExportSettings()
        image_settings.dpi = 160
        result = exporter.exportToImage(str(output), image_settings)
        if result != QgsLayoutExporter.Success:
            raise RuntimeError(f"Export de la mise en page QGIS impossible (code {result}).")
    else:
        print("Aperçu PNG ignoré : PostGIS est indisponible ou le schéma analytique n'est pas initialisé.")
    return layout


def main() -> None:
    prefix = os.environ.get("QGIS_PREFIX_PATH", r"C:\Program Files\QGIS 3.40.11\apps\qgis-ltr")
    QgsApplication.setPrefixPath(prefix, True)
    app = QgsApplication([], False)
    app.initQgis()
    project = QgsProject.instance()
    project.clear()
    project.setTitle("Carte des risques sismiques au Maroc - expositions par séisme")
    project.setCrs(QgsCoordinateReferenceSystem("EPSG:4326"))

    zones = make_layer("app", "zones_risque_cartographie", "geom", "usgs_id", "Zones de risque - événements USGS", "source_type = 'USGS'")
    simulated_zones = make_layer("app", "zones_risque_cartographie", "geom", "usgs_id", "Zones pointillées - SIMULATED Kafka", "source_type = 'SIMULATED'")
    rings = make_layer("app", "anneaux_risque", "geom", "ring_id", "Anneaux concentriques 10 / 25 / 50 km - USGS 2023", "usgs_id = 'us7000kufc'")
    ring_categories = []
    for distance_km, label, color in (
        (10, "0–10 km", "#2a9d8f"),
        (25, "10–25 km", "#e9a23b"),
        (50, "25–50 km", "#c84b56"),
    ):
        ring_symbol = QgsFillSymbol.createSimple({
            "style": "no", "outline_color": color, "outline_width": "0.9", "outline_style": "dash",
        })
        ring_categories.append(QgsRendererCategory(distance_km, ring_symbol, label))
    rings.setRenderer(QgsCategorizedSymbolRenderer("distance_max_km", ring_categories))
    project.layerTreeRoot().findLayer(rings.id()).setItemVisibilityChecked(False)

    unique_facilities = make_layer("app", "etablissements_uniques_exposes", "geom", "unique_feature_id", "Établissements uniques exposés (niveau maximal)")
    set_symbol(unique_facilities, QgsMarkerSymbol.createSimple({
        "name": "circle", "color": "225,122,53,220", "outline_color": "255,255,255,255", "size": "2.8",
    }))
    project.layerTreeRoot().findLayer(unique_facilities.id()).setItemVisibilityChecked(False)

    nearest_schools = make_layer("app", "ecoles_plus_proches_seismes", "geom", "usgs_id", "École la plus proche de chaque séisme (distance km)", "source_type = 'USGS'")
    nearest_hospitals = make_layer("app", "hopitaux_plus_proches_seismes", "geom", "usgs_id", "Hôpital le plus proche de chaque séisme (KNN)", "source_type = 'USGS'")
    for nearest_layer in (nearest_schools, nearest_hospitals):
        set_symbol(nearest_layer, QgsMarkerSymbol.createSimple({
            "name": "diamond", "color": "40,120,180,230", "outline_color": "255,255,255,255", "size": "3.2",
        }))
        project.layerTreeRoot().findLayer(nearest_layer.id()).setItemVisibilityChecked(False)
    colors = {
        "Modere": ("244,208,63,80", "#b7950b"),
        "Eleve": ("243,156,18,90", "#af601a"),
        "Fort": ("231,76,60,100", "#922b21"),
        "Tres fort": ("142,36,77,110", "#641e4b"),
    }
    categories = []
    for level, (fill, outline) in colors.items():
        symbol = QgsFillSymbol.createSimple({"color": fill, "outline_color": outline, "outline_width": "0.55"})
        categories.append(QgsRendererCategory(level, symbol, level))
    zones.setRenderer(QgsCategorizedSymbolRenderer("niveau", categories))
    set_symbol(simulated_zones, QgsFillSymbol.createSimple({
        "style": "no", "outline_color": "190,0,125,255", "outline_width": "1.35", "outline_style": "dash",
    }))

    schools = make_layer("app", "ecoles", "geom", "osm_key", "Écoles OSM")
    set_symbol(schools, QgsMarkerSymbol.createSimple({"name": "triangle", "color": "45,125,210,255", "outline_color": "255,255,255,255", "size": "2.7"}))
    # Keep the full national reference inventory available for inspection,
    # but hide it in the default map: the analysis should show exposed points.
    project.layerTreeRoot().findLayer(schools.id()).setItemVisibilityChecked(False)
    hospitals = make_layer("app", "hopitaux", "geom", "osm_key", "Hôpitaux OSM")
    set_symbol(hospitals, QgsMarkerSymbol.createSimple({"name": "cross", "color": "25,155,110,255", "outline_color": "20,95,70,255", "size": "3.2"}))
    project.layerTreeRoot().findLayer(hospitals.id()).setItemVisibilityChecked(False)

    exposed_schools = make_layer("app", "ecoles_exposees", "geom", "exposure_id", "Écoles exposées - USGS", "source_type = 'USGS'")
    set_symbol(exposed_schools, QgsMarkerSymbol.createSimple({"name": "triangle", "color": "231,76,60,255", "outline_color": "255,255,255,255", "size": "3.5"}))
    exposed_hospitals = make_layer("app", "hopitaux_exposes", "geom", "exposure_id", "Hôpitaux exposés - USGS", "source_type = 'USGS'")
    set_symbol(exposed_hospitals, QgsMarkerSymbol.createSimple({"name": "cross", "color": "190,35,65,255", "outline_color": "90,20,35,255", "size": "4.0"}))

    simulated_schools = make_layer("app", "ecoles_exposees_simulees", "geom", "exposure_id", "Écoles exposées - SIMULATED")
    set_symbol(simulated_schools, QgsMarkerSymbol.createSimple({"name": "triangle", "color": "220,25,55,230", "outline_color": "105,0,20,255", "outline_width": "0.2", "size": "2.0"}))
    simulated_hospitals = make_layer("app", "hopitaux_exposes_simules", "geom", "exposure_id", "Hôpitaux exposés - SIMULATED")
    set_symbol(simulated_hospitals, QgsMarkerSymbol.createSimple({"name": "cross", "color": "220,25,55,255", "outline_color": "75,0,15,255", "outline_width": "0.35", "size": "3.0"}))

    earthquakes = make_layer("app", "seismes", "geom", "usgs_id", "Séismes USGS", "source_type = 'USGS'")
    set_symbol(earthquakes, QgsMarkerSymbol.createSimple({"name": "circle", "color": "35,35,40,255", "outline_color": "255,255,255,255", "size": "2.5"}))
    simulated_earthquakes = make_layer("app", "seismes", "geom", "usgs_id", "Événements SIMULATED - Kafka", "source_type = 'SIMULATED'")
    set_symbol(simulated_earthquakes, QgsMarkerSymbol.createSimple({"name": "star", "color": "255,215,0,255", "outline_color": "160,0,115,255", "outline_width": "1.0", "size": "7.0"}))
    simulated_labels = QgsPalLayerSettings()
    simulated_labels.fieldName = "place"
    simulated_format = QgsTextFormat()
    simulated_format.setFont(QFont("Arial", 8, QFont.Bold))
    simulated_format.setSize(8)
    simulated_format.setColor(QColor("#a00075"))
    simulated_buffer = QgsTextBufferSettings()
    simulated_buffer.setEnabled(True)
    simulated_buffer.setSize(1)
    simulated_buffer.setColor(QColor("#ffffff"))
    simulated_format.setBuffer(simulated_buffer)
    simulated_labels.setFormat(simulated_format)
    simulated_earthquakes.setLabeling(QgsVectorLayerSimpleLabeling(simulated_labels))
    simulated_earthquakes.setLabelsEnabled(True)
    labels = QgsPalLayerSettings()
    labels.fieldName = "place"
    text_format = QgsTextFormat()
    text_format.setFont(QFont("Noto Sans", 9))
    text_format.setSize(9)
    text_format.setColor(QColor("#242424"))
    labels.setFormat(text_format)
    # Keep the overview clean; names and magnitudes remain available in the
    # attribute table and Identify tool during the live demonstration.
    earthquakes.setLabeling(QgsVectorLayerSimpleLabeling(labels))
    earthquakes.setLabelsEnabled(False)

    data_dir = ROOT / "qgis" / "data"
    countries = QgsVectorLayer(str(data_dir / "Frontieres_region.geojson"), "Frontières des pays voisins - Natural Earth", "ogr")
    cities = QgsVectorLayer(str(data_dir / "Villes_maroc.geojson"), "Villes marocaines - Natural Earth", "ogr")
    for layer in (countries, cities):
        if not layer.isValid():
            raise RuntimeError(f"Couche de contexte QGIS invalide: {layer.name()}")
        project.addMapLayer(layer)
    country_categories = []
    for name in ("Morocco", "Algeria", "Mauritania", "Western Sahara", "Spain", "Portugal", "Mali"):
        fill = "239,235,219,255" if name == "Morocco" else "224,231,235,255"
        symbol = QgsFillSymbol.createSimple({"color": fill, "outline_color": "63,83,97,255", "outline_width": "0.6"})
        country_categories.append(QgsRendererCategory(name, symbol, name))
    countries.setRenderer(QgsCategorizedSymbolRenderer("name", country_categories))
    country_labels = QgsPalLayerSettings()
    country_labels.fieldName = "name"
    country_format = QgsTextFormat()
    country_format.setFont(QFont("Arial", 6, QFont.Bold))
    country_format.setSize(6)
    country_format.setColor(QColor("#52616d"))
    country_labels.setFormat(country_format)
    countries.setLabeling(QgsVectorLayerSimpleLabeling(country_labels))
    countries.setLabelsEnabled(True)
    set_symbol(cities, QgsMarkerSymbol.createSimple({
        "name": "circle", "color": "46,91,124,255", "outline_color": "255,255,255,255", "outline_width": "0.35", "size": "1.5",
    }))
    city_labels = QgsPalLayerSettings()
    city_labels.fieldName = "name"
    city_format = QgsTextFormat()
    city_format.setFont(QFont("Arial", 6))
    city_format.setSize(6)
    city_format.setColor(QColor("#1e3444"))
    city_buffer = QgsTextBufferSettings()
    city_buffer.setEnabled(True)
    city_buffer.setSize(0.8)
    city_buffer.setColor(QColor("#ffffff"))
    city_format.setBuffer(city_buffer)
    city_labels.setFormat(city_format)
    city_labels.dataDefinedProperties().setProperty(
        QgsPalLayerSettings.Priority, QgsProperty.fromExpression('100 - "labelrank"')
    )
    cities.setLabeling(QgsVectorLayerSimpleLabeling(city_labels))
    cities.setLabelsEnabled(True)

    detail_layers = [
        simulated_earthquakes, simulated_hospitals, simulated_schools,
        exposed_hospitals, exposed_schools, earthquakes, simulated_zones, zones,
    ]
    all_layers_valid = all(layer.isValid() for layer in project.mapLayers().values())
    add_morocco_layout(project, detail_layers, countries, cities, all_layers_valid)

    project.viewSettings().setDefaultViewExtent(
        QgsReferencedRectangle(QgsRectangle(-18.0, 19.0, -0.5, 37.0), project.crs())
    )
    project.layerTreeRoot().setCustomLayerOrder(
        [simulated_earthquakes, simulated_hospitals, simulated_schools,
         nearest_hospitals, nearest_schools, unique_facilities, rings,
         exposed_hospitals, exposed_schools, earthquakes, hospitals, schools, simulated_zones, zones,
         cities, countries]
    )
    project.setFileName(str(ROOT / "qgis" / "Carte_risque_sismique_maroc_exposees.qgz"))
    Path(project.fileName()).parent.mkdir(parents=True, exist_ok=True)
    if not project.write():
        raise RuntimeError("Écriture du projet QGIS impossible.")
    print(f"Projet QGIS créé: {project.fileName()}")
    print("Couches: analytiques USGS/SIMULATED, vues distance/KNN, établissements uniques, anneaux et contexte")
    print("Les couches nationales OSM complètes sont masquées; seules les expositions par séisme sont visibles")
    print("La source_type distingue USGS/SIMULATED; cercle pointillé et étoiles montrent le message Kafka traité")
    app.exitQgis()


if __name__ == "__main__":
    main()
