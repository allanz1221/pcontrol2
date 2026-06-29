import json
import asyncio
from datetime import datetime, date
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect, Depends, HTTPException, status, UploadFile, File
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from sqlalchemy import func

from app.database import engine, get_db, Base
from app.models import User, Computer, Session as SessionModel, Event, Config
from app.schemas import (
    UserCreate, UserUpdate, AuthRequest, LoginRequest, RemoteAction,
    UserResponse, ComputerResponse, SessionResponse, EventResponse,
)
from app.websocket_manager import manager
from app.config import SECRET_KEY, ALGORITHM
from app.services.auth_service import create_access_token, verify_password, hash_password, verify_token

import os
import base64
from io import BytesIO
from PIL import Image


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(title="PControl Server", lifespan=lifespan)

templates = Jinja2Templates(directory="app/templates")
os.makedirs("app/static", exist_ok=True)
os.makedirs("uploads", exist_ok=True)
app.mount("/static", StaticFiles(directory="app/static"), name="static")


def get_current_admin(request: Request):
    token = request.cookies.get("access_token")
    if not token:
        return None
    payload = verify_token(token)
    return payload


# --- WebSocket para clientes ---

@app.websocket("/ws/{nombre_equipo}")
async def websocket_endpoint(websocket: WebSocket, nombre_equipo: str, db: Session = Depends(get_db)):
    if os.environ.get("VERCEL_DEPLOY"):
        await websocket.close(code=1008, reason="WebSocket no disponible en Vercel")
        return
    await manager.connect(websocket, nombre_equipo)
    manager.update_info(nombre_equipo, {"ip": websocket.client.host, "conectado_desde": datetime.now().isoformat()})

    computer = db.query(Computer).filter(Computer.nombre_equipo == nombre_equipo).first()
    if not computer:
        computer = Computer(nombre_equipo=nombre_equipo, ip=websocket.client.host, estado="conectado")
        db.add(computer)
    else:
        computer.ip = websocket.client.host
        computer.estado = "conectado"
    computer.ultima_conexion = datetime.now()
    db.commit()

    try:
        master_pw = db.query(Config).filter(Config.clave == "master_password").first()
        if master_pw:
            await websocket.send_json({"action": "config", "master_password": master_pw.valor})
    except Exception:
        pass

    try:
        while True:
            data = await websocket.receive_json()
            action = data.get("action")

            if action == "auth_request":
                expediente = data.get("expediente")
                user = db.query(User).filter(User.expediente == expediente).first()
                if not user:
                    await websocket.send_json({"action": "auth_response", "success": False, "message": "Expediente no encontrado"})
                else:
                    computer.usuario_actual_id = user.id
                    computer.estado = "ocupado"
                    new_session = SessionModel(
                        usuario_id=user.id,
                        computadora_id=computer.id,
                        fecha=date.today(),
                        hora_entrada=datetime.now(),
                    )
                    db.add(new_session)
                    db.commit()

                    manager.update_info(nombre_equipo, {
                        "usuario": user.nombre,
                        "expediente": user.expediente,
                        "sesion_id": new_session.id,
                    })

                    await websocket.send_json({
                        "action": "auth_response",
                        "success": True,
                        "message": "Inicio de sesión exitoso",
                        "nombre": user.nombre,
                        "carrera": user.carrera,
                        "usuario_id": user.id,
                        "sesion_id": new_session.id,
                    })

            elif action == "logout":
                sesion_id = data.get("sesion_id")
                duracion = data.get("duracion")
                sesion = db.query(SessionModel).filter(SessionModel.id == sesion_id).first()
                if sesion:
                    sesion.hora_salida = datetime.now()
                    sesion.duracion = duracion
                computer.usuario_actual_id = None
                computer.estado = "conectado"
                db.commit()

                manager.update_info(nombre_equipo, {
                    "usuario": None,
                    "expediente": None,
                    "sesion_id": None,
                })

                await websocket.send_json({"action": "logout_confirmed"})

            elif action == "screenshot_response":
                computer_name = data.get("computer_name")
                image_data = data.get("image_data")
                if image_data:
                    manager.update_screenshot(computer_name, image_data)
                await store_screenshot(computer_name, image_data)

            elif action == "ping":
                await websocket.send_json({"action": "pong"})

    except WebSocketDisconnect:
        manager.disconnect(nombre_equipo)
        computer = db.query(Computer).filter(Computer.nombre_equipo == nombre_equipo).first()
        if computer:
            computer.estado = "desconectado"
            computer.usuario_actual_id = None
            db.commit()


