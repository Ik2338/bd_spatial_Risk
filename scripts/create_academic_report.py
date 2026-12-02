"""Create the French academic report and presentation guide for the project."""
from __future__ import annotations

from datetime import date
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    Image,
    KeepTogether,
    PageBreak,
    Paragraph,
    Preformatted,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "docs" / "Rapport_academique_risque_sismique.pdf"
MAP = ROOT / "qgis" / "Apercu_carte_risque.png"
FRENCH_MONTHS = (
    "janvier", "février", "mars", "avril", "mai", "juin",
    "juillet", "août", "septembre", "octobre", "novembre", "décembre",
)
TODAY = date.today()
REPORT_DATE = f"{TODAY.day} {FRENCH_MONTHS[TODAY.month - 1]} {TODAY.year}"

NAVY = colors.HexColor("#17324D")
BLUE = colors.HexColor("#286A9B")
TEAL = colors.HexColor("#178F8B")
PALE = colors.HexColor("#EEF3F7")
PALE_BLUE = colors.HexColor("#E8F2F8")
INK = colors.HexColor("#24313D")
MUTED = colors.HexColor("#5B6873")
RED = colors.HexColor("#D94C4C")
LINE = colors.HexColor("#D7E0E7")

FONT_DIR = Path(r"C:\Windows\Fonts")
pdfmetrics.registerFont(TTFont("Arial", str(FONT_DIR / "arial.ttf")))
pdfmetrics.registerFont(TTFont("Arial-Bold", str(FONT_DIR / "arialbd.ttf")))
pdfmetrics.registerFont(TTFont("Arial-Italic", str(FONT_DIR / "ariali.ttf")))
pdfmetrics.registerFontFamily("Arial", normal="Arial", bold="Arial-Bold", italic="Arial-Italic", boldItalic="Arial-Bold")

styles = getSampleStyleSheet()
styles.add(ParagraphStyle(
    name="CoverTitle", fontName="Arial-Bold", fontSize=27, leading=32,
    textColor=colors.white, alignment=TA_LEFT, spaceAfter=8,
))
styles.add(ParagraphStyle(
    name="CoverSub", fontName="Arial", fontSize=12.3, leading=18,
    textColor=colors.HexColor("#D8E8F4"), alignment=TA_LEFT,
))
styles.add(ParagraphStyle(
    name="H1x", fontName="Arial-Bold", fontSize=19, leading=24,
    textColor=NAVY, spaceBefore=2, spaceAfter=9, keepWithNext=True,
))
styles.add(ParagraphStyle(
    name="H2x", fontName="Arial-Bold", fontSize=12.2, leading=16,
    textColor=BLUE, spaceBefore=8, spaceAfter=5, keepWithNext=True,
))
styles.add(ParagraphStyle(
    name="Bodyx", fontName="Arial", fontSize=9.3, leading=13.5,
    textColor=INK, alignment=TA_JUSTIFY, spaceAfter=6,
))
styles.add(ParagraphStyle(
    name="BodyLeft", fontName="Arial", fontSize=9.1, leading=13,
    textColor=INK, alignment=TA_LEFT, spaceAfter=5,
))
styles.add(ParagraphStyle(
    name="Smallx", fontName="Arial", fontSize=7.8, leading=10.5,
    textColor=MUTED, alignment=TA_LEFT, spaceAfter=3,
))
styles.add(ParagraphStyle(
    name="Captionx", fontName="Arial-Italic", fontSize=8.1, leading=11,
    textColor=MUTED, alignment=TA_CENTER, spaceBefore=4, spaceAfter=7,
))
styles.add(ParagraphStyle(
    name="Calloutx", fontName="Arial-Bold", fontSize=9, leading=13,
    textColor=NAVY, alignment=TA_LEFT,
))
styles.add(ParagraphStyle(
    name="CodeX", fontName="Courier", fontSize=7.5, leading=10.2,
    textColor=INK, backColor=PALE, borderColor=LINE, borderWidth=0.4,
    borderPadding=7, leftIndent=5, rightIndent=5, spaceBefore=4, spaceAfter=7,
))
styles.add(ParagraphStyle(
    name="Oralx", fontName="Arial", fontSize=9.4, leading=14,
    textColor=INK, alignment=TA_JUSTIFY, leftIndent=7, rightIndent=7, spaceAfter=8,
))


def P(text: str, style: str = "Bodyx") -> Paragraph:
    return Paragraph(text, styles[style])


def bullet(text: str) -> Paragraph:
    return Paragraph("<font color='#178F8B'><b>•</b></font>&nbsp; " + text, styles["BodyLeft"])


def data_table(rows, widths, header=True, font=8.0):
    cooked = []
    for r_i, row in enumerate(rows):
        cooked.append([
            Paragraph(str(cell), ParagraphStyle(
                name=f"cell_{r_i}_{c_i}_{len(cooked)}", fontName="Arial-Bold" if header and r_i == 0 else "Arial",
                fontSize=font, leading=font + 2, textColor=colors.white if header and r_i == 0 else INK,
            )) for c_i, cell in enumerate(row)
        ])
    table = Table(cooked, colWidths=widths, repeatRows=1 if header else 0, hAlign="LEFT")
    commands = [
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("GRID", (0, 0), (-1, -1), 0.35, LINE),
    ]
    if header:
        commands += [("BACKGROUND", (0, 0), (-1, 0), NAVY)]
    for i in range(1 if header else 0, len(rows)):
        if i % 2 == (1 if header else 0):
            commands.append(("BACKGROUND", (0, i), (-1, i), PALE))
    table.setStyle(TableStyle(commands))
    return table


def callout(text: str, background=PALE_BLUE):
    t = Table([[P(text, "Calloutx")]], colWidths=[174 * mm])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), background),
        ("BOX", (0, 0), (-1, -1), 0.8, TEAL),
        ("LEFTPADDING", (0, 0), (-1, -1), 10),
        ("RIGHTPADDING", (0, 0), (-1, -1), 10),
        ("TOPPADDING", (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
    ]))
    return t


def later_page(canvas, doc):
    canvas.saveState()
    width, height = A4
    canvas.setStrokeColor(LINE)
    canvas.setLineWidth(0.55)
    canvas.line(18 * mm, height - 14 * mm, width - 18 * mm, height - 14 * mm)
    canvas.setFont("Arial-Bold", 7.2)
    canvas.setFillColor(NAVY)
    canvas.drawString(18 * mm, height - 10.7 * mm, "ANALYSE SPATIALE DES RISQUES SISMIQUES")
    canvas.setFont("Arial", 7.2)
    canvas.setFillColor(MUTED)
    canvas.drawString(18 * mm, 9 * mm, f"Guide académique et de soutenance | {REPORT_DATE}")
    canvas.drawRightString(width - 18 * mm, 9 * mm, f"Page {doc.page}")
    canvas.restoreState()


