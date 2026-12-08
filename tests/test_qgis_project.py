from __future__ import annotations

import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT / "qgis" / "Carte_risque_sismique_maroc_exposees.qgz"


def _project_xml() -> ET.Element:
    with zipfile.ZipFile(PROJECT) as archive:
        qgs_files = [name for name in archive.namelist() if name.endswith(".qgs")]
        assert len(qgs_files) == 1
        return ET.fromstring(archive.read(qgs_files[0]))


def test_national_qgis_project_is_a_valid_qgz_package():
    root = _project_xml()
    assert root.findtext("title") == "Carte des risques sismiques au Maroc - expositions par séisme"


def test_full_osm_reference_layers_are_hidden_and_exposure_layers_are_present():
    root = _project_xml()
    layer_names = {layer.findtext("layername") for layer in root.findall(".//projectlayers/maplayer")}
    tree_state = {node.get("name"): node.get("checked") for node in root.findall(".//layer-tree-layer")}

    assert {"Écoles OSM", "Hôpitaux OSM", "Écoles exposées - USGS", "Hôpitaux exposés - USGS"} <= layer_names
    assert tree_state["Écoles OSM"] == "Qt::Unchecked"
    assert tree_state["Hôpitaux OSM"] == "Qt::Unchecked"
    assert tree_state["Écoles exposées - USGS"] == "Qt::Checked"
    assert tree_state["Hôpitaux exposés - USGS"] == "Qt::Checked"


def test_project_extent_and_layout_are_national_not_marrakech_only():
    root = _project_xml()
    extent = root.find(".//ProjectViewSettings/DefaultViewExtent")
    assert extent is not None
    assert tuple(float(extent.get(key)) for key in ("xmin", "ymin", "xmax", "ymax")) == (
        -18.0, 19.0, -0.5, 37.0
    )
    assert not any("Al Haouz" in (layer.findtext("layername") or "") for layer in root.findall(".//projectlayers/maplayer"))
    layout_extents = root.findall('.//Layouts//LayoutItem[@type="65639"]/Extent')
    assert len(layout_extents) == 2
    assert all(float(extent.get("xmin")) == -18.0 and float(extent.get("xmax")) == -0.5 for extent in layout_extents)


def test_layout_references_only_layers_still_in_the_project():
    root = _project_xml()
    valid_ids = {layer.findtext("id") for layer in root.findall(".//projectlayers/maplayer")}
    layout_ids = {layer.text for layer in root.findall('.//Layouts//LayoutItem[@type="65639"]/LayerSet/Layer')}
    assert layout_ids <= valid_ids