async def store_screenshot(computer_name: str, image_data: str):
    try:
        image_bytes = base64.b64decode(image_data)
        filename = f"screenshot_{computer_name}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
        filepath = os.path.join("uploads", filename)
        with open(filepath, "wb") as f:
            f.write(image_bytes)
        return filename
    except Exception as e:
        print(f"Error storing screenshot: {e}")
        return None


# --- Rutas del Dashboard Web ---

@app.get("/", response_class=HTMLResponse)
async def dashboard(request: Request, db: Session = Depends(get_db)):
    admin = get_current_admin(request)
    if not admin:
        return templates.TemplateResponse("login.html", {"request": request})

    total_computers = db.query(Computer).count()
    connected = db.query(Computer).filter(Computer.estado.in_(["conectado", "ocupado"])).count()
    disconnected = db.query(Computer).filter(Computer.estado == "desconectado").count()
    occupied = db.query(Computer).filter(Computer.estado == "ocupado").count()
    active_sessions_count = db.query(SessionModel).filter(SessionModel.hora_salida.is_(None)).count()
    total_users = db.query(User).count()

    computers = db.query(Computer).order_by(Computer.nombre_equipo).all()
    computer_data = []
    for c in computers:
        user_name = None
        if c.usuario_actual:
            user_name = c.usuario_actual.nombre
        computer_data.append({
            "id": c.id,
            "nombre_equipo": c.nombre_equipo,
            "ip": c.ip,
            "estado": c.estado,
            "ultima_conexion": c.ultima_conexion,
            "usuario_nombre": user_name,
        })

    return templates.TemplateResponse("dashboard.html", {
        "request": request,
        "total_computers": total_computers,
        "connected": connected,
        "disconnected": disconnected,
        "occupied": occupied,
        "active_sessions": active_sessions_count,
        "total_users": total_users,
        "computers": computer_data,
    })


@app.get("/login", response_class=HTMLResponse)
async def login_page(request: Request):
    return templates.TemplateResponse("login.html", {"request": request})


