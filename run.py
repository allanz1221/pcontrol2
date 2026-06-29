import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import uvicorn
from app.config import SERVER_HOST, SERVER_PORT
from app.database import engine, Base, SessionLocal
from app.models import User, Config
from app.services.auth_service import hash_password


def init_db():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    admin = db.query(User).filter(User.expediente == "admin").first()
    if not admin:
        admin = User(
            expediente="admin",
            nombre="Administrador",
            carrera="Sistemas",
            password_hash=hash_password("admin123"),
        )
        db.add(admin)
        db.commit()
        print("Usuario admin creado (expediente: admin, contraseña: admin123)")

    master_pw = db.query(Config).filter(Config.clave == "master_password").first()
    if not master_pw:
        master_pw = Config(clave="master_password", valor="2026")
        db.add(master_pw)
        db.commit()
        print("Contraseña maestra creada (por defecto: 2026)")

    db.close()


if __name__ == "__main__":
    print("Inicializando base de datos...")
    init_db()
    print(f"Iniciando servidor PControl en {SERVER_HOST}:{SERVER_PORT}")
    reload_mode = os.environ.get("RELOAD", "").lower() == "true"
    uvicorn.run("app.main:app", host=SERVER_HOST, port=SERVER_PORT, reload=reload_mode)
