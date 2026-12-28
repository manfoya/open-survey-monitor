# backend/app/main.py

import os

from fastapi import Depends, FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from app.api.deps import get_admin
from app.api.v1 import auth, admin, enquetes, controles, soumissions, quotas_enquetes, messages_enquetes, sante
from app.core.demo import LectureSeule, verifier_base

verifier_base()

app = FastAPI(
    title="Open Survey Monitor API",
    description="Backend pour le suivi d'enquêtes terrain CSPro",
    version="1.0.0",
)

@app.exception_handler(RequestValidationError)
async def erreur_de_validation(request, erreur: RequestValidationError):
    # Sans "input" ni "ctx" : un mot de passe ou un secret refusé n'est pas recopié.
    detail = [{cle: e[cle] for cle in ("loc", "msg", "type")} for e in erreur.errors()]
    return JSONResponse(status_code=422, content={"detail": detail})

# configuration cors
# Origines autorisées, séparées par des virgules dans CORS_ORIGINS
origins = [
    origin.strip().rstrip("/")
    for origin in os.getenv("CORS_ORIGINS", "").split(",")
    if origin.strip()
] or ["http://localhost:3000"]

# Avant CORS, qui l'entoure : un refus garde ainsi ses en-têtes.
app.add_middleware(LectureSeule)
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# inclusion des routeurs
app.include_router(sante.router, prefix="/api/v1", tags=["Surveillance"])
app.include_router(auth.router, prefix="/api/v1/auth", tags=["Authentification"])

app.include_router(
    admin.router, prefix="/api/v1/admin", tags=["Administration"], dependencies=[Depends(get_admin)]
)

app.include_router(enquetes.router, prefix="/api/v1/enquetes", tags=["Enquêtes et membres"])
app.include_router(soumissions.router, prefix="/api/v1/enquetes", tags=["Soumissions"])
app.include_router(controles.router, prefix="/api/v1/enquetes", tags=["Contrôles et zones"])
app.include_router(quotas_enquetes.router, prefix="/api/v1/enquetes", tags=["Quotas des enquêtes"])
app.include_router(
    messages_enquetes.router, prefix="/api/v1/enquetes", tags=["Messages des enquêtes"]
)

@app.get("/")
def read_root():
    return {"message": "bienvenue sur l'api open survey monitor"}