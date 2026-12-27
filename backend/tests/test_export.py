"""Export Excel des fiches et droit exporter_fiches."""

import asyncio
import contextlib
import io
import os
import stat
import tempfile
import zipfile
from datetime import date, datetime, timezone
from pathlib import Path
from xml.etree import ElementTree

import pytest
from fastapi.testclient import TestClient

from app.connecteurs import VariableSource
from app.main import app
from app.models.controles import Controle, Decision, Evaluation
from app.models.enquetes import TOUS_LES_DROITS, Niveau, StatutEnquete
from app.services import export
from app.services.variables import choisir_importantes, enregistrer_variables, lister_variables
from tests.fabriques import (
    ADMIN_URL, admin, enquete, entetes, membre, niveau, soumission, url,
)
from tests.test_migration import alembic

client = TestClient(app)

NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}


def lire_classeur(contenu: bytes):
    """(lignes {colonne: texte}, XML de la feuille, noms des fichiers du classeur)."""
    with zipfile.ZipFile(io.BytesIO(contenu)) as archive:
        noms = archive.namelist()
        xml = archive.read("xl/worksheets/sheet1.xml").decode()
        partages = []
        if "xl/sharedStrings.xml" in noms:
            racine = ElementTree.fromstring(archive.read("xl/sharedStrings.xml"))
            partages = [
                "".join(t.text or "" for t in si.iter(f"{{{NS['m']}}}t"))
                for si in racine.findall("m:si", NS)
            ]
    lignes = []
    for ligne in ElementTree.fromstring(xml).iterfind(".//m:row", NS):
        cellules = {}
        for cellule in ligne.findall("m:c", NS):
            colonne = cellule.get("r").rstrip("0123456789")
            if cellule.get("t") == "s":
                cellules[colonne] = partages[int(cellule.find("m:v", NS).text)]
            else:
                # Seule autre écriture attendue : un texte dans la cellule.
                assert cellule.get("t") == "inlineStr"
                cellules[colonne] = "".join(
                    t.text or "" for t in cellule.iter(f"{{{NS['m']}}}t")
                )
        lignes.append(cellules)
    return lignes, xml, noms


def fiches(reponse) -> list:
    """Une ligne par fiche, {titre: texte}."""
    assert reponse.status_code == 200, reponse.text
    lignes = lire_classeur(reponse.content)[0]
    titres = lignes[0]
    return [{titres[c]: ligne.get(c, "") for c in titres} for ligne in lignes[1:]]


VARIABLES = [
    VariableSource("sexe", "Sexe", "liste", [("01", "Homme"), ("02", "Femme")]),
    VariableSource("code", "Code", "texte"),
    VariableSource("note", "Note", "texte"),
    VariableSource("biens", "Biens", "choix_multiple", [("A", "Radio")], repetee=True),
]


@pytest.fixture
def base(db):
    """principale > chef > agent, et principale > autre."""
    objet = enquete(db, niveaux=3)
    principale = membre(db, objet, "principale", 1)
    chef = membre(db, objet, "chef", 2, principale, droits=["exporter_fiches"])
    agent = membre(db, objet, "agent", 3, chef, droits=["collecter"], code_agent="007")
    autre = membre(db, objet, "autre", 2, principale)
    enregistrer_variables(db, objet, VARIABLES)
    ids = {v.nom_source: v.id for v in lister_variables(db, objet.id)}
    choisir_importantes(db, objet, [ids[n] for n in ["sexe", "code", "note", "biens"]])
    db.commit()
    ligne = soumission(
        db, objet, "s1", agent, code_agent="007", statut="complet", validite="invalide",
        date_entretien=date(2026, 1, 5),
        debut=datetime(2026, 1, 5, 8, 0, tzinfo=timezone.utc),
        fin=datetime(2026, 1, 5, 8, 45, 30, tzinfo=timezone.utc),
        reponses={"sexe": 2, "code": "007", "note": "=1+1", "biens": [["A", "Z"], None]},
    )
    db.add(Controle(soumission_id=ligne.id, type_regle="gps", resultat="echoue"))
    db.add(Controle(soumission_id=ligne.id, type_regle="doublon", resultat="reussi"))
    db.add(Evaluation(
        soumission_id=ligne.id, membre_id=principale.id, decision=Decision.rejetee,
        motif="=HYPERLINK(\"http://exemple.invalid\")", problemes=[], reponses_empreinte="x",
        decide_le=datetime(2026, 1, 6, 9, 0, tzinfo=timezone.utc),
    ))
    db.commit()
    soumission(db, objet, "s2", autre, reponses={"note": "http://exemple.invalid"})
    soumission(db, objet, "s3", chef)
    soumission(db, objet, "s4", agent, supprimee_le=datetime.now(timezone.utc))
    return {"objet": objet, "principale": principale, "chef": chef, "agent": agent,
            "autre": autre}


