import os
import re
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import List, Optional

import httpx
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Form, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from passlib.context import CryptContext
from pydantic import BaseModel
from sqlalchemy.orm import Session

import models
import schemas
from database import SessionLocal, engine, get_db

load_dotenv()

WONYAPAY_INIT_URL = os.getenv(
    "WONYAPAY_INIT_URL", "https://api.wonyasoft.com/v1/payments"
)
WONYAPAY_API_KEY = os.getenv("WONYAPAY_API_KEY", "").strip()

models.Base.metadata.create_all(bind=engine)
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


class PaiementPayload(BaseModel):
    bloc: str
    montant: str
    type_contribution: Optional[str] = None
    mois: Optional[str] = None
    code_confirmation: Optional[str] = None
    telephone: Optional[str] = None
    operateur: Optional[str] = None
    devise: Optional[str] = "CDF"


class PaiementStatutUpdate(BaseModel):
    statut: str


def _parse_amount(montant_str: str) -> float:
    cleaned = montant_str.replace(",", ".").strip()
    match = re.search(r"\d+(?:\.\d+)?", cleaned)
    if not match:
        raise HTTPException(
            status_code=400, detail=f"Montant invalide : '{montant_str}'"
        )
    valeur = float(match.group(0))
    if valeur <= 0:
        raise HTTPException(
            status_code=400, detail="Le montant doit être supérieur à zéro"
        )
    return valeur


def _creer_membre_et_acces(
    db: Session, nom: str, telephone: str, bloc: str
) -> dict:
    bloc_clean = bloc.strip().upper()
    nouveau_membre = models.MembreDB(
        nom=nom.strip(),
        telephone=telephone.strip(),
        bloc=bloc_clean,
    )
    db.add(nouveau_membre)
    db.commit()
    db.refresh(nouveau_membre)

    username_genere = f"{bloc_clean}_M{nouveau_membre.id}"
    mot_de_passe_temporaire = "Affermissement2026"

    nouvel_utilisateur = models.UserDB(
        username=username_genere,
        password_hash=pwd_context.hash(mot_de_passe_temporaire),
        role=bloc_clean,
    )
    db.add(nouvel_utilisateur)
    db.commit()

    return {
        "id": nouveau_membre.id,
        "nom": nouveau_membre.nom,
        "telephone": nouveau_membre.telephone,
        "bloc": nouveau_membre.bloc,
        "date_inscription": nouveau_membre.date_inscription,
        "username": username_genere,
        "temp_password": mot_de_passe_temporaire,
    }


@asynccontextmanager
async def lifespan(app: FastAPI):
    with SessionLocal() as db:
        user = (
            db.query(models.UserDB)
            .filter(models.UserDB.username == "VILLE3")
            .first()
        )
        if not user:
            db.add(
                models.UserDB(
                    username="VILLE3",
                    password_hash=pwd_context.hash("VILLE2026"),
                    role="VILLE3",
                )
            )
            db.commit()
    yield


