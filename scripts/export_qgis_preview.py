"""Re-export the national Morocco exposure map from the QGIS layout."""
from __future__ import annotations

import os
from pathlib import Path

from qgis.core import (
    QgsApplication,
    QgsLayoutExporter,
    QgsProject,
)


ROOT = Path(__file__).resolve().parents[1]
PROJECT_FILE = ROOT / "qgis" / "Carte_risque_sismique_maroc_exposees.qgz"
OUTPUT_FILE = ROOT / "qgis" / "Apercu_carte_risque_maroc.png"


def main() -> None:
    prefix = os.environ.get("QGIS_PREFIX_PATH", r"C:\Program Files\QGIS 3.40.11\apps\qgis-ltr")
    QgsApplication.setPrefixPath(prefix, True)
    app = QgsApplication([], False)
    app.initQgis()
    try:
        project = QgsProject.instance()
        if not project.read(str(PROJECT_FILE)):
            raise RuntimeError(f"Lecture du projet QGIS impossible: {PROJECT_FILE}")
        layout = project.layoutManager().layoutByName("Carte du Maroc - risque sismique")
        if layout is None:
            raise RuntimeError("La mise en page Maroc + zoom régional est absente du projet QGIS.")
        OUTPUT_FILE.unlink(missing_ok=True)
        exporter = QgsLayoutExporter(layout)
        settings = QgsLayoutExporter.ImageExportSettings()
        settings.dpi = 160
        if exporter.exportToImage(str(OUTPUT_FILE), settings) != QgsLayoutExporter.Success:
            raise RuntimeError("Le rendu PNG de la mise en page QGIS a échoué.")
        print(f"Aperçu national des expositions créé: {OUTPUT_FILE}")
    finally:
        app.exitQgis()


if __name__ == "__main__":
    main()