def exporter(base, qui="principale", **parametres):
    return client.get(
        url(base["objet"], "/soumissions/export.xlsx"),
        headers=entetes(base[qui].user), params=parametres,
    )


def dossiers():
    return list(Path(tempfile.gettempdir()).glob("osm-export-*"))


def test_one_line_per_visible_sheet_with_every_column(base):
    reponse = exporter(base)

    assert reponse.headers["content-type"] == export.TYPE_XLSX
    assert "fiches.xlsx" in reponse.headers["content-disposition"]
    lignes = fiches(reponse)
    assert [f["id_source"] for f in lignes] == ["s1", "s2", "s3"]
    assert lignes[0] == {
        "id": lignes[0]["id"], "id_source": "s1", "agent": "agent", "code": "007", "zone": "",
        "jour": "2026-01-05", "début": "2026-01-05 09:00:00", "fin": "2026-01-05 09:45:30",
        "durée": "45.5", "état": "Invalide", "problèmes": "Hors zone",
        "décision": "Rejetée", "auteur": "principale", "date": "2026-01-06 10:00:00",
        "motif": "=HYPERLINK(\"http://exemple.invalid\")",
        "Sexe": "Femme", "Code": "007", "Note": "=1+1", "Biens": "Radio, Z; ",
    }


def test_neither_formula_nor_link(base):
    _, xml, noms = lire_classeur(exporter(base).content)

    # Ni élément de formule ni élément de lien (le texte, lui, peut en parler).
    assert "<f>" not in xml and "<hyperlink" not in xml
    assert not [n for n in noms if "_rels/sheet" in n]


def test_a_too_long_answer_is_cut_with_a_mark(db, base):
    soumission(db, base["objet"], "longue", base["agent"],
               reponses={"note": "é" * 40_000, "code": "\U0001F600" * 20_000})

    ligne = next(f for f in fiches(exporter(base)) if f["id_source"] == "longue")

    for colonne in ["Note", "Code"]:
        assert ligne[colonne].endswith(" […coupé]")
        assert len(ligne[colonne].encode("utf-16-le")) <= 2 * 32_767


def test_without_the_right_it_is_forbidden(db, base):
    assert exporter(base, "agent").status_code == 403


def test_with_the_right_only_what_one_can_see(base):
    lignes = fiches(exporter(base, "chef"))

    assert [f["id_source"] for f in lignes] == ["s1", "s3"]
    # Sans voir_details_controles.
    assert (lignes[0]["problèmes"], lignes[0]["motif"], lignes[0]["décision"]) == (
        "", "", "Rejetée"
    )
    assert exporter(base, "chef", membre_id=base["autre"].id).status_code == 404


def test_list_filters(base):
    lignes = fiches(exporter(base, du="2026-01-05", au="2026-01-05"))

    assert [f["id_source"] for f in lignes] == ["s1"]
    assert fiches(exporter(base, membre_id=base["autre"].id))[0]["Note"] == (
        "http://exemple.invalid"
    )


def test_a_finished_survey_can_be_exported(db, base):
    base["objet"].statut = StatutEnquete.terminee
    db.commit()

    assert len(fiches(exporter(base))) == 3


def test_read_in_batches(base, monkeypatch):
    monkeypatch.setattr(export, "LOT", 1)

    assert len(fiches(exporter(base))) == 3


def test_too_many_sheets_for_a_worksheet(base, monkeypatch):
    monkeypatch.setattr(export, "LIGNES_MAX", 2)

    assert exporter(base).status_code == 400