app = FastAPI(
    title="API Backend - Affermissement App",
    description="Serveur central de gestion des cartes de visites, paiements et membres",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
def read_root():
    return {
        "status": "ok",
        "message": "Serveur Affermissement actif",
        "wonyapay_configured": bool(WONYAPAY_API_KEY),
        "timestamp": datetime.now(timezone.utc),
    }


# 1. Authentification
@app.post("/api/login", response_model=schemas.LoginResponse)
def login(credentials: schemas.LoginRequest, db: Session = Depends(get_db)):
    user = (
        db.query(models.UserDB)
        .filter(models.UserDB.username == credentials.username)
        .first()
    )
    if not user or not pwd_context.verify(credentials.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Identifiant ou mot de passe incorrect",
        )
    return {
        "status": "success",
        "user_role": user.username,
        "message": "Connexion réussie",
    }


# 2. Gestion des Visites
@app.get("/api/visites/{bloc}", response_model=List[schemas.VisiteResponse])
def obtenir_visites_par_bloc(bloc: str, db: Session = Depends(get_db)):
    if bloc.upper() == "ALL":
        return db.query(models.VisiteDB).all()
    return db.query(models.VisiteDB).filter(models.VisiteDB.bloc == bloc).all()


@app.post("/api/visites", response_model=schemas.VisiteResponse)
def attribuer_visite(visite: schemas.VisiteCreate, db: Session = Depends(get_db)):
    nouvelle_visite = models.VisiteDB(
        famille=visite.famille,
        adresse=visite.adresse,
        bloc=visite.bloc,
    )
    db.add(nouvelle_visite)
    db.commit()
    db.refresh(nouvelle_visite)
    return nouvelle_visite


@app.patch("/api/visites/{visite_id}/statut", response_model=schemas.VisiteResponse)
def mettre_a_jour_statut_visite(
    visite_id: int,
    update_data: schemas.VisiteStatutUpdate,
    db: Session = Depends(get_db),
):
    visite = db.query(models.VisiteDB).filter(models.VisiteDB.id == visite_id).first()
    if not visite:
        raise HTTPException(status_code=404, detail="Visite non trouvée")
    visite.statut = update_data.statut
    db.commit()
    db.refresh(visite)
    return visite


# 3. Gestion des Paiements (initiation C2B / USSD côté serveur via WonyaPay)
@app.post("/api/paiements", response_model=schemas.PaiementResponse)
def enregistrer_paiement(paiement: PaiementPayload, db: Session = Depends(get_db)):
    bloc_clean = paiement.bloc.strip().upper()
    reference = (
        paiement.code_confirmation
        or f"WONYA-{int(datetime.now(timezone.utc).timestamp())}"
    )[:128]
    montant_num = _parse_amount(paiement.montant)
    devise_clean = (paiement.devise or "CDF").strip().upper()
    if devise_clean not in ("CDF", "USD"):
        devise_clean = "CDF"
    description = (
        paiement.mois
        or paiement.type_contribution
        or f"Contribution {bloc_clean}"
    )

    if WONYAPAY_API_KEY:
        if not paiement.telephone or not paiement.telephone.strip():
            raise HTTPException(
                status_code=400, detail="Le numéro de téléphone est requis"
            )

        payload = {
            "reference": reference,
            "amount": montant_num,
            "currency": devise_clean,
            "type": "C2B",
            "phoneNumber": paiement.telephone.strip(),
            "description": description,
        }
        headers = {
            "Authorization": f"Bearer {WONYAPAY_API_KEY}",
            "Content-Type": "application/json",
            "Accept": "application/json",
            "Idempotency-Key": reference,
        }
        try:
            with httpx.Client(timeout=20.0) as client:
                resp = client.post(WONYAPAY_INIT_URL, json=payload, headers=headers)
            if resp.status_code not in (200, 201, 202):
                raise HTTPException(
                    status_code=502,
                    detail=f"Échec de la passerelle WonyaPay ({resp.status_code}) : {resp.text}",
                )
            data_wonya = resp.json() if resp.content else {}
            wonya_status = str(data_wonya.get("status", "pending")).lower()
            statut_paiement = (
                "Validé" if wonya_status == "successful" else "En attente USSD"
            )
        except httpx.RequestError as exc:
            raise HTTPException(
                status_code=503,
                detail=f"Impossible de joindre l'API WonyaPay : {exc}",
            )
    else:
        statut_paiement = "En attente USSD"

    nouveau_paiement = models.PaiementDB(
        bloc=bloc_clean,
        montant=paiement.montant,
        statut=statut_paiement,
    )
    db.add(nouveau_paiement)
    db.commit()
    db.refresh(nouveau_paiement)
    return nouveau_paiement


@app.get("/api/paiements/wonya/{wonya_id}")
def verifier_statut_wonya(wonya_id: str):
    if not WONYAPAY_API_KEY:
        raise HTTPException(status_code=400, detail="WONYAPAY_API_KEY non configuré")
    base = WONYAPAY_INIT_URL.rstrip("/")
    url = f"{base}/{wonya_id.strip()}"
    headers = {
        "Authorization": f"Bearer {WONYAPAY_API_KEY}",
        "Accept": "application/json",
    }
    try:
        with httpx.Client(timeout=20.0) as client:
            resp = client.get(url, headers=headers)
        if resp.status_code != 200:
            raise HTTPException(
                status_code=502,
                detail=f"Erreur consultation WonyaPay ({resp.status_code}) : {resp.text}",
            )
        return resp.json()
    except httpx.RequestError as exc:
        raise HTTPException(
            status_code=503,
            detail=f"Impossible de joindre l'API WonyaPay : {exc}",
        )


@app.patch("/api/paiements/{paiement_id}/statut", response_model=schemas.PaiementResponse)
def mettre_a_jour_statut_paiement(
    paiement_id: int,
    update_data: PaiementStatutUpdate,
    db: Session = Depends(get_db),
):
    paiement = (
        db.query(models.PaiementDB).filter(models.PaiementDB.id == paiement_id).first()
    )
    if not paiement:
        raise HTTPException(status_code=404, detail="Paiement non trouvé")
    paiement.statut = update_data.statut
    db.commit()
    db.refresh(paiement)
    return paiement


@app.get("/api/paiements/{bloc}", response_model=List[schemas.PaiementResponse])
def obtenir_paiements_par_bloc(bloc: str, db: Session = Depends(get_db)):
    if bloc.upper() == "ALL":
        return db.query(models.PaiementDB).all()
    return (
        db.query(models.PaiementDB)
        .filter(models.PaiementDB.bloc == bloc.upper())
        .all()
    )


# 4. Inscription et Génération automatique d'accès pour les Membres (API)
@app.post("/api/communaute/membres", response_model=schemas.MembreResponse)
def inscrire_membre(membre: schemas.MembreCreate, db: Session = Depends(get_db)):
    return _creer_membre_et_acces(
        db=db,
        nom=membre.nom,
        telephone=membre.telephone,
        bloc=membre.bloc,
    )


@app.get("/api/communaute/membres", response_model=List[schemas.MembreResponse])
def lister_tous_les_membres(db: Session = Depends(get_db)):
    return db.query(models.MembreDB).all()


# 5. Formulaire Web Intégré Côté Serveur
@app.get("/admin/formulaire", response_class=HTMLResponse)
def afficher_formulaire_membre():
    return """
    <!DOCTYPE html>
    <html lang="fr">
    <head>
        <meta charset="UTF-8">
        <title>Enregistrement - Affermissement</title>
        <style>
            body { background-color: #0F141C; color: white; font-family: Arial, sans-serif; display: flex; justify-content: center; align-items: center; height: 100vh; margin: 0; }
            .card { background-color: #1E293B; padding: 30px; border-radius: 12px; width: 380px; box-shadow: 0 4px 15px rgba(0,0,0,0.4); }
            h2 { text-align: center; color: #3B82F6; margin-bottom: 20px; }
            label { display: block; margin-bottom: 8px; font-size: 14px; color: #94A3B8; }
            input { width: 100%; padding: 12px; margin-bottom: 16px; background-color: #0F141C; border: 1px solid #334155; border-radius: 8px; color: white; box-sizing: border-box; font-size: 14px; }
            input:focus { outline: none; border-color: #2563EB; }
            button { width: 100%; padding: 12px; background-color: #2563EB; border: none; border-radius: 8px; color: white; font-weight: bold; cursor: pointer; font-size: 15px; }
            button:hover { background-color: #1D4ED8; }
        </style>
    </head>
    <body>
        <div class="card">
            <h2>Gestion des Membres</h2>
            <form action="/admin/ajouter-membre" method="post">
                <label>Nom et Prénom</label>
                <input type="text" name="nom" placeholder="Ex: Jean Dupont" required>

                <label>Numéro de Téléphone</label>
                <input type="text" name="telephone" placeholder="Ex: +243..." required>

                <label>Bloc</label>
                <input type="text" name="bloc" placeholder="Ex: VILLE3" required>

                <button type="submit">Enregistrer et Générer les Accès</button>
            </form>
        </div>
    </body>
    </html>
    """


@app.post("/admin/ajouter-membre", response_class=HTMLResponse)
def inserer_membre_depuis_formulaire(
    nom: str = Form(...),
    telephone: str = Form(...),
    bloc: str = Form(...),
    db: Session = Depends(get_db),
):
    data = _creer_membre_et_acces(db=db, nom=nom, telephone=telephone, bloc=bloc)
    bloc_clean = data["bloc"]
    username_genere = data["username"]
    mot_de_passe_temporaire = data["temp_password"]

    return f"""
    <!DOCTYPE html>
    <html lang="fr">
    <head>
        <meta charset="UTF-8">
        <title>Succès - Affermissement</title>
        <style>
            body {{ background-color: #0F141C; color: white; font-family: Arial, sans-serif; display: flex; justify-content: center; align-items: center; height: 100vh; margin: 0; }}
            .card {{ background-color: #1E293B; padding: 30px; border-radius: 12px; width: 420px; box-shadow: 0 4px 15px rgba(0,0,0,0.4); text-align: center; }}
            h2 {{ color: #22C55E; margin-bottom: 10px; }}
            p {{ color: #94A3B8; font-size: 14px; line-height: 1.5; }}
            .box {{ background-color: #0F141C; padding: 15px; border-radius: 8px; margin: 20px 0; text-align: left; border: 1px solid #334155; }}
            .box p {{ color: white; margin: 8px 0; }}
            a {{ display: inline-block; margin-top: 10px; color: #3B82F6; text-decoration: none; font-weight: bold; }}
            a:hover {{ text-decoration: underline; }}
        </style>
    </head>
    <body>
        <div class="card">
            <h2>Membre Enregistré !</h2>
            <p>Le membre a été ajouté à la base de données et ses accès ont été créés automatiquement.</p>
            <div class="box">
                <p><strong>Nom :</strong> {nom}</p>
                <p><strong>Bloc :</strong> {bloc_clean}</p>
                <hr style="border:0; border-top:1px solid #334155; margin:10px 0;">
                <p><strong>Identifiant :</strong> <span style="color:#3B82F6;">{username_genere}</span></p>
                <p><strong>Mot de passe :</strong> <span style="color:#22C55E;">{mot_de_passe_temporaire}</span></p>
            </div>
            <a href="/admin/formulaire">← Enregistrer un autre membre</a>
        </div>
    </body>
    </html>
    """