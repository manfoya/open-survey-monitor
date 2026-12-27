# backend/app/api/v1/users.py

from typing import List
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_ancien_user, get_current_user
from app.core.database import get_db
from app.core.security import get_password_hash
from app.models.enquetes import Membre
from app.models.users import User, RoleEnum
from app.schemas.users import UserCreate, UserOut, UserUpdate
from app.api.v1.pagination import (
    PaginatedResponse, 
    PaginationParams, 
    create_pagination_params,
    paginate_sqlalchemy_query,
    paginate_list
)

router = APIRouter()

# Cette fonction permet de récupérer toute la descendance (enfants + petits-enfants...)
def get_all_subordinates_recursive(user: User) -> List[User]:
    subordinates = []
    # user.subordonnes fonctionne grâce à la correction dans models.py
    # (
    for child in user.subordonnes: 
        subordinates.append(child)
        # On appelle la fonction sur l'enfant (récursivité)
        subordinates.extend(get_all_subordinates_recursive(child))
    return subordinates
#

# 1. Voir qui je suis
@router.get("/me", response_model=UserOut)
def read_users_me(current_user: User = Depends(get_current_user)):
    return current_user

@router.get("/all", response_model=List[UserOut])
def read_all_users(
    role: RoleEnum = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_ancien_user)
):
    """
    Retourne la liste complète des subordonnés (directs et indirects) de l'utilisateur courant.
    - Directeur : voit tout le monde.
    - Autres : voient uniquement leurs subordonnés (directs et indirects).
    NB: Cette route n'est pas paginée et doit être utilisé avec précaution.
    """
    if current_user.role == RoleEnum.directeur:
        # Le directeur voit tout le monde
        query = db.query(User).filter(User.role.isnot(None))
        if role:
            query = query.filter(User.role == role)
        return query.all()
    
    # Pour les autres, on récupère toute la descendance
    my_team = get_all_subordinates_recursive(current_user)
    
    # Filtre par rôle si demandé
    if role:
        my_team = [u for u in my_team if u.role == role]
        
    return my_team

# Route pour voir mes subordonnés avec pagination
@router.get("/", response_model=PaginatedResponse[UserOut])
def read_my_team(
    role: RoleEnum = None,
    pagination: PaginationParams = Depends(create_pagination_params),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_ancien_user)
):
    """
    Retourne la liste paginée des utilisateurs visibles.
    - Directeur : voit tout le monde avec pagination, tri et recherche.
    - Autres : Voient uniquement leurs subordonnés (directs et indirects).
    
    Paramètres de pagination disponibles :
    - page: numéro de page (défaut: 1)
    - size: taille de page (défaut: 50, max: 1000)
    - sort_by: champ de tri (username, role, cspro_code)
    - sort_order: ordre de tri (asc/desc)
    - search: recherche textuelle dans username et cspro_code
    - role: filtre par rôle (directeur, superviseur, controleur, agent)
    """
    if current_user.role == RoleEnum.directeur:
        # Le directeur peut paginer sur toute la base
        query = db.query(User).filter(User.role.isnot(None))
        
        if role:
            query = query.filter(User.role == role)
            
        return paginate_sqlalchemy_query(
            query,
            pagination,
            allowed_sort_fields=["username", "role", "cspro_code", "id"],
            search_fields=["username", "cspro_code"],
            text_sort_fields=["username", "cspro_code"]  # Tri insensible à la casse
        )
    
    # Pour les autres, on récupère d'abord la descendance puis on pagine
    my_team = get_all_subordinates_recursive(current_user)
    
    # Filtre par rôle si demandé
    if role:
        my_team = [u for u in my_team if u.role == role]
        
    return paginate_list(my_team, pagination)

