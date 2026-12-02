from pydantic import BaseModel
from datetime import datetime
from typing import Optional

class LoginRequest(BaseModel):
    username: str
    password: str

class LoginResponse(BaseModel):
    status: str
    user_role: str
    message: str

class VisiteBase(BaseModel):
    famille: str
    adresse: str
    bloc: str

class VisiteCreate(VisiteBase):
    pass

class VisiteResponse(VisiteBase):
    id: int
    statut: str
    date_creation: datetime

    class Config:
        from_attributes = True

class VisiteStatutUpdate(BaseModel):
    statut: str

class PaiementCreate(BaseModel):
    bloc: str
    montant: str
    code_confirmation: str

class PaiementResponse(BaseModel):
    id: int
    bloc: str
    montant: str
    statut: str
    date_paiement: datetime

    class Config:
        from_attributes = True

class MembreCreate(BaseModel):
    nom: str
    telephone: str
    bloc: str

class MembreResponse(BaseModel):
    id: int
    nom: str
    telephone: str
    bloc: str
    date_inscription: datetime
    username: Optional[str] = None
    temp_password: Optional[str] = None

    class Config:
        from_attributes = True