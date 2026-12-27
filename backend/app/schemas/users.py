# backend/app/schemas/users.py

from pydantic import BaseModel, field_validator
from typing import Optional, List
from app.core.security import verifier_mot_de_passe
from app.models.users import RoleEnum
from app.schemas.maps import AffectationOut
from app.schemas.enquetes import NouvelIdentifiant

# SCHEMAS UTILISATEURS (DTO - Data Transfer Objects)

# 1. Schéma de base (Les champs communs)
# Pour éviter de réécrire 'username' et 'role' partout, on va utiliser une classe
# UserCreate et UserOut héritent de cette base.
class UserBase(BaseModel):
    username: str
    role: RoleEnum = RoleEnum.agent
    cspro_code: Optional[str] = None

# 2. Schéma pour la CRÉATION
# C'est ce que l'API attend quand on veut créer un utilisateur.
# Autrement, ce qu'on envoie pour créer un compte
class UserCreate(UserBase):
    username: NouvelIdentifiant
    password: str
    chef_id: Optional[int] = None

    _password = field_validator("password")(verifier_mot_de_passe)

# 3. Schéma pour le LOGIN
# Ce qu'on envoie pour se connecter
class UserLogin(BaseModel):
    username: str
    password: str

# 4. Schéma pour la lecture ( ce que l'API renvoie au frontend)
# Pour ne pas renvoyer de mot de passe, on utilise 
# UserOut comme "response_model" dans FastAPI, le champ 'password'
# (qui est dans UserCreate) sera automatiquement exclu.
class UserOutMinimal(UserBase):
    id: int
    role: Optional[RoleEnum] = None
    
class UserOut(UserBase):
    id: int
    role: Optional[RoleEnum] = None
    est_admin: bool = False
    est_actif: bool = True
    chef: Optional['UserOutMinimal'] = None
    affectations: Optional[List['AffectationOut']] = None

    class Config:
        # Permet à Pydantic de lire les objets SQLAlchemy
        # 'orm_mode = True' dans Pydantic V1
        from_attributes = True


class UserUpdate(BaseModel):
    """
    Utilisé quand un chef assigne un nom réel à un code.
    Tous les champs sont optionnels car on ne modifie que ce qui est nécessaire.
    """
    username: Optional[NouvelIdentifiant] = None # Pour mettre le vrai nom (ex: "Kouadio")
    password: Optional[str] = None # Pour définir le mot de passe personnel
    chef_id: Optional[int] = None  # pour permettre de changer de chef après

    @field_validator("password")
    def _password(cls, valeur):
        # Vide : le mot de passe n'est pas modifié.
        return verifier_mot_de_passe(valeur) if valeur else valeur