@pytest.fixture
def cree(monkeypatch):
    """Les dossiers temporaires créés, avec leurs droits d'accès."""
    vus = []
    origine = export._ecrire

    def espion(chemin, dossier, *reste):
        nombre = origine(chemin, dossier, *reste)
        vus.append((dossier, stat.S_IMODE(os.stat(dossier).st_mode),
                    stat.S_IMODE(os.stat(chemin).st_mode)))
        return nombre

    monkeypatch.setattr(export, "_ecrire", espion)
    return vus


def test_the_temporary_file_is_private_and_deleted_after_sending(base, cree):
    assert exporter(base).status_code == 200

    [(dossier, droits_dossier, droits_fichier)] = cree
    assert (droits_dossier, droits_fichier) == (0o700, 0o600)
    assert not os.path.exists(dossier)


def test_deleted_when_writing_fails(base, monkeypatch):
    avant = dossiers()

    def panne(*_):
        raise RuntimeError("panne fictive")

    monkeypatch.setattr(export, "_ligne", panne)
    with pytest.raises(RuntimeError):
        exporter(base)

    assert dossiers() == avant


# Selon sa version, le serveur ASGI signale la coupure à la réception ou à l'envoi.
@pytest.mark.parametrize("version", ["2.3", "2.4"])
def test_deleted_when_the_connection_drops(tmp_path, version):
    dossier = tmp_path / "export"
    dossier.mkdir()
    chemin = dossier / "fiches.xlsx"
    chemin.write_bytes(b"x" * 200_000)
    reponse = export.FichierEphemere(str(dossier), str(chemin), "fiches.xlsx")
    recu = []

    async def recevoir():
        # Laisse partir le premier morceau avant de couper.
        while not recu:
            await asyncio.sleep(0.001)
        return {"type": "http.disconnect"}

    async def envoyer(message):
        if message["type"] == "http.response.body":
            recu.append(len(message["body"]))
            if version == "2.4":
                raise OSError("connexion coupée")
            await asyncio.sleep(0.05)

    scope = {"type": "http", "method": "GET", "headers": [], "asgi": {"spec_version": version},
             "extensions": {"http.response.pathsend": {}}}
    # Starlette peut taire ou transformer l'erreur d'envoi.
    with contextlib.suppress(Exception):
        asyncio.run(reponse(scope, recevoir, envoyer))

    assert 0 < sum(recu) < 200_000
    assert not dossier.exists()


def droits_de(db, objet, position):
    db.expire_all()
    return niveau(db, objet, position).droits


def test_off_by_default_and_always_there_for_the_first_level(db):
    reponse = client.post(
        ADMIN_URL, headers=entetes(admin(db)), json={"nom": "Fictive", "type_source": "cspro"}
    )

    premier = db.query(Niveau).filter_by(enquete_id=reponse.json()["id"]).one()
    assert "exporter_fiches" in premier.droits
    assert "exporter_fiches" not in droits_de(db, enquete(db), 2)


def test_only_the_principal_grants_and_removes_it(db, base):
    objet = base["objet"]
    adresse = url(objet, f"/niveaux/{niveau(db, objet, 3).id}")
    moi = entetes(base["principale"].user)

    assert client.patch(adresse, headers=entetes(base["chef"].user),
                        json={"droits": ["exporter_fiches"]}).status_code == 403
    assert client.patch(adresse, headers=moi,
                        json={"droits": ["exporter_fiches", "collecter"]}).status_code == 200
    assert droits_de(db, objet, 3) == ["collecter", "exporter_fiches"]
    assert client.patch(adresse, headers=moi, json={"droits": ["collecter"]}).status_code == 200
    assert droits_de(db, objet, 3) == ["collecter"]


