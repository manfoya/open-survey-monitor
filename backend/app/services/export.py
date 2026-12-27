# backend/app/services/export.py
"""
Export Excel des fiches visibles. Tout est écrit comme du texte : ni formule, ni lien,
ni nombre. Les fiches sont lues par lots et écrites au fil de l'eau dans un fichier
temporaire, lisible par la seule application.
"""

import os
import re
import shutil
import tempfile
from datetime import date
from zoneinfo import ZoneInfo

import xlsxwriter
from fastapi import HTTPException
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session, joinedload, selectinload

from app.models.controles import Decision
from app.models.donnees import ExportFiches, Soumission
from app.models.enquetes import Droit, Membre
from app.services.conditions import MOIS
from app.services.controles import Zonage
from app.services.conversion import en_texte
from app.services.evaluations import (
    EtatFiche, Filtres, a_le_droit, condition_etat, etat_de, filtrees, noms_des_membres,
    zones_du_jour,
)
from app.services.fiches import entree
from app.services.problemes import Descripteur
from app.services.variables import variables_importantes

LOT = 500
LIGNES_MAX = 1_048_575  # limite d'une feuille Excel, sans les titres
CELLULE_MAX = 32_767
MARQUE_COUPURE = " […coupé]"
TYPE_XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

NOMS_ETATS = {
    EtatFiche.valide: "Valide",
    EtatFiche.invalide: "Invalide",
    EtatFiche.a_evaluer: "À évaluer",
    EtatFiche.partiel: "Partielle",
    EtatFiche.refus: "Refus",
    EtatFiche.statut_vide: "Statut vide",
}
NOMS_DECISIONS = {Decision.validee: "Validée", Decision.rejetee: "Rejetée"}

TITRES = [
    "id", "id_source", "agent", "code", "zone", "jour", "début", "fin", "durée", "état",
    "problèmes", "décision", "auteur", "date", "motif",
]

# Caractères que le XML d'un classeur n'admet pas.
INTERDITS_XML = re.compile("[\ufffe\uffff]")


def pour_cellule(texte: str) -> str:
    """Coupe avec une marque visible. Excel compte en unités UTF-16."""
    texte = INTERDITS_XML.sub("", texte)
    unites = texte.encode("utf-16-le")
    if len(unites) <= 2 * CELLULE_MAX:
        return texte
    garde = 2 * (CELLULE_MAX - len(MARQUE_COUPURE))
    return unites[:garde].decode("utf-16-le", errors="ignore") + MARQUE_COUPURE


def _brut(valeur) -> str:
    # Un texte est gardé tel quel, zéros et espaces compris.
    if isinstance(valeur, str):
        return valeur
    return en_texte(valeur) or ""


def _reponse(valeur, libelle, profondeur=0) -> str:
    """Le libellé, sinon la valeur brute, élément par élément."""
    if isinstance(valeur, list):
        libelles = libelle if isinstance(libelle, list) else [None] * len(valeur)
        separateur = "; " if profondeur == 0 else ", "
        return separateur.join(
            _reponse(v, l, profondeur + 1) for v, l in zip(valeur, libelles)
        )
    return libelle if isinstance(libelle, str) else _brut(valeur)


def _ligne(soumission, contexte: dict) -> list:
    fuseau, noms = contexte["fuseau"], contexte["noms"]

    def moment(valeur):
        return valeur.astimezone(fuseau).strftime("%Y-%m-%d %H:%M:%S") if valeur else ""

    debut, fin = soumission.debut, soumission.fin
    duree = None
    if debut and fin and fin >= debut:
        duree = round((fin - debut).total_seconds() / 60, 1)
    jour = soumission.date_entretien or (debut.astimezone(fuseau).date() if debut else None)
    decision = soumission.evaluations[-1] if soumission.evaluations else None
    detail = contexte["detail"]
    decrits = (
        contexte["descripteur"].decrire(c, soumission, contexte["accessibles"])
        for c in soumission.controles
    )
    problemes = "; ".join(
        " : ".join(filter(None, (p["titre"], p["detail"].rstrip("."))))
        for p in decrits if p
    ) if detail else ""

    cellules = [
        str(soumission.id),
        soumission.id_source,
        noms.get(soumission.membre_id, ""),
        soumission.code_agent or "",
        "; ".join(z.nom for z in zones_du_jour(contexte["zonage"], soumission, fuseau)),
        jour.isoformat() if jour else "",
        moment(debut),
        moment(fin),
        en_texte(duree) or "",
        NOMS_ETATS[etat_de(soumission.statut, soumission.validite)],
        problemes,
        NOMS_DECISIONS[decision.decision] if decision else "",
        noms.get(decision.membre_id, "") if decision else "",
        moment(decision.decide_le) if decision else "",
        (decision.motif or "") if decision and detail else "",
    ]
    for variable in contexte["variables"]:
        lisible = entree(variable, soumission.reponses.get(variable.nom_source))
        cellules.append(
            "" if lisible["valeur"] is None
            else _reponse(lisible["valeur"], lisible["modalite"])
        )
    return cellules


