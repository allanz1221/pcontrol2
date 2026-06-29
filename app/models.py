from sqlalchemy import Column, Integer, String, DateTime, Date, ForeignKey, Text, BigInteger
from sqlalchemy.orm import relationship
from datetime import datetime, date

from app.database import Base


class User(Base):
    __tablename__ = "usuarios"

    id = Column(Integer, primary_key=True, index=True)
    expediente = Column(String(20), unique=True, nullable=False, index=True)
    nombre = Column(String(150), nullable=False)
    carrera = Column(String(100), nullable=False)
    correo = Column(String(150), nullable=True)
    telefono = Column(String(20), nullable=True)
    password_hash = Column(String(255), nullable=True)

    sesiones = relationship("Session", back_populates="usuario")


class Computer(Base):
    __tablename__ = "computadoras"

    id = Column(Integer, primary_key=True, index=True)
    nombre_equipo = Column(String(100), unique=True, nullable=False)
    ip = Column(String(45), nullable=False)
    estado = Column(String(20), default="desconectado")
    ultima_conexion = Column(DateTime, nullable=True)
    usuario_actual_id = Column(Integer, ForeignKey("usuarios.id"), nullable=True)

    usuario_actual = relationship("User", foreign_keys=[usuario_actual_id])
    sesiones = relationship("Session", back_populates="computadora")
    eventos = relationship("Event", back_populates="computadora")


class Session(Base):
    __tablename__ = "sesiones"

    id = Column(Integer, primary_key=True, index=True)
    usuario_id = Column(Integer, ForeignKey("usuarios.id"), nullable=False)
    computadora_id = Column(Integer, ForeignKey("computadoras.id"), nullable=False)
    fecha = Column(Date, default=date.today, nullable=False)
    hora_entrada = Column(DateTime, default=datetime.now, nullable=False)
    hora_salida = Column(DateTime, nullable=True)
    duracion = Column(Integer, nullable=True)

    usuario = relationship("User", back_populates="sesiones")
    computadora = relationship("Computer", back_populates="sesiones")


class Event(Base):
    __tablename__ = "eventos"

    id = Column(Integer, primary_key=True, index=True)
    computadora_id = Column(Integer, ForeignKey("computadoras.id"), nullable=False)
    usuario_admin = Column(String(100), nullable=False)
    accion = Column(String(200), nullable=False)
    fecha_hora = Column(DateTime, default=datetime.now, nullable=False)

    computadora = relationship("Computer", back_populates="eventos")


class Config(Base):
    __tablename__ = "configuracion"

    id = Column(Integer, primary_key=True, index=True)
    clave = Column(String(100), unique=True, nullable=False)
    valor = Column(Text, nullable=True)
