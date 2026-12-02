from sqlalchemy import Column, Integer, String, DateTime
from datetime import datetime
from database import Base

class UserDB(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String, unique=True, index=True, nullable=False)
    password_hash = Column(String, nullable=False)
    role = Column(String, default="bloc")

class VisiteDB(Base):
    __tablename__ = "visites"

    id = Column(Integer, primary_key=True, index=True)
    bloc = Column(String, index=True, nullable=False)
    famille = Column(String, nullable=False)
    adresse = Column(String, nullable=False)
    statut = Column(String, default="En attente")
    date_creation = Column(DateTime, default=datetime.utcnow)

class PaiementDB(Base):
    __tablename__ = "paiements"

    id = Column(Integer, primary_key=True, index=True)
    bloc = Column(String, index=True, nullable=False)
    montant = Column(String, nullable=False)
    statut = Column(String, default="Validé")
    date_paiement = Column(DateTime, default=datetime.utcnow)

class MembreDB(Base):
    __tablename__ = "membres"

    id = Column(Integer, primary_key=True, index=True)
    nom = Column(String, nullable=False)
    telephone = Column(String, nullable=False)
    bloc = Column(String, index=True, nullable=False)
    date_inscription = Column(DateTime, default=datetime.utcnow)