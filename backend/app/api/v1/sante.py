# Surveillance. Publique : ni détail ni donnée.

from fastapi import APIRouter, Response

from app.services.sante import tout_repond

router = APIRouter()


@router.get("/sante")
async def lire_sante():
    return Response(status_code=200 if await tout_repond() else 503)