@app.post("/api/login")
async def login(data: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.expediente == data.username).first()
    if not user or not user.password_hash:
        raise HTTPException(status_code=401, detail="Credenciales inválidas")
    if not verify_password(data.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Credenciales inválidas")
    token = create_access_token({"sub": user.expediente, "name": user.nombre})
    return {"access_token": token, "token_type": "bearer"}


# --- API de Usuarios ---

@app.get("/api/users", response_model=list[UserResponse])
async def get_users(db: Session = Depends(get_db)):
    return db.query(User).order_by(User.expediente).all()


@app.post("/api/users")
async def create_user(data: UserCreate, db: Session = Depends(get_db)):
    existing = db.query(User).filter(User.expediente == data.expediente).first()
    if existing:
        raise HTTPException(status_code=400, detail="El expediente ya existe")
    user = User(**data.model_dump())
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@app.put("/api/users/{user_id}")
async def update_user(user_id: int, data: UserUpdate, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="Usuario no encontrado")
    for key, value in data.model_dump(exclude_unset=True).items():
        setattr(user, key, value)
    db.commit()
    db.refresh(user)
    return user


@app.delete("/api/users/{user_id}")
async def delete_user(user_id: int, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="Usuario no encontrado")
    db.delete(user)
    db.commit()
    return {"message": "Usuario eliminado"}


# --- API de Computadoras ---

@app.get("/api/computers", response_model=list[ComputerResponse])
async def get_computers(db: Session = Depends(get_db)):
    computers = db.query(Computer).order_by(Computer.nombre_equipo).all()
    result = []
    for c in computers:
        user_name = c.usuario_actual.nombre if c.usuario_actual else None
        result.append(ComputerResponse(
            id=c.id, nombre_equipo=c.nombre_equipo, ip=c.ip,
            estado=c.estado, ultima_conexion=c.ultima_conexion,
            usuario_actual_id=c.usuario_actual_id, usuario_nombre=user_name,
        ))
    return result


@app.get("/api/computers/connected")
async def get_connected_computers():
    return manager.get_connected_clients()


# --- API de Sesiones ---

@app.get("/api/sessions", response_model=list[SessionResponse])
async def get_sessions(
    expediente: str = None, computadora: str = None,
    fecha_desde: str = None, fecha_hasta: str = None,
    db: Session = Depends(get_db),
):
    query = (
        db.query(SessionModel)
        .join(User, SessionModel.usuario_id == User.id)
        .join(Computer, SessionModel.computadora_id == Computer.id)
    )

    if expediente:
        query = query.filter(User.expediente == expediente)
    if computadora:
        query = query.filter(Computer.nombre_equipo == computadora)
    if fecha_desde:
        query = query.filter(SessionModel.fecha >= datetime.strptime(fecha_desde, "%Y-%m-%d").date())
    if fecha_hasta:
        query = query.filter(SessionModel.fecha <= datetime.strptime(fecha_hasta, "%Y-%m-%d").date())

    sessions = query.order_by(SessionModel.hora_entrada.desc()).limit(200).all()
    result = []
    for s in sessions:
        result.append(SessionResponse(
            id=s.id, usuario_id=s.usuario_id, computadora_id=s.computadora_id,
            fecha=s.fecha, hora_entrada=s.hora_entrada, hora_salida=s.hora_salida,
            duracion=s.duracion, usuario_nombre=s.usuario.nombre,
            usuario_expediente=s.usuario.expediente,
            computadora_nombre=s.computadora.nombre_equipo,
        ))
    return result


@app.get("/api/sessions/active", response_model=list[SessionResponse])
async def get_active_sessions(db: Session = Depends(get_db)):
    sessions = db.query(SessionModel).filter(SessionModel.hora_salida.is_(None)).all()
    result = []
    for s in sessions:
        result.append(SessionResponse(
            id=s.id, usuario_id=s.usuario_id, computadora_id=s.computadora_id,
            fecha=s.fecha, hora_entrada=s.hora_entrada, hora_salida=s.hora_salida,
            duracion=s.duracion, usuario_nombre=s.usuario.nombre,
            usuario_expediente=s.usuario.expediente,
            computadora_nombre=s.computadora.nombre_equipo,
        ))
    return result


# --- API de Eventos ---

@app.get("/api/events", response_model=list[EventResponse])
async def get_events(db: Session = Depends(get_db)):
    events = (
        db.query(Event)
        .join(Computer, Event.computadora_id == Computer.id)
        .order_by(Event.fecha_hora.desc())
        .limit(100)
        .all()
    )
    result = []
    for e in events:
        result.append(EventResponse(
            id=e.id, computadora_id=e.computadora_id,
            usuario_admin=e.usuario_admin, accion=e.accion,
            fecha_hora=e.fecha_hora,
            computadora_nombre=e.computadora.nombre_equipo,
        ))
    return result


# --- API de Acciones Remotas ---

@app.post("/api/remote/{computer_name}")
async def remote_action(computer_name: str, action: RemoteAction, request: Request, db: Session = Depends(get_db)):
    admin = get_current_admin(request)
    admin_name = admin.get("name", "admin") if admin else "unknown"

    success = await manager.send_to_client(computer_name, {
        "action": "remote_action",
        "remote_action": action.action,
        "params": action.params or {},
    })

    computer = db.query(Computer).filter(Computer.nombre_equipo == computer_name).first()
    if computer:
        event = Event(
            computadora_id=computer.id,
            usuario_admin=admin_name,
            accion=f"Ejecutó: {action.action}",
        )
        db.add(event)
        db.commit()

    return {"success": success}


@app.post("/api/upload-wallpaper")
async def upload_wallpaper(file: UploadFile = File(...)):
    os.makedirs("uploads/wallpapers", exist_ok=True)
    filepath = os.path.join("uploads/wallpapers", file.filename)
    with open(filepath, "wb") as f:
        content = await file.read()
        f.write(content)
    return {"filename": file.filename, "path": f"/uploads/wallpapers/{file.filename}"}


# --- API de Configuración ---

@app.get("/api/config/master-password")
async def get_master_password(request: Request, db: Session = Depends(get_db)):
    admin = get_current_admin(request)
    if not admin:
        raise HTTPException(status_code=401, detail="No autorizado")
    cfg = db.query(Config).filter(Config.clave == "master_password").first()
    return {"valor": cfg.valor if cfg else "2026"}


@app.put("/api/config/master-password")
async def set_master_password(request: Request, data: dict, db: Session = Depends(get_db)):
    admin = get_current_admin(request)
    if not admin:
        raise HTTPException(status_code=401, detail="No autorizado")
    nuevo = data.get("valor", "2026")
    cfg = db.query(Config).filter(Config.clave == "master_password").first()
    if cfg:
        cfg.valor = nuevo
    else:
        cfg = Config(clave="master_password", valor=nuevo)
        db.add(cfg)
    db.commit()
    await manager.broadcast({"action": "config", "master_password": nuevo})
    return {"success": True}


@app.get("/settings", response_class=HTMLResponse)
async def settings_page(request: Request):
    admin = get_current_admin(request)
    if not admin:
        return templates.TemplateResponse("login.html", {"request": request})
    return templates.TemplateResponse("settings.html", {"request": request})


# --- API de Dashboard ---

@app.get("/api/dashboard/stats")
async def dashboard_stats(db: Session = Depends(get_db)):
    total_computers = db.query(Computer).count()
    connected = db.query(Computer).filter(Computer.estado.in_(["conectado", "ocupado"])).count()
    disconnected = db.query(Computer).filter(Computer.estado == "desconectado").count()
    occupied = db.query(Computer).filter(Computer.estado == "ocupado").count()
    total_users = db.query(User).count()
    today_sessions = db.query(SessionModel).filter(SessionModel.fecha == date.today()).count()

    return {
        "total_computers": total_computers,
        "connected": connected,
        "disconnected": disconnected,
        "occupied": occupied,
        "total_users": total_users,
        "today_sessions": today_sessions,
    }


# --- Paginación del Dashboard ---

@app.get("/users", response_class=HTMLResponse)
async def users_page(request: Request, db: Session = Depends(get_db)):
    admin = get_current_admin(request)
    if not admin:
        return templates.TemplateResponse("login.html", {"request": request})
    users = db.query(User).order_by(User.expediente).all()
    return templates.TemplateResponse("users.html", {"request": request, "users": users})


@app.get("/computers", response_class=HTMLResponse)
async def computers_page(request: Request, db: Session = Depends(get_db)):
    admin = get_current_admin(request)
    if not admin:
        return templates.TemplateResponse("login.html", {"request": request})
    computers = db.query(Computer).order_by(Computer.nombre_equipo).all()
    return templates.TemplateResponse("computers.html", {"request": request, "computers": computers, "connected_clients": manager.get_connected_clients()})


@app.get("/sessions", response_class=HTMLResponse)
async def sessions_page(request: Request, db: Session = Depends(get_db)):
    admin = get_current_admin(request)
    if not admin:
        return templates.TemplateResponse("login.html", {"request": request})
    users = db.query(User).order_by(User.nombre).all()
    computers = db.query(Computer).order_by(Computer.nombre_equipo).all()
    return templates.TemplateResponse("sessions.html", {"request": request, "users": users, "computers": computers})


@app.get("/remote", response_class=HTMLResponse)
async def remote_page(request: Request, db: Session = Depends(get_db)):
    admin = get_current_admin(request)
    if not admin:
        return templates.TemplateResponse("login.html", {"request": request})
    computers = db.query(Computer).order_by(Computer.nombre_equipo).all()
    return templates.TemplateResponse("remote.html", {"request": request, "computers": computers})


# --- Monitoreo en Vivo ---

@app.get("/livemonitor", response_class=HTMLResponse)
async def livemonitor_page(request: Request, db: Session = Depends(get_db)):
    admin = get_current_admin(request)
    if not admin:
        return templates.TemplateResponse("login.html", {"request": request})
    computers = db.query(Computer).order_by(Computer.nombre_equipo).all()
    return templates.TemplateResponse("livemonitor.html", {"request": request, "computers": computers})


@app.get("/api/screenshots/latest")
async def get_latest_screenshots():
    screenshots = manager.get_all_screenshots()
    connected = manager.get_connected_clients()
    result = {}
    for c in connected:
        name = c["nombre_equipo"]
        result[name] = {
            "screenshot": screenshots.get(name),
            "info": c,
        }
    return result


@app.post("/api/monitor/start")
async def start_monitoring(request: Request):
    admin = get_current_admin(request)
    if not admin:
        raise HTTPException(status_code=401, detail="No autorizado")
    await manager.broadcast({"action": "start_screenshots", "interval": 5})
    return {"success": True}


@app.post("/api/monitor/stop")
async def stop_monitoring(request: Request):
    admin = get_current_admin(request)
    if not admin:
        raise HTTPException(status_code=401, detail="No autorizado")
    await manager.broadcast({"action": "stop_screenshots"})
    return {"success": True}


# --- Fin Monitoreo ---

@app.get("/events", response_class=HTMLResponse)
async def events_page(request: Request, db: Session = Depends(get_db)):
    admin = get_current_admin(request)
    if not admin:
        return templates.TemplateResponse("login.html", {"request": request})
    events = (
        db.query(Event)
        .join(Computer, Event.computadora_id == Computer.id)
        .order_by(Event.fecha_hora.desc())
        .limit(200)
        .all()
    )
    return templates.TemplateResponse("events.html", {"request": request, "events": events})


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=True)
