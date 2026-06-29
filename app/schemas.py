from pydantic import BaseModel
from typing import Optional
from datetime import datetime, date


class UserCreate(BaseModel):
    expediente: str
    nombre: str
    carrera: str
    correo: Optional[str] = None
    telefono: Optional[str] = None


class UserUpdate(BaseModel):
    nombre: Optional[str] = None
    carrera: Optional[str] = None
    correo: Optional[str] = None
    telefono: Optional[str] = None


class UserResponse(BaseModel):
    id: int
    expediente: str
    nombre: str
    carrera: str
    correo: Optional[str] = None
    telefono: Optional[str] = None

    class Config:
        from_attributes = True


class ComputerResponse(BaseModel):
    id: int
    nombre_equipo: str
    ip: str
    estado: str
    ultima_conexion: Optional[datetime] = None
    usuario_actual_id: Optional[int] = None
    usuario_nombre: Optional[str] = None

    class Config:
        from_attributes = True


class SessionResponse(BaseModel):
    id: int
    usuario_id: int
    computadora_id: int
    fecha: date
    hora_entrada: datetime
    hora_salida: Optional[datetime] = None
    duracion: Optional[int] = None
    usuario_nombre: Optional[str] = None
    usuario_expediente: Optional[str] = None
    computadora_nombre: Optional[str] = None

    class Config:
        from_attributes = True


class EventResponse(BaseModel):
    id: int
    computadora_id: int
    usuario_admin: str
    accion: str
    fecha_hora: datetime
    computadora_nombre: Optional[str] = None

    class Config:
        from_attributes = True


class AuthRequest(BaseModel):
    expediente: str
    nombre_equipo: str
    ip: str


class AuthResponse(BaseModel):
    success: bool
    message: str
    nombre: Optional[str] = None
    carrera: Optional[str] = None
    usuario_id: Optional[int] = None


class LoginRequest(BaseModel):
    username: str
    password: str


class RemoteAction(BaseModel):
    action: str
    params: Optional[dict] = None