def test_the_admin_sees_it_but_cannot_change_it(db, base):
    objet = base["objet"]
    patron = entetes(admin(db))
    adresse = f"{ADMIN_URL}/{objet.id}/niveaux"
    avec, sans = niveau(db, objet, 2).id, niveau(db, objet, 3).id

    def modifier(identifiant, **champs):
        return client.patch(f"{adresse}/{identifiant}", headers=patron, json=champs)

    assert "exporter_fiches" in client.get(adresse, headers=patron).json()[1]["droits"]
    assert modifier(avec, droits=[]).status_code == 403
    assert modifier(sans, droits=["collecter", "exporter_fiches"]).status_code == 403
    assert client.post(adresse, headers=patron,
                       json={"nom": "Neuf", "droits": ["exporter_fiches"]}).status_code == 403
    # Inchangé, le reste passe.
    assert modifier(avec, droits=["exporter_fiches", "gerer_zones"]).status_code == 200
    assert modifier(sans, droits=["collecter", "gerer_zones"]).status_code == 200
    assert modifier(avec, nom="Renommé").status_code == 200
    assert droits_de(db, objet, 2) == ["gerer_zones", "exporter_fiches"]
    premier = niveau(db, objet, 1).id
    assert modifier(premier, droits=TOUS_LES_DROITS).status_code == 200


def test_migration_gives_the_right_to_existing_first_levels(db):
    objet = enquete(db, statut=StatutEnquete.terminee)
    db.refresh(objet)
    db.close()

    try:
        alembic("downgrade", "e2a7c5d81f34")
        assert "exporter_fiches" not in droits_de(db, objet, 1)
        db.close()
    finally:
        alembic("upgrade", "head")

    assert droits_de(db, objet, 1).count("exporter_fiches") == 1
    assert "exporter_fiches" not in droits_de(db, objet, 2)


def traces(base, qui="principale"):
    return client.get(url(base["objet"], "/exports"), headers=entetes(base[qui].user))


def test_filtered_by_state_like_the_map(base):
    assert [f["id_source"] for f in fiches(exporter(base, etat="invalide"))] == ["s1"]
    assert [f["id_source"] for f in fiches(exporter(base, etat="statut_vide"))] == ["s2", "s3"]
    assert exporter(base, etat="inconnu").status_code == 422


def test_each_export_leaves_a_trace_without_content(base):
    exporter(base)
    exporter(base, "chef", du="2026-01-05", au="2026-01-05", etat="invalide")
    exporter(base, membre_id=base["chef"].id, avec_equipe=True)

    corps = traces(base).json()

    assert corps["total"] == 3
    assert [(e["username"], e["fiches"], e["filtres"]) for e in corps["elements"]] == [
        ("principale", 2, {"membre_id": base["chef"].id, "avec_equipe": True}),
        ("chef", 1, {"du": "2026-01-05", "au": "2026-01-05", "etat": "invalide"}),
        ("principale", 3, {}),
    ]
    assert set(corps["elements"][0]) == {
        "id", "membre_id", "username", "fait_le", "filtres", "filtres_texte", "fiches"
    }
    assert "=1+1" not in traces(base).text


def test_only_the_first_level_sees_the_traces(base):
    assert traces(base, "chef").status_code == 403


def test_a_refused_export_leaves_no_trace(base):
    exporter(base, "agent")
    exporter(base, "chef", membre_id=base["autre"].id)

    assert traces(base).json()["total"] == 0


def test_no_file_without_a_trace(base, monkeypatch):
    avant = dossiers()

    def panne(*_):
        raise RuntimeError("panne fictive")

    monkeypatch.setattr(export, "tracer", panne)
    with pytest.raises(RuntimeError):
        exporter(base)

    assert dossiers() == avant


def test_no_message_gives_the_technical_name_of_a_right():
    from app.models.enquetes import NOMS_DROITS, Droit

    assert set(NOMS_DROITS) == set(Droit)
    assert not any("_" in nom for nom in NOMS_DROITS.values())


def test_trace_filters_are_written_in_french():
    assert export.decrire_filtres({}, {}) == "Toutes les fiches"
    assert export.decrire_filtres(
        {"etat": "a_evaluer", "membre_id": 4, "avec_equipe": True, "du": "2026-03-01"},
        {4: "chef"},
    ) == "État : À évaluer ; Agent : chef et son équipe ; Depuis le 1er mars 2026"
    assert export.decrire_filtres({"sans_membre": True, "au": "2026-03-02"}, {}) == (
        "Fiches sans agent ; Jusqu'au 2 mars 2026"
    )