def _ecrire(chemin: str, dossier: str, titres: list, requete, contexte: dict) -> int:
    """Renvoie le nombre de fiches écrites."""
    classeur = xlsxwriter.Workbook(chemin, {
        "constant_memory": True, "tmpdir": dossier,
        "strings_to_formulas": False, "strings_to_urls": False, "strings_to_numbers": False,
    })
    feuille = classeur.add_worksheet("Fiches")

    def ecrire(rang, cellules):
        for colonne, texte in enumerate(cellules):
            if texte:
                feuille.write_string(rang, colonne, pour_cellule(texte))

    ecrire(0, titres)
    rang, dernier = 0, 0
    while True:
        lot = requete.filter(Soumission.id > dernier).limit(LOT).all()
        if not lot:
            break
        for soumission in lot:
            rang += 1
            ecrire(rang, _ligne(soumission, contexte))
        dernier = lot[-1].id
    classeur.close()
    return rang


def exporter(db: Session, moi: Membre, filtres: Filtres, etat: EtatFiche = None):
    """
    (dossier temporaire, fichier, nombre de fiches). L'appelant supprime le dossier après
    usage.
    """
    requete = filtrees(db, moi, filtres).filter(Soumission.supprimee_le.is_(None))
    if etat:
        requete = requete.filter(condition_etat(etat))
    if requete.count() > LIGNES_MAX:
        raise HTTPException(
            status_code=400, detail="Trop de fiches pour une feuille Excel : filtrez la période."
        )
    variables = [
        v for v in variables_importantes(db, moi.enquete_id) if not v.absente_de_la_source
    ]
    tous = db.query(Membre.id).filter(Membre.enquete_id == moi.enquete_id)
    zonage = Zonage(db, moi.enquete_id)
    contexte = {
        "descripteur": Descripteur(db, moi, zonage),
        # Pour désigner la première d'un doublon : les fiches que je peux voir.
        "accessibles": {
            ligne.id for ligne in filtrees(db, moi).with_entities(Soumission.id)
        },
        "fuseau": ZoneInfo(moi.enquete.fuseau_horaire),
        "noms": noms_des_membres(db, {ligne.id for ligne in tous}),
        "zonage": zonage,
        "variables": variables,
        "detail": a_le_droit(moi, Droit.voir_details_controles),
    }
    requete = requete.options(
        selectinload(Soumission.controles), selectinload(Soumission.evaluations)
    ).order_by(Soumission.id)

    dossier = tempfile.mkdtemp(prefix="osm-export-")  # 0700
    try:
        chemin = os.path.join(dossier, "fiches.xlsx")
        os.close(os.open(chemin, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
        nombre = _ecrire(
            chemin, dossier, TITRES + [v.libelle for v in variables], requete, contexte
        )
    except BaseException:
        shutil.rmtree(dossier, ignore_errors=True)
        raise
    return dossier, chemin, nombre


def tracer(db: Session, moi: Membre, filtres: Filtres, etat: EtatFiche, nombre: int):
    choisis = {
        "membre_id": filtres.membre_id,
        "avec_equipe": filtres.avec_equipe if filtres.membre_id else None,
        "du": filtres.du and filtres.du.isoformat(),
        "au": filtres.au and filtres.au.isoformat(),
        "sans_membre": filtres.sans_membre or None,
        "etat": etat and etat.value,
    }
    db.add(ExportFiches(
        enquete_id=moi.enquete_id, membre_id=moi.id, fiches=nombre,
        filtres={nom: valeur for nom, valeur in choisis.items() if valeur is not None},
    ))


def lister_traces(db: Session, enquete_id: int, page: int, taille: int):
    requete = db.query(ExportFiches).filter(ExportFiches.enquete_id == enquete_id)
    elements = (
        requete.options(joinedload(ExportFiches.membre).joinedload(Membre.user))
        .order_by(ExportFiches.id.desc()).offset((page - 1) * taille).limit(taille).all()
    )
    return requete.count(), elements


def decrire_filtres(filtres: dict, noms: dict) -> str:
    """Les filtres d'une trace, en français."""

    def jour(texte):
        valeur = date.fromisoformat(texte)
        numero = "1er" if valeur.day == 1 else str(valeur.day)
        return f"{numero} {MOIS[valeur.month - 1]} {valeur.year}"

    parties = []
    if "etat" in filtres:
        parties.append(f"État : {NOMS_ETATS[EtatFiche(filtres['etat'])]}")
    if "membre_id" in filtres:
        equipe = " et son équipe" if filtres.get("avec_equipe") else ""
        parties.append(f"Agent : {noms.get(filtres['membre_id'], 'inconnu')}{equipe}")
    if filtres.get("sans_membre"):
        parties.append("Fiches sans agent")
    if "du" in filtres:
        parties.append(f"Depuis le {jour(filtres['du'])}")
    if "au" in filtres:
        parties.append(f"Jusqu'au {jour(filtres['au'])}")
    return " ; ".join(parties) or "Toutes les fiches"


class FichierEphemere(FileResponse):
    """Envoie le fichier par morceaux puis supprime son dossier, quoi qu'il arrive."""

    def __init__(self, dossier: str, chemin: str, nom: str):
        super().__init__(chemin, media_type=TYPE_XLSX, filename=nom)
        self.dossier = dossier

    async def __call__(self, scope, receive, send):
        # Sans extensions : le serveur ne doit pas lire le fichier après sa suppression.
        try:
            await super().__call__({**scope, "extensions": {}}, receive, send)
        finally:
            shutil.rmtree(self.dossier, ignore_errors=True)
