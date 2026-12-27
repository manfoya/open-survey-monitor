# backend/app/models/users.py

from sqlalchemy import Boolean, CheckConstraint, Column, Integer, String, ForeignKey, Enum
from sqlalchemy.orm import relationship, validates
from app.core.database import Base
import enum

# L'Enum force la base de données à n'accepter que ces valeurs précises.
# C'est une sécurité anti-bug : impossible d'insérer "super_admin" ou "Directeur" (avec majuscule) par erreur.
class RoleEnum(str, enum.Enum):
    directeur = "directeur"
    superviseur = "superviseur"
    controleur = "controleur"
    agent = "agent"

class User(Base):
    """
    Représente tous les acteurs du système.
    La hiérarchie est gérée par le champ 'chef_id' (Adjacency List Pattern).
    """
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("NOT est_admin OR role IS NULL", name="ck_users_admin_sans_role"),
    )

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String, unique=True, index=True, nullable=False)
    password_hash = Column(String, nullable=False)
    
    # Ancien modèle : vide pour un admin et pour les comptes des nouvelles enquêtes.
    role = Column(Enum(RoleEnum), nullable=True)

    est_admin = Column(Boolean, nullable=False, default=False, server_default="false")
    est_actif = Column(Boolean, nullable=False, default=True, server_default="true")
    
    # Admin d'avant l'historique : ce qu'il a fait est inconnu.
    anterieur_historique = Column(Boolean, nullable=False, default=False, server_default="false")

    # Code CSPro : C'est le lien crucial avec les données du terrain.
    # Nullable car le Directeur et les superviseurs n'ont pas de tablette pour enquêter.
    cspro_code = Column(String, unique=True, nullable=True, index=True)

    # gestion des hiérachies (Self-Referential)
    # Le concept ici est Auto-jointure.
    # Un utilisateur pointe vers un autre utilisateur de la même table.
    # Exemple : L'Agent A (id=5) a pour chef le Contrôleur B (chef_id=2).
    chef_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    
    # 'remote_side' est nécessaire pour dire à SQLAlchemy que c'est une boucle sur la même table.
    # subordonnes = relationship("User", backref="chef", remote_side=[id])
    chef = relationship("User", remote_side=[id], backref="subordonnes")
    
    # RELATIONS
    # On utilise "Affectation" en string pour éviter les erreurs d'import circulaire (Circular Import).
    # Relation avec les affectations (Zones) gérées par ce contrôleur
    affectations = relationship("Affectation", back_populates="controleur", cascade="all, delete-orphan")
    
    # Relation avec les quotas assignés à cet utilisateur
    user_quotas = relationship("UserQuota", back_populates="user", cascade="all, delete-orphan")
    
    # Relation vers les enquêtes réalisées
    # relation vers les enquêtes réalisées
    surveys = relationship("SurveyData", back_populates="user")

    @validates("username")
    def _en_minuscules(self, cle, valeur):
        return valeur.lower()

    def get_active_zone(self, db_session):
        """
        récupère la zone active de l'agent.
        l'agent doit être relié à un contrôleur qui a une affectation active.
        """
        # attention imports circulaires
        from app.models.zones import Affectation
        
        # si je suis contrôleur
        if self.role == RoleEnum.controleur:
             # on cherche une affectation active
             affectation = db_session.query(Affectation).filter(
                 Affectation.controleur_id == self.id,
                 Affectation.est_actif == True
             ).first()
             return affectation.zone if affectation else None
        
        # si je suis agent, je demande à mon chef
        if self.role == RoleEnum.agent and self.chef_id:
             # on remonte au chef
             chef = self.chef
             if chef:
                 return chef.get_active_zone(db_session)
                 
        return None