## Route pour chercher par code
@router.get("/code/{cspro_code}", response_model=UserOut)
def read_user_by_code(
    cspro_code: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_ancien_user)
):
    """
    Cherche un utilisateur par son code (ex: AG005).
    Sécurité : Je ne peux voir le résultat que si c'est quelqu'un de mon équipe.
    """
    # 1. On cherche si le code existe
    target_user = db.query(User).filter(User.cspro_code == cspro_code).first()
    if not target_user or target_user.role is None:
        raise HTTPException(status_code=404, detail="Utilisateur introuvable avec ce code.")

    # 2. Si je suis Directeur, c'est feu vert & Open Bar
    if current_user.role == RoleEnum.directeur:
        return target_user

    # 3. Si je suis le chef, je vérifie si c'est un de mes descendants
    # On récupère les IDs de toute mon équipe grâce à la fonction récursive
    my_team_ids = [u.id for u in get_all_subordinates_recursive(current_user)]
    
    # On ajoute mon propre ID (si je veux me chercher moi-même)
    my_team_ids.append(current_user.id)

    if target_user.id not in my_team_ids:
        raise HTTPException(
            status_code=403, 
            detail="Accès refusé : Cet agent ne fait pas partie de votre équipe."
        )

    return target_user

## Route pour chercher par son id
@router.get("/{user_id}", response_model=UserOut)
def read_user_by_id(
    user_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_ancien_user)
):
    """
    Cherche un utilisateur par son id (ex: AG005).
    Sécurité : Je ne peux voir le résultat que si c'est moi-même ou un de mes subordnnées (direct comme indirect).
    """
    # 1. On cherche si l'ID existe
    if user_id == "me":
        return current_user
    if not user_id.isdigit():
        raise HTTPException(status_code=400, detail="L'ID utilisateur doit être un entier.")
    
    user_id = int(user_id)
    target_user = db.query(User).filter(User.id == user_id).first()
    if not target_user or target_user.role is None:
        raise HTTPException(status_code=404, detail="Utilisateur introuvable avec ce ID.")

    # 2. Si je suis Directeur, c'est feu vert & Open Bar
    if current_user.role == RoleEnum.directeur:
        return target_user

    # 3. Si je suis le chef, je vérifie si c'est un de mes descendants
    # On récupère les IDs de toute mon équipe grâce à la fonction récursive
    my_team_ids = [u.id for u in get_all_subordinates_recursive(current_user)]
    
    # On ajoute mon propre ID (si je veux me chercher moi-même)
    my_team_ids.append(current_user.id)

    if target_user.id not in my_team_ids:
        raise HTTPException(
            status_code=403, 
            detail="Accès refusé : Cet agent ne fait pas partie de votre équipe."
        )

    return target_user


##
# 2. Créer un compte (Réservé au super_admin seul.)
@router.post("/", response_model=UserOut)
def create_user_shell(
    user_in: UserCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_ancien_user)
):
    """
    Le Directeur crée les 'comptes/profils' (Codes CSPro).
    Ex: Il crée AG001 rattaché au Contrôleur C01.
    """
    # Seul le Directeur crée
    if current_user.role != RoleEnum.directeur:
        raise HTTPException(status_code=403, detail="Seul le Directeur peut créer des comptes.")

    # Vérif code unique
    if user_in.cspro_code:
        if db.query(User).filter(User.cspro_code == user_in.cspro_code).first():
            raise HTTPException(status_code=400, detail="Ce Code CSPro est déjà utilisé.")
            
    # Vérif username unique
    if db.query(User).filter(User.username == user_in.username).first():
        raise HTTPException(status_code=400, detail="Ce nom d'utilisateur existe déjà.")

   
    # Vérification de la hiérachie
    if user_in.chef_id:
        chef = db.query(User).filter(User.id == user_in.chef_id).first()
        
        # 1. Est-ce que le chef existe ?
        if not chef or chef.role is None:
            raise HTTPException(status_code=400, detail=f"Le chef avec l'ID {user_in.chef_id} n'existe pas.")
        
        # 2.Un agent doit être sous un contôleur
        if user_in.role == RoleEnum.agent and chef.role != RoleEnum.controleur:
            raise HTTPException(
                status_code=400, 
                detail="Hiérarchie invalide : Un Agent doit obligatoirement être sous les ordres d'un Contrôleur."
            )

        # 3. Un Contrôleur doit être sous un Superviseur
        if user_in.role == RoleEnum.controleur and chef.role != RoleEnum.superviseur:
            raise HTTPException(
                status_code=400, 
                detail="Hiérarchie invalide : Un Contrôleur doit obligatoirement être sous les ordres d'un Superviseur."
            )

        # 4. Un Superviseur doit être sous le Directeur
        if user_in.role == RoleEnum.superviseur and chef.role != RoleEnum.directeur:
            raise HTTPException(
                status_code=400, 
                detail="Hiérarchie invalide : Un Superviseur doit être sous les ordres directs du Directeur."
            )
    
    new_user = User(
        username=user_in.username,
        password_hash=get_password_hash(user_in.password),
        role=user_in.role,
        cspro_code=user_in.cspro_code,
        chef_id=user_in.chef_id
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)
    return new_user