def cover_page(canvas, doc):
    canvas.saveState()
    width, height = A4
    canvas.setFillColor(NAVY)
    canvas.rect(0, height - 18 * mm, width, 18 * mm, fill=1, stroke=0)
    canvas.setFillColor(TEAL)
    canvas.rect(0, 0, 8 * mm, height, fill=1, stroke=0)
    canvas.setFont("Arial", 8)
    canvas.setFillColor(MUTED)
    canvas.drawString(18 * mm, 12 * mm, "PROJET UNIVERSITAIRE | BASES DE DONNÉES SPATIALES")
    canvas.restoreState()


def build_story():
    story = []

    cover = Table([
        [P("CARTE DE RISQUE<br/>SISMIQUE", "CoverTitle")],
        [P("Analyse spatiale de l’exposition des écoles et des hôpitaux<br/>dans l’emprise Al Haouz - Marrakech", "CoverSub")],
        [Spacer(1, 19 * mm)],
        [P("RAPPORT DE PROJET ET GUIDE DE SOUTENANCE", "CoverSub")],
        [P("PostgreSQL / PostGIS  |  Python  |  Apache Kafka  |  Spark  |  QGIS", "CoverSub")],
    ], colWidths=[166 * mm])
    cover.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), NAVY),
        ("LEFTPADDING", (0, 0), (-1, -1), 17 * mm),
        ("RIGHTPADDING", (0, 0), (-1, -1), 12 * mm),
        ("TOPPADDING", (0, 0), (-1, -1), 8 * mm),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5 * mm),
        ("LINEBEFORE", (0, 0), (0, -1), 3, TEAL),
    ]))
    story += [Spacer(1, 29 * mm), cover, Spacer(1, 12 * mm)]
    story += [P("Document de référence pour comprendre le projet de bout en bout, présenter ses choix méthodologiques et conduire une démonstration QGIS claire.", "BodyLeft")]
    story += [Spacer(1, 22 * mm), callout("Résultat central : le catalogue USGS reste séparé de la démonstration Kafka SIMULATED. Le scénario M5,5 près de Marrakech génère un rayon de 25 km et expose 149 écoles et 22 hôpitaux selon ST_Within."), PageBreak()]

    story += [P("1. Résumé exécutif et carte produite", "H1x")]
    story += [P("Ce projet met en œuvre une chaîne d’analyse spatiale qui rapproche des séismes du catalogue USGS des établissements d’enseignement et de santé référencés dans OpenStreetMap. Les données sont chargées dans PostgreSQL/PostGIS; une zone tampon dépendant de la magnitude est calculée autour de chaque événement; les établissements situés dans chaque polygone sont comptés et présentés dans QGIS.")]
    story += [P("L’emprise retenue est un rectangle d’étude couvrant Al Haouz et Marrakech. Elle a été choisie pour examiner le séisme marocain majeur de septembre 2023 et les équipements cartographiés à proximité. Elle ne représente pas une limite administrative officielle.", "BodyLeft")]
    if not MAP.exists():
        raise FileNotFoundError(f"Aperçu cartographique absent: {MAP}")
    img_w = 151 * mm
    img_h = img_w * 1500 / 1700
    story += [Image(str(MAP), width=img_w, height=img_h, hAlign="CENTER")]
    story += [P("Figure 1. Composition QGIS à deux échelles : à gauche, les événements, zones tampons et établissements; à droite, le Maroc, 26 villes et les frontières des pays voisins. Le rectangle rouge localise l’emprise Al Haouz-Marrakech. Les objets Natural Earth sont un contexte cartographique, distinct des données analytiques USGS/OSM.", "Captionx")]
    facts = [
        ["Événements USGS", "Écoles OSM", "Hôpitaux OSM", "Séisme illustré"],
        ["16", "247", "33", "M 6,8 / 2023"],
    ]
    story += [data_table(facts, [43.5 * mm] * 4, font=8.4), PageBreak()]

    story += [P("2. Problématique, objectifs et périmètre", "H1x")]
    story += [P("Problématique", "H2x")]
    story += [P("Comment exploiter une base de données spatiale pour identifier et dénombrer les écoles et les hôpitaux localisés dans des zones d’impact théoriques définies autour de séismes ?")]
    story += [P("Objectif général", "H2x")]
    story += [P("Concevoir une application reproductible qui relie l’acquisition de données géographiques, leur stockage spatial, le calcul de zones d’influence, l’analyse topologique et la visualisation cartographique.")]
    story += [P("Objectifs spécifiques", "H2x")]
    story += [bullet("Importer les événements sismiques réels du service USGS et les équipements OSM de l’emprise."),
              bullet("Modéliser événements, écoles, hôpitaux et zones sous forme d’objets spatiaux typés."),
              bullet("Appliquer des buffers métriques associés à des classes de magnitude."),
              bullet("Utiliser ST_Within pour compter les établissements par séisme et calculer les surfaces avec ST_Area."),
              bullet("Présenter les résultats et les couches de contrôle dans QGIS; démontrer un flux événementiel avec Kafka.")]
    story += [P("Périmètre", "H2x")]
    story += [P("L’analyse couvre l’emprise configurée dans le fichier local .env : longitude -8,8 à -7,0 et latitude 30,3 à 32,0. Le catalogue USGS est filtré depuis le 1er janvier 2000 avec une magnitude minimale configurée de 1,0. Les objets OSM de type point, chemin ou relation sont représentés par un point (centre OSM pour les objets non ponctuels) afin de respecter le modèle ponctuel du sujet. Les résultats décrivent uniquement les données téléchargées à la date de l’exécution.")]
    story += [callout("La carte représente une simulation d’exposition géométrique. Elle ne constitue ni une carte officielle d’aléa, ni une prévision de séisme, ni une estimation de dommages ou de victimes."), PageBreak()]

    story += [P("3. Sources, données et modèle spatial", "H1x")]
    story += [P("Sources", "H2x")]
    source_rows = [
        ["Source", "Contenu utilisé", "Format / traitement"],
        ["USGS FDSN Event Web Service", "Identifiant, date, magnitude, profondeur, lieu, longitude, latitude, URL", "CSV; filtre spatial et temporel; 16 événements importés"],
        ["OpenStreetMap via Overpass", "Écoles et hôpitaux dans l’emprise", "JSON; nœuds et centres de chemins/relations; 280 objets importés"],
    ]
    story += [data_table(source_rows, [42 * mm, 71 * mm, 61 * mm], font=7.5)]
    story += [P("Modèle logique", "H2x")]
    model_rows = [
        ["Objet", "Géométrie / SCR", "Rôle"],
        ["app.seismes", "Point / EPSG:4326", "Événement USGS, attributs temporels et magnitude"],
        ["app.ecoles", "Point / EPSG:4326", "Établissements scolaires issus d’OSM"],
        ["app.hopitaux", "Point / EPSG:4326", "Établissements de santé issus d’OSM"],
        ["app.regles_risque", "Table attributaire", "Classe, bornes de magnitude, rayon et couleur"],
        ["app.zones_risque", "Polygone / EPSG:4326", "Zone tampon calculée pour chaque événement"],
        ["vues d’exposition et statistiques", "Points et attributs", "Établissements dans les zones; surfaces et décomptes"],
    ]
    story += [data_table(model_rows, [51 * mm, 44 * mm, 79 * mm], font=7.3)]
    story += [P("Chaque objet possède une clé source (USGS ID ou clé OSM). Les contraintes contrôlent les coordonnées et les géométries; les index GiST soutiennent les recherches spatiales. Les opérations d’import sont conçues pour être relancées : les clés uniques et les clauses ON CONFLICT mettent à jour les enregistrements connus au lieu de créer des doublons.")]
    story += [callout("EPSG:4326 sert à conserver et échanger les coordonnées géographiques; EPSG:32629 fournit une projection UTM en mètres adaptée à l’emprise pour les buffers et la mesure des surfaces."), PageBreak()]

    story += [P("4. Méthodologie de traitement spatial", "H1x")]
    story += [P("Étape 1 - Acquisition et staging", "H2x")]
    story += [P("L’importeur Python interroge le catalogue USGS et l’API Overpass. Les réponses sont validées, puis chargées par lots dans des tables temporaires avec COPY FROM STDIN (mécanisme client correspondant à l’import en lot étudié au cours). Cela sépare l’acquisition de l’insertion finale et facilite les contrôles avant intégration.")]
    story += [P("Étape 2 - Construction des géométries et SCR", "H2x")]
    story += [Preformatted("ST_SetSRID(ST_MakePoint(longitude, latitude), 4326)", styles["CodeX"])]
    story += [P("ST_MakePoint construit le point selon l’ordre X/Y : longitude puis latitude. ST_SetSRID attribue le SCR des coordonnées reçues; il ne convertit pas ces coordonnées. ST_Transform effectue la reprojection réelle vers le SCR métrique.")]
    story += [P("Étape 3 - Règles de risque pédagogiques", "H2x")]
    rule_rows = [
        ["Classe", "Intervalle de magnitude", "Rayon simulé"],
        ["Modéré", "M inférieur à 4", "5 km"],
        ["Élevé", "de 4 à moins de 5", "10 km"],
        ["Fort", "de 5 à moins de 6", "25 km"],
        ["Très fort", "M supérieur ou égal à 6", "50 km"],
    ]
    story += [data_table(rule_rows, [48 * mm, 69 * mm, 57 * mm], font=8)]
    story += [P("Pour chaque séisme, le point est transformé en EPSG:32629, ST_Buffer est exécuté avec le rayon en mètres, puis le polygone est transformé en EPSG:4326 pour le stockage et l’affichage. Le rayon est centralisé dans app.regles_risque afin de rester explicite et modifiable.")]
    story += [P("Étape 4 - Inclusion, aire et dénombrement", "H2x")]
    story += [Preformatted("ST_Within(etablissement.geom, zone.geom)\nST_Area(ST_Transform(zone.geom, 32629)) / 1000000.0", styles["CodeX"])]
    story += [P("ST_Within détermine si le point de l’établissement se situe à l’intérieur du polygone. Le décompte est réalisé séparément pour chaque séisme; une même structure peut donc générer plusieurs relations d’exposition si elle se trouve dans plusieurs zones. L’aire est calculée en mètres carrés dans le SCR projeté puis convertie en kilomètres carrés.")]
    story += [callout("Un point strictement sur la limite peut ne pas satisfaire ST_Within; le choix du prédicat topologique fait partie de la définition de l’analyse.", background=PALE), PageBreak()]

    story += [P("5. Architecture applicative et flux", "H1x")]
    story += [P("Le système sépare les responsabilités. Python acquiert et valide les sources; PostgreSQL/PostGIS stocke les données et calcule les zones; Kafka transporte un événement sismique; le consommateur valide et persiste cet événement; Spark SQL lit ensuite le catalogue par JDBC et produit des indicateurs annuels; QGIS interroge les couches spatiales PostGIS pour la visualisation.")]
    arch_rows = [
        ["Composant", "Responsabilité", "Éléments concrets"],
        ["USGS / Overpass", "Acquisition", "CSV d’événements et objets OSM"],
        ["Python", "Import et orchestration", "Staging, validation, commande CLI"],
        ["PostgreSQL 18 + PostGIS 3.7", "Persistance et calcul spatial", "Tables, fonction de buffer, vues, GiST"],
        ["Apache Kafka 4.4", "Transport événementiel", "seismic.events et topic de DLQ"],
        ["Apache Spark 4.3", "Agrégation batch", "DataFrame JDBC; synthèse annuelle qualité/magnitude"],
        ["QGIS 3.40.11", "Exploration cartographique", "6 couches analytiques, 4 SIMULATED dédiées et 3 couches de contexte"],
    ]
    story += [data_table(arch_rows, [43 * mm, 53 * mm, 78 * mm], font=7.3)]
    story += [P("Flux Kafka", "H2x")]
    story += [P("Pour rendre ce flux visible sur la carte, une commande dédiée envoie un événement explicitement synthétique : identifiant stable SIMULATED-MARRAKECH-KAFKA-DEMO, magnitude 5,5, coordonnées proches de Marrakech et source_type=SIMULATED. Le Consumer attend cet identifiant précis, l’enregistre et recalcule le buffer dans PostGIS. Les imports USGS restent marqués USGS; les vues et couches QGIS filtrent les deux types séparément. Le script scripts/demo_kafka_simulated.ps1 automatise la publication, la consommation et la régénération de la carte. Une relance met à jour le même identifiant au lieu d’ajouter un nouveau séisme.")]
    story += [P("Un producteur complémentaire surveille les séismes réels récents : watch-usgs interroge périodiquement l’API FDSN USGS au format GeoJSON dans l’emprise configurée, publie chaque séisme dans Kafka, puis le Consumer le persiste et calcule sa zone. C’est un polling régulier, pas une connexion push. La commande demo-usgs permet un essai borné par une période et un maximum d’événements; l’import historique batch reste un chemin direct séparé.")]
    story += [P("La commande demo-random publie plusieurs événements SIMULATED reproductibles selon une graine. Ils restent dans l’emprise Al Haouz–Marrakech où les établissements OSM ont été importés; les disperser sur tout le Maroc sans importer la couverture OSM nationale rendrait les comptages incomplets.")]
    flow_rows = [
        [P("1. Producer", "Calloutx"), P("2. Topic", "Calloutx"), P("3. Consumer", "Calloutx"), P("4. PostGIS", "Calloutx")],
        [P("Sélectionne le dernier séisme importé et publie un JSON versionné.", "Smallx"), P("seismic.events transporte le message; les clés facilitent le suivi.", "Smallx"), P("Valide le schéma, réalise un upsert idempotent et acquitte après écriture.", "Smallx"), P("Met à jour le séisme et recalcule la zone associée.", "Smallx")],
    ]
    ft = Table(flow_rows, colWidths=[43.5 * mm] * 4)
    ft.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), PALE_BLUE),
        ("GRID", (0, 0), (-1, -1), 0.5, LINE),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 6), ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    story += [ft, Spacer(1, 5 * mm)]
    story += [P("Les messages non conformes sont publiés dans seismic.events.dead-letter avec la cause d’échec et le contenu brut. Un essai d’intégration a vérifié ce chemin. La consommation est limitée à un message pour la démonstration; elle peut aussi rester active en mode écoute.")]
    story += [P("Flux de synthèse Spark", "H2x")]
    story += [P("Spark n’est pas ajouté pour recalculer les opérations GIS déjà réalisées par PostGIS. Le job scripts/spark_annual_summary.py lit la table app.seismes en JDBC, construit un DataFrame, dérive l’année UTC, groupe les événements et calcule les volumes, contrôles de validité, profondeurs absentes, magnitude moyenne et maximum. Il remplace uniquement sa propre table app.spark_statistiques_annuelles et écrit aussi un CSV. Le lancement est facultatif via scripts/spark_summary.ps1; l’image Spark officielle et le pilote JDBC sont nécessaires. Le flux n’est pas incorporé à demo.ps1 pour éviter de télécharger et démarrer un moteur lourd à chaque démonstration.")]
    story += [callout("Sur le jeu actuel, 16 lignes deviennent 8 groupes annuels. Cette taille est trop petite pour démontrer un gain de vitesse : Spark apporte ici une méthode de traitement extensible et un objet d’étude pédagogique, tandis que PostGIS demeure responsable de ST_Within et ST_Area.", background=PALE)]
    story += [P("Déploiement local", "H2x")]
    story += [P("Docker Compose isole la base et Kafka des services locaux préexistants. Les commandes PowerShell start.ps1 et demo.ps1 préparent le schéma, importent les sources, publient un événement, consomment le message et affichent les statistiques. Spark est lancé séparément et à la demande avec spark_summary.ps1; son conteneur lit PostGIS sur le réseau Compose. Les versions vérifiées sont PostgreSQL 18.7/PostGIS 3.7, Kafka native 4.4, Spark 4.3 et QGIS 3.40.11. Kafka native et Spark en mode local sont réservés au développement et aux essais, pas présentés comme un cluster de production.")]
    story += [PageBreak()]

    story += [P("6. Résultats, interprétation et limites", "H1x")]
    result_rows = [
        ["Indicateur", "Valeur observée", "Interprétation"],
        ["Événements USGS", "16", "Événements importés dans l’emprise et la période configurées"],
        ["Équipements OSM", "280 (247 écoles; 33 hôpitaux)", "Objets retournés et validés à la date d’exécution"],
        ["Séisme de référence", "8 septembre 2023; M 6,8", "Événement USGS us7000kufc, lieu indiqué : Al Haouz"],
        ["Zone de référence", "50 km; 7 803,61 km²", "Buffer théorique calculé en projection métrique"],
        ["Établissements — événement USGS M6,8", "22 écoles; 4 hôpitaux", "Zone pédagogique de 50 km; ST_Within"],
        ["Démo fixe SIMULATED M5,5", "149 écoles; 22 hôpitaux", "Zone de 25 km près de Marrakech; distinct du catalogue USGS"],
        ["5 démos SIMULATED aléatoires", "19 relations école; 1 relation hôpital", "Graine 42; événements dans l’emprise Al Haouz–Marrakech"],
        ["Toutes les zones calculées", "191 relations école; 27 relations hôpital", "Relations USGS + SIMULATED, pas nécessairement des établissements uniques"],
        ["Synthèse Spark", "16 événements regroupés sur 8 années; 0 invalide; 0 profondeur absente", "Agrégation Spark SQL lue depuis PostGIS et enregistrée dans une table dérivée"],
    ]
    story += [data_table(result_rows, [43 * mm, 52 * mm, 76 * mm], font=7.2)]
    story += [P("Lecture des résultats", "H2x")]
    story += [P("Pour le séisme USGS de M6,8, le buffer pédagogique de 50 km compte 22 écoles et 4 hôpitaux. La démo fixe Kafka M5,5 près de Marrakech donne 1 950,90 km², 149 écoles et 22 hôpitaux. Cinq simulations reproductibles supplémentaires (graine 42), réparties dans l’emprise OSM, totalisent 19 expositions d’écoles et une d’hôpital. Ces nombres décrivent des relations d’inclusion géométrique à l’intérieur de cercles pédagogiques, pas des dommages observés ni des établissements uniques à l’échelle nationale.")]
    story += [P("Limites à expliquer", "H2x")]
    story += [bullet("Les rayons 5, 10, 25 et 50 km sont des seuils de scénario définis pour le projet, et non des distances réglementaires ou des isosurfaces physiques."),
              bullet("Un buffer circulaire ignore profondeur, mécanisme de rupture, sols, effets de site, vulnérabilité des bâtiments et normes parasismiques."),
              bullet("La couverture et les attributs OpenStreetMap varient; certains noms ou catégories peuvent être absents ou imparfaits."),
              bullet("L’emprise est rectangulaire et choisie pour le cas d’étude; elle ne constitue pas une région administrative."),
              bullet("Les couches montrent des points OSM et des points représentatifs pour les chemins/relations, pas les emprises réelles des bâtiments.")]
    story += [callout("Conclusion prudente : l’application démontre une méthode reproductible de croisement spatial. Elle identifie des structures situées dans un scénario tampon, sans conclure qu’elles ont été endommagées ou qu’elles sont réellement en danger."), PageBreak()]

    story += [P("7. Ouvrir et présenter la carte dans QGIS", "H1x")]
    story += [P("Oui, la carte est visible dans QGIS. Le projet contient six couches analytiques PostGIS, quatre couches dédiées au scénario SIMULATED et trois couches de contexte cartographique. Une mise en page intégrée juxtapose le détail du risque et une carte nationale nommant 26 villes. Pour voir la démo Kafka, ouvrir Carte_risque_sismique.qgz après exécution de demo_kafka_simulated.ps1; l’aperçu PNG permet aussi de voir la composition sans ouvrir QGIS.")]
    story += [P("Couches à montrer", "H2x")]
    layer_rows = [
        ["Couche", "Ce qu’elle montre", "Symbole"],
        ["Séismes USGS", "Épicentres et attributs de magnitude/date", "Cercle foncé"],
        ["Zones d’impact simulées", "Polygones classés selon le niveau", "Jaune, orange, rouge ou bordeaux"],
        ["Écoles OSM / Hôpitaux OSM", "Tous les établissements importés", "Triangle bleu / croix verte"],
        ["Écoles exposées / Hôpitaux exposés", "Établissements dans au moins une zone", "Triangle rouge / croix rouge"],
        ["Frontières régionales", "Maroc et pays voisins selon Natural Earth", "Polygones différenciés et frontières tracées"],
        ["Villes marocaines", "26 lieux sélectionnés dans Natural Earth", "Points et noms sur la carte nationale"],
        ["Emprise étudiée", "Rectangle Al Haouz-Marrakech", "Contour rouge pointillé"],
    ]
    story += [data_table(layer_rows, [55 * mm, 77 * mm, 39 * mm], font=7.7)]
    story += [P("Déroulé de démonstration en 90 secondes", "H2x")]
    story += [bullet("Ouvrir le fichier .qgz et attendre que les couches PostGIS se chargent. Le canevas montre alors le Maroc et le rectangle rouge de l’emprise."),
              bullet("Dans le panneau Couches, activer ou désactiver séparément les deux couches rouges pour montrer le croisement."),
              bullet("Ouvrir Projet > Mises en page > Carte du Maroc - risque sismique pour montrer côte à côte l’emplacement national et l’analyse locale."),
              bullet("Cliquer sur une zone avec l’outil Identifier pour montrer magnitude, niveau et rayon; les noms des événements restent consultables dans la table attributaire."),
              bullet("Ouvrir la table de la couche d’exposition et montrer l’identifiant du séisme lié à l’établissement."),
              bullet("Montrer le scénario USGS M6,8 puis la démo Kafka SIMULATED M5,5 : cercle de 25 km, 1 950,90 km², 149 écoles et 22 hôpitaux.")]
    story += [P("Si les couches affichent un triangle rouge ou une source non disponible", "H2x")]
    story += [P("Vérifier d’abord que Docker Desktop est démarré et que les services PostGIS/Kafka sont actifs via .\\scripts\\start.ps1. Le fichier local .env configure la connexion à la base; le projet QGIS a été construit avec ces paramètres. Sur une autre machine ou après changement du port/mot de passe, lancer scripts\\build_qgis_project.py avec Python QGIS pour régénérer les sources. Garder le fichier .env privé; éviter de distribuer un projet QGIS contenant une connexion locale enregistrée. Le fond de carte Natural Earth et le rectangle d’emprise sont des fichiers GeoJSON livrés dans qgis/data; ils ne sont pas interrogés à nouveau à l’ouverture.")]
    story += [callout("Dans le panneau Couches, l’ordre de dessin est réglé pour placer les établissements exposés en rouge au-dessus des symboles généraux."), PageBreak()]

    story += [P("8. Trame académique pour la soutenance", "H1x")]
    story += [P("Texte oral proposé - environ 4 à 5 minutes. Le lire plusieurs fois puis le reformuler naturellement; il ne faut pas réciter les commandes sans expliquer leur rôle.", "BodyLeft")]
    speech = [
        "Bonjour Madame. Je vais vous présenter mon projet de carte de risque sismique, conçu comme une application d’analyse spatiale avec PostgreSQL/PostGIS et QGIS. L’objectif est de croiser les séismes du catalogue USGS avec des écoles et des hôpitaux issus d’OpenStreetMap afin de compter les établissements contenus dans des zones tampons définies autour des événements.",
        "J’ai choisi l’emprise Al Haouz-Marrakech pour étudier le séisme du 8 septembre 2023. Les données sismiques comprennent notamment l’identifiant, la date, la magnitude, la profondeur et les coordonnées. Les données OpenStreetMap recensent les écoles et les hôpitaux présents dans l’emprise. À l’import, les réponses sont contrôlées puis chargées par lots dans des tables temporaires avant leur insertion dans les tables métier.",
        "Le modèle distingue les séismes, les écoles, les hôpitaux, les règles de risque et les zones calculées. Les coordonnées d’origine sont conservées en EPSG:4326. Je construis les points avec ST_MakePoint en passant la longitude puis la latitude et j’attribue le SRID 4326 avec ST_SetSRID. Pour obtenir des distances en mètres, je transforme les points en EPSG:32629. Cette distinction est importante : ST_SetSRID décrit le système de coordonnées, tandis que ST_Transform convertit réellement les coordonnées.",
        "Les rayons de 5, 10, 25 et 50 kilomètres sont des paramètres pédagogiques associés à des intervalles de magnitude. Je calcule chaque zone avec ST_Buffer dans le système projeté, puis je la transforme en EPSG:4326 pour la stocker et la cartographier. Ensuite, ST_Within vérifie quels points d’école ou d’hôpital sont contenus dans chaque polygone. ST_Area, après projection métrique, calcule la superficie de la zone en kilomètres carrés. Des index GiST accélèrent les opérations spatiales.",
        "L’application comporte un flux Kafka pour traiter les événements sismiques. Le producteur watch-usgs interroge périodiquement l’API USGS GeoJSON dans l’emprise étudiée, publie les séismes réels récents, et le Consumer valide puis enregistre chaque événement avant le recalcul PostGIS. Il s’agit de polling, pas d’un abonnement push. Pour une démonstration contrôlée, je publie aussi un séisme M5,5 près de Marrakech explicitement étiqueté SIMULATED; la carte distingue ces scénarios des données USGS. demo-random permet enfin d’afficher plusieurs séismes simulés avec une graine reproductible. Les messages mal formés sont isolés dans un topic de rejet.",
        "Le catalogue comprend 16 séismes USGS, un événement Kafka SIMULATED fixe et cinq scénarios SIMULATED reproductibles, ainsi que 247 écoles et 33 hôpitaux OSM dans l’emprise étudiée. Pour le séisme USGS de magnitude 6,8, le rayon pédagogique est de 50 kilomètres et la surface de 7 803,61 kilomètres carrés; la zone compte 22 écoles et 4 hôpitaux. Le scénario Kafka M5,5 près de Marrakech crée un cercle de 25 kilomètres, 1 950,90 kilomètres carrés, 149 écoles et 22 hôpitaux exposés géométriquement. Les cinq simulations à graine 42 produisent en plus 19 expositions d’écoles et une d’hôpital. Il s’agit de simulations explicitement séparées des observations USGS et non d’une prédiction de dégâts.",
        "La principale limite est que les rayons sont des hypothèses pédagogiques et non un modèle scientifique de propagation ou de vulnérabilité. La précision dépend aussi de la complétude d’OpenStreetMap. En conclusion, le projet met en pratique l’import spatial, les SCR, les buffers, les relations topologiques, les mesures et la visualisation QGIS dans une chaîne reproductible."
    ]
    for paragraph in speech:
        story.append(P(paragraph, "Oralx"))
    story += [PageBreak()]

    story += [P("9. Justification détaillée des choix techniques", "H1x")]
    story += [P("9.1 Pourquoi ST_Within, et où est-elle utilisée ?", "H2x")]
    story += [P("La consigne du sujet demande de compter les établissements situés dans une zone. Dans le modèle, les écoles et hôpitaux sont des points et chaque zone de risque est un polygone; ST_Within(point, polygone) exprime exactement cette relation topologique. La fonction est exécutée dans PostGIS, pas dans une boucle Python, afin que le moteur de base rapproche ensemblistement les couches.")]
    story += [Preformatted("-- Vue des écoles exposées, db/001_schema.sql\nFROM app.zones_risque z\nJOIN app.ecoles e ON ST_Within(e.geom, z.geom)\n\n-- La même relation est utilisée pour les hôpitaux et les statistiques.", styles["CodeX"])]
    story += [P("Dans db/001_schema.sql, ST_Within apparaît dans app.ecoles_exposees, app.hopitaux_exposes et app.statistiques_zones. Les vues d’exposition construisent un identifiant du couple événement-établissement (usgs_id + osm_key). Ainsi, une école située dans deux zones produit deux relations d’exposition; les statistiques décrivent ces relations par séisme et non un total de personnes ou de bâtiments endommagés.")]
    story += [P("Pourquoi pas ST_Intersects ? ST_Intersects répond à la question plus large : les deux géométries ont-elles au moins un point commun ? Une école dont le point tombe seulement sur le contour de la zone intersecte le polygone, mais n’est pas strictement à l’intérieur au sens de ST_Within. Pour cette analyse, la frontière seule n’est pas comptée. Si la règle de gestion exigeait d’inclure la frontière, il faudrait choisir un prédicat plus inclusif tel que ST_Covers(zone.geom, etablissement.geom), puis documenter ce changement.")]
    story += [callout("La fonction choisie suit donc la question formulée et la consigne du sujet. Le prédicat topologique définit le sens exact d’« exposé » dans cette simulation; il ne définit pas un dommage observé."), Spacer(1, 3 * mm)]

    story += [P("9.2 Pourquoi ST_Buffer et pourquoi une projection métrique ?", "H2x")]
    story += [P("ST_Buffer construit un polygone autour du point d’un séisme. Pour une géométrie de type geometry, la distance est exprimée dans l’unité du système de coordonnées. En EPSG:4326, cette unité est le degré; 50 000 ne signifierait donc pas 50 kilomètres. Le code transforme d’abord le point en UTM zone 29 nord, EPSG:32629, qui exprime ici les coordonnées en mètres, puis appelle ST_Buffer avec le rayon_m défini dans app.regles_risque.")]
    story += [Preformatted("ST_Transform(\n    ST_Buffer(ST_Transform(v_geom, 32629), v_radius),\n    4326\n)", styles["CodeX"])]
    story += [P("La fonction app.refresh_risk_zone réalise cette opération et enregistre un polygone par usgs_id dans app.zones_risque. Une clé primaire sur usgs_id et ON CONFLICT rendent le recalcul répétable. Après calcul métrique, le polygone est transformé en EPSG:4326 pour son stockage et sa compatibilité avec les autres couches géographiques.")]
    story += [P("Les seuils 5, 10, 25 et 50 km sont entièrement des paramètres de scénario. Ils servent à illustrer un traitement dépendant de la magnitude et ne sont issus ni d’une norme sismique ni d’une loi physique. Le buffer PostGIS approxime un cercle par un polygone; sa surface peut donc différer légèrement de pi fois le rayon au carré.")]

    story += [PageBreak(), P("9.3 Pourquoi ST_Area, ST_MakePoint, ST_SetSRID et ST_Transform ?", "H2x")]
    story += [P("Les lignes USGS et OSM fournissent des coordonnées longitude/latitude. ST_MakePoint(longitude, latitude) construit le point dans l’ordre X/Y attendu. ST_SetSRID(..., 4326) dit que les valeurs sont référencées en WGS84; cette attribution ne change pas les valeurs numériques. ST_Transform(..., 32629), au contraire, convertit réellement les coordonnées dans le SCR projeté pour calculer les distances et surfaces.")]
    story += [Preformatted("ST_SetSRID(ST_MakePoint(longitude, latitude), 4326)\nST_Area(ST_Transform(zone.geom, 32629)) / 1000000.0", styles["CodeX"])]
    story += [P("ST_Area appliqué directement à un polygon geometry utilise des unités carrées liées au SRID. Le projet transforme donc le polygone en EPSG:32629 pour obtenir des mètres carrés, puis divise par 1 000 000 afin d’afficher des kilomètres carrés. Pour le séisme M6,8, le résultat calculé est 7 803,61 km². La surface décrit le polygone produit par le scénario; elle ne décrit pas une zone de dommages constatés.")]
    story += [P("Les géométries de séismes et d’établissements restent en EPSG:4326 pour l’échange des données et la carte. Cette séparation entre SCR de stockage et SCR de calcul reprend la méthode du cours. Les opérations spatiales rapprochées exigent des SRID compatibles.")]
    story += [PageBreak()]

    story += [P("9.4 Pourquoi les imports en lots et les index GiST ?", "H1x")]
    story += [P("Les importeurs Python ne font pas un INSERT individuel pour chaque ligne. Ils créent une table temporaire de staging, transfèrent en une opération les colonnes attributaires avec COPY FROM STDIN, puis insèrent les géométries validées dans les tables définitives. Le sujet montre notamment la commande psql \\copy; l’application implémente le même principe de copie côté client avec psycopg, plutôt que d’exécuter littéralement \\copy dans le script.")]
    story += [P("Cette séparation facilite le chargement volumineux, centralise la construction des points par PostGIS, garde les tables métier cohérentes et permet de relancer l’import. Les identifiants source sont des clés; ON CONFLICT met à jour une ligne connue au lieu d’en créer un double. Des contraintes vérifient les plages longitude/latitude, la magnitude et la validité géométrique.")]
    story += [P("Les index GiST créés sur les colonnes geom des événements, écoles, hôpitaux et zones sont des index spatiaux. Les fonctions topologiques compatibles peuvent utiliser d’abord une comparaison de boîtes englobantes pour réduire les candidats, puis vérifier précisément la relation. L’index ne modifie pas le résultat; il accélère la recherche quand les tables augmentent.")]

    story += [P("9.5 Pourquoi Kafka ? Quelle est la limite de la démonstration ?", "H2x")]
    story += [P("Kafka est inclus pour montrer un flux événementiel découplé entre la sélection d’un événement et son traitement en base. Le Producer et le Consumer sont distincts; une application de réception peut donc évoluer indépendamment du calcul spatial. Pour un petit fichier historique traité une fois, Kafka n’est pas nécessaire : PostgreSQL/PostGIS suffit. Le justifier ainsi est plus rigoureux que d’affirmer qu’il est indispensable à un simple buffer.")]
    kafka_rows = [
        ["Étape", "Ce que fait exactement le code", "Pourquoi"],
        ["Topics", "ensure_topics crée seismic.events et seismic.events.dead-letter si nécessaire.", "Séparer le flux valide des messages rejetés."],
        ["Producer", "publish_latest rejoue un séisme chargé; watch_usgs interroge les événements GeoJSON récents et les publie avec event_id comme clé.", "Illustrer la publication événementielle et l’idempotence."],
        ["Contrat JSON", "schema_version=1, type earthquake.detected, id, date avec fuseau, magnitude, profondeur, longitude, latitude.", "Versionner l’interface et vérifier les champs/bornes."],
        ["Consumer", "poll lit le topic; validate_event vérifie le message; _persist_event fait un upsert et appelle app.refresh_risk_zone.", "Rendre la consommation répétable et déclencher le traitement spatial."],
        ["Acquittement", "Auto-commit désactivé; offset validé après le traitement base réussi.", "Ne pas acquitter avant l’écriture PostGIS."],
        ["DLQ", "JSON invalide/non conforme envoyé dans seismic.events.dead-letter avec erreur et contenu brut.", "Isoler le message pour diagnostic sans bloquer tout le flux."],
    ]
    story += [data_table(kafka_rows, [26 * mm, 91 * mm, 51 * mm], font=7.0)]
    story += [P("publish-latest republie un événement réel déjà importé pour vérifier l’idempotence. watch-usgs fournit maintenant la surveillance USGS par polling GeoJSON, avec publication Kafka et traitement par le Consumer. demo-simulated donne un scénario M5,5 contrôlé; demo-random ajoute plusieurs événements reproductibles. Tous les objets simulés sont marqués SIMULATED et filtrés dans des couches QGIS distinctes. Les comptes décrivent des inclusions dans les zones et les établissements OSM connus, pas des dégâts observés.")]
    story += [P("Le broker Docker est un seul nœud local, un seul partitionnement simple et une réplication à 1. Cette configuration suffit pour un ordinateur de développement et les essais de bout en bout; elle n’apporte ni haute disponibilité ni garantie de production. La raison pédagogique est de vérifier les rôles Producer, broker, Consumer, validation, acquittement et DLQ sans complexifier l’infrastructure.")]
    story += [PageBreak()]

    story += [P("9.6 Où se trouve chaque fonction dans le projet ?", "H1x")]
    code_rows = [
        ["Fichier", "Rôle à expliquer"],
        ["seismic_risk/data_sources.py", "Requêtes USGS CSV/GeoJSON et Overpass JSON; validation et normalisation des coordonnées/attributs."],
        ["seismic_risk/importers.py", "Staging temporaire, COPY FROM STDIN, insertion idempotente et extraction des statistiques."],
        ["db/001_schema.sql", "Tables, contraintes, règles de rayon, index GiST, app.refresh_risk_zone, vues d’exposition/statistiques et ST_Within."],
        ["seismic_risk/message_schema.py", "Contrat JSON version 1 et vérification des champs, types, fuseaux horaires et limites."],
        ["seismic_risk/kafka_flow.py", "Producer USGS GeoJSON par polling, scénarios SIMULATED, Consumer, upsert, recalcul PostGIS et DLQ."],
        ["scripts/demo_kafka_simulated.ps1", "Démo reproductible : événement SIMULATED, consommation Kafka, rebuild et aperçu QGIS."],
        ["scripts/demo_kafka_usgs.ps1", "Événements récents réels USGS passés par Kafka, puis projet QGIS régénéré."],
        ["scripts/demo_kafka_random.ps1", "Plusieurs événements synthétiques reproductibles, puis actualisation QGIS."],
        ["scripts/spark_annual_summary.py", "Lecture JDBC de app.seismes, DataFrame Spark SQL, agrégation annuelle, table dérivée et export CSV."],
        ["scripts/spark_summary.ps1", "Démarrage contrôlé des services puis exécution à la demande du job Spark Compose."],
        ["seismic_risk/cli.py", "Imports, demo-usgs, watch-usgs, demo-random, publish-latest, consume, health et stats."],
        ["scripts/build_qgis_project.py", "Couches PostGIS, symboles, couches contextuelles, mise en page Maroc + zoom régional."],
        ["scripts/prepare_morocco_context.py", "Préparation locale des frontières Natural Earth, des 26 villes marocaines et du rectangle d’étude."],
        ["docker-compose.yml", "Base PostGIS, broker Kafka et job Spark optionnel (profil analytics)."],
        ["scripts/demo.ps1", "Orchestration complète de la démonstration depuis PowerShell."],
    ]
    story += [data_table(code_rows, [58 * mm, 110 * mm], font=7.2)]
    story += [P("Ordre reproductible de démonstration", "H2x")]
    story += [Preformatted(".\\scripts\\start.ps1\n.\\scripts\\demo.ps1", styles["CodeX"])]
    story += [P("start.ps1 démarre les services Compose, attend leurs healthchecks et applique le schéma SQL idempotent. demo.ps1 lance ensuite l’import USGS, l’import OSM, la publication Kafka, la consommation d’un message et l’affichage des statistiques. La mise en page QGIS se régénère avec Python installé par QGIS à l’aide de scripts/build_qgis_project.py. Aucun mot de passe ne doit être copié dans un rapport remis au professeur.")]
    story += [P("Commande facultative Spark", "H2x")]
    story += [Preformatted(".\\scripts\\spark_summary.ps1", styles["CodeX"])]
    story += [P("Cette commande ne relance pas l’import USGS : elle suppose que des séismes existent déjà dans app.seismes. Pour afficher sa sortie, consulter la table app.spark_statistiques_annuelles ou le dossier data/spark/annual_summary.")]
    story += [callout("Formule simple à retenir : les sources donnent les objets; PostGIS définit et calcule le croisement; Kafka transporte un événement; Spark agrège un catalogue plus grand; QGIS rend les résultats spatiaux lisibles."), PageBreak()]

    story += [P("10. Questions possibles du professeur", "H1x")]
    qa = [
        ("Pourquoi utiliser PostGIS ?", "Il permet de stocker les géométries avec leurs SRID, d’indexer les colonnes spatiales avec GiST et d’exécuter les fonctions d’analyse au plus près des données."),
        ("Quelle est la différence entre ST_SetSRID et ST_Transform ?", "ST_SetSRID attribue l’identifiant d’un système à des coordonnées existantes; ST_Transform convertit les coordonnées vers un autre système. L’un ne remplace pas l’autre."),
        ("Pourquoi EPSG:32629 pour le buffer ?", "Le buffer géométrique utilise les unités du SCR. Une projection UTM adaptée à l’emprise exprime les coordonnées en mètres, ce qui rend le rayon demandé interprétable."),
        ("Pourquoi ST_Within plutôt que ST_Intersects ?", "ST_Within correspond à un point à l’intérieur du polygone; un point qui touche uniquement le bord est exclu. ST_Intersects est plus large et accepte une géométrie qui a simplement un point commun avec la zone."),
        ("Kafka sert-il à quelque chose de visible ?", "Oui. watch-usgs publie des événements réels récents par polling GeoJSON; demo-simulated et demo-random permettent aussi une démonstration reproductible. Le Consumer persiste les événements et PostGIS recalcule les zones."),
        ("Est-ce du temps réel ?", "Le producteur interroge régulièrement l’API USGS et envoie les nouveaux résultats à Kafka; techniquement c’est du polling quasi temps réel, pas un flux push. La zone et la magnitude minimale dépendent de l’emprise et de la configuration choisies."),
        ("Pourquoi le scénario aléatoire n’est-il pas dispersé dans tout le Maroc ?", "La couverture actuelle des établissements OSM est l’emprise Al Haouz–Marrakech. Les scénarios aléatoires restent dans cette zone pour que les comptages soient interprétables. Une analyse nationale exige d’importer d’abord les établissements nationaux."),
        ("Pourquoi Spark ? Est-ce que cela accélère le projet ?", "Spark SQL illustre l’agrégation distribuée des événements par année et produit des indicateurs de qualité. Sur 16 séismes, Spark ne rend pas le calcul plus rapide et ajoute du coût de démarrage; son intérêt est pédagogique et pour l’évolution vers de gros volumes. Il ne remplace pas PostGIS pour ST_Within, les buffers ou les surfaces."),
        ("Les 26 expositions signifient-elles 26 bâtiments endommagés ?", "Non. Il s’agit de relations spatiales entre des établissements cartographiés et une zone tampon théorique. Cela ne fournit aucune observation de dommages."),
        ("Pourquoi le total d’écoles est-il 23 pour toutes les zones ?", "Le comptage porte sur les couples événement-établissement. Une école peut apparaître dans plusieurs zones; le total relationnel n’est pas le nombre d’écoles distinctes."),
        ("Comment améliorer le modèle ?", "Remplacer les seuils simplifiés par une source d’aléa reconnue, intégrer la profondeur et les effets de site, obtenir des empreintes et données de vulnérabilité fiables, puis valider les résultats avec des observations indépendantes."),
    ]
    for q, a in qa:
        story.append(KeepTogether([P(q, "H2x"), P(a, "BodyLeft")]))
    story += [PageBreak(), P("Bibliographie et traçabilité", "H1x")]
    refs = [
        "[1] USGS, FDSN Event Web Service, documentation et paramètres de requête CSV/GeoJSON : https://earthquake.usgs.gov/fdsnws/event/1/ .",
        "[2] OpenStreetMap Wiki, Overpass API et Overpass QL : https://wiki.openstreetmap.org/wiki/Overpass_API/Overpass_QL . Données OSM sous licence ODbL; attribution recommandée : © OpenStreetMap contributors.",
        "[3] PostGIS Documentation : ST_Buffer, ST_Within, ST_Intersects, ST_Covers, ST_Area, ST_Transform et ST_SetSRID : https://postgis.net/docs/ .",
        "[4] Apache Kafka Documentation, Docker images; l’image native est indiquée pour le développement et les essais locaux : https://kafka.apache.org/44/getting-started/ .",
        "[5] Apache Spark 4.3, PySpark et source JDBC pour Spark SQL : https://spark.apache.org/docs/latest/ et https://spark.apache.org/docs/latest/sql-data-sources-jdbc.html .",
        "[6] Natural Earth, couches Admin 0 - Countries et Populated Places, 1:10m, version 5.1.1. Les frontières sont une représentation cartographique, non une délimitation juridique : https://www.naturalearthdata.com/downloads/10m-cultural-vectors/ .",
        "[7] Cours fourni par l’enseignante, Cours spatial DB, partie 3, support PDF transmis par l’étudiante. Référence pédagogique pour les géométries, SRID, import, transformations, prédicats spatiaux, mesures, index et QGIS.",
        "[8] Sujet fourni en image : carte de risques sismiques, croisement USGS/OSM, zones tampons, ST_Within, ST_Area et comptage des établissements exposés.",
    ]
    story += [P(ref, "Smallx") for ref in refs]
    story += [Spacer(1, 3 * mm), callout("Vérifications réalisées : 17 tests unitaires réussis; un événement USGS GeoJSON historique publié via Kafka puis consommé dans PostGIS; démo SIMULATED fixe (149 écoles, 22 hôpitaux) et cinq événements reproductibles (19 expositions école, 1 hôpital) dans des couches séparées; job Spark JDBC et export CSV disponibles; projet QGIS regénéré avec 13 couches analytiques/contextuelles et carte nationale/régionale avec villes et frontières.")]
    return story


def main() -> None:
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    doc = SimpleDocTemplate(
        str(OUTPUT), pagesize=A4,
        rightMargin=18 * mm, leftMargin=18 * mm,
        topMargin=19 * mm, bottomMargin=17 * mm,
        title="Analyse spatiale des risques sismiques - rapport et soutenance",
        author="Projet académique de bases de données spatiales",
        subject="Méthodologie, résultats, QGIS et guide de soutenance",
    )
    doc.build(build_story(), onFirstPage=cover_page, onLaterPages=later_page)
    print(f"Rapport PDF créé: {OUTPUT}")


if __name__ == "__main__":
    main()

