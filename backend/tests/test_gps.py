# backend/tests/test_gps.py

from app.services.controles import distance_metres


def test_distance_calcul_same_point():
    # distance entre un point et lui-même doit être 0
    assert distance_metres(14.69, -17.44, 14.69, -17.44) == 0


def test_distance_calcul_paris_london():
    # test connu : paris (48.8566, 2.3522) -> londres (51.5074, -0.1278)
    # on accepte une marge d'erreur de 5km (haversine vs ellipsoïde)
    assert abs(distance_metres(48.8566, 2.3522, 51.5074, -0.1278) - 344_000) < 5_000
