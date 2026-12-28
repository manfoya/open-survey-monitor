# backend/app/models/users.py

from sqlalchemy import Boolean, Column, Integer, String
from sqlalchemy.orm import validates
from app.core.database import Base

class User(Base):
    """Un compte. Sa place dans chaque enquête est dans `membres`."""
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String, unique=True, index=True, nullable=False)
    password_hash = Column(String, nullable=False)
    
    est_admin = Column(Boolean, nullable=False, default=False, server_default="false")
    est_actif = Column(Boolean, nullable=False, default=True, server_default="true")
    
    # Admin d'avant l'historique : ce qu'il a fait est inconnu.
    anterieur_historique = Column(Boolean, nullable=False, default=False, server_default="false")

    @validates("username")
    def _en_minuscules(self, cle, valeur):
        return valeur.lower()