# 3. ASSIGNATION : Activer/Modifier un compte (Hiérarchique)
@router.put("/{user_id}", response_model=UserOut)
def update_user_assignment(
    user_id: int,
    user_update: UserUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_ancien_user)
):
    """
    Permet d'assigner un vrai nom et un vrai mot de passe à un code.
    Règle : On ne peut modifier que ses propres subordonnés directs (ou tout le monde si on est Directeur).
    """
    # On cherche l'utilisateur cible
    user_db = db.query(User).filter(User.id == user_id).first()
    if not user_db or user_db.role is None:
        raise HTTPException(status_code=404, detail="Utilisateur introuvable")
    
    # Empêche l'utilisation d'un username déjà pris
    if user_update.username and user_update.username != user_db.username:
        if db.query(User).filter(User.username == user_update.username).first():
            raise HTTPException(status_code=400, detail="Ce nom d'utilisateur est déjà pris.")

    # Vérification des droits (cette partie est importante)
    is_directeur = (current_user.role == RoleEnum.directeur)
    is_mon_subordonne = (user_db.chef_id == current_user.id)
    
    if not is_directeur and not is_mon_subordonne:
        raise HTTPException(
            status_code=403, 
            detail="Vous ne pouvez modifier que les agents sous votre responsabilité directe."
        )

    # Mise à jour
    if user_update.username:
        user_db.username = user_update.username
    if user_update.password:
        user_db.password_hash = get_password_hash(user_update.password)
    
    # changement de chef
    if user_update.chef_id:
        # Seul le Directeur peut faire des affectations d'équipes (pour éviter le désordre)
        if not is_directeur:
             raise HTTPException(status_code=403, detail="Seul le Directeur peut réaffecter un agent à un autre chef.")

        nouveau_chef = db.query(User).filter(User.id == user_update.chef_id).first()
        if not nouveau_chef or nouveau_chef.role is None:
            raise HTTPException(status_code=400, detail="Le nouveau chef indiqué n'existe pas.")

        # On revérifie la hiérarchie stricte pour le nouveau chef
        if user_db.role == RoleEnum.agent and nouveau_chef.role != RoleEnum.controleur:
            raise HTTPException(status_code=400, detail="Mutation invalide : Un Agent doit aller sous un Contrôleur.")
        
        if user_db.role == RoleEnum.controleur and nouveau_chef.role != RoleEnum.superviseur:
            raise HTTPException(status_code=400, detail="Mutation invalide : Un Contrôleur doit aller sous un Superviseur.")

        # Si tout est bon, on applique la mutation ou l'affectation
        user_db.chef_id = user_update.chef_id

    db.commit()
    db.refresh(user_db)
    return user_db

# 4. SUPPRESSION : Supprimer un utilisateur (Réservé à l'admin seul)
@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_user(
    user_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_ancien_user)
):
    """
    Supprime définitivement un agent (Démission, Vol, Erreur).
    """
    if current_user.role != RoleEnum.directeur:
        raise HTTPException(status_code=403, detail="Seul le Directeur peut supprimer un utilisateur.")

    user_db = db.query(User).filter(User.id == user_id).first()
    if not user_db or user_db.role is None:
        raise HTTPException(status_code=404, detail="Utilisateur introuvable")

    if db.query(Membre).filter(Membre.user_id == user_db.id).first():
        raise HTTPException(
            status_code=400,
            detail="Impossible de supprimer : ce compte participe à une enquête."
        )

    # Protection : On ne peut pas supprimer un utilisateur qui a des subordonnés
    # (Sinon on casse la hiérarchie). Il faut d'abord supprimer/bouger les subordonnés.
    if user_db.subordonnes:
        raise HTTPException(
            status_code=400, 
            detail="Impossible de supprimer : cet utilisateur est chef d'équipe. Réassignez son équipe d'abord."
        )

    db.delete(user_db)
    db.commit()
    return None # 204 No Content
