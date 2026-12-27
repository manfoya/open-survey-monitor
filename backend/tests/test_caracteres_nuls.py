from app.connecteurs import VariableSource
from app.models.donnees import EtatSynchro, VariableEnquete
from tests.source_fictive import (  # noqa: F401
    enquete_prete, ligne, soumissions, source, synchroniser,
)

NUL = chr(0)


def test_null_characters_are_removed_and_counted(db, source):
    objet, _, agent = enquete_prete(db)
    source.variables = source.variables + [
        VariableSource(f"q{NUL}2", f"Ques{NUL}tion", "liste", [(f"1{NUL}", f"O{NUL}ui")]),
    ]
    source.lignes = [
        ligne("s1", agent=f"A{NUL}1", q1=[{"a": f"x{NUL}y"}]),
        ligne(f"s{NUL}2"),
        ligne("s3"),
    ]

    synchro = synchroniser(db, objet)

    assert synchro.etat == EtatSynchro.reussie
    assert synchro.caracteres_nuls == 2
    lignes = soumissions(db, objet)
    assert set(lignes) == {"s1", "s2", "s3"}
    assert lignes["s1"].reponses["q1"] == [{"a": "xy"}]
    assert lignes["s1"].membre_id == agent.id
    variable = db.query(VariableEnquete).filter_by(nom_source="q2").one()
    assert (variable.libelle, variable.modalites[0].libelle) == ("Question", "Oui")


def test_lone_surrogates_are_removed_too(db, source):
    objet = enquete_prete(db)[0]
    source.lignes = [ligne("s1", q1="a" + chr(0xD800) + "b"), ligne("s2", q1="émoji 😀")]

    synchro = synchroniser(db, objet)

    assert (synchro.etat, synchro.caracteres_nuls) == (EtatSynchro.reussie, 1)
    lignes = soumissions(db, objet)
    assert lignes["s1"].reponses["q1"] == "ab"
    assert lignes["s2"].reponses["q1"] == "émoji 😀"
