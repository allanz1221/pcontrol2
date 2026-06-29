import json
import asyncio
from typing import Dict, Optional
from fastapi import WebSocket


class ConnectionManager:
    def __init__(self):
        self.active_connections: Dict[str, WebSocket] = {}
        self.connection_info: Dict[str, dict] = {}
        self.latest_screenshots: Dict[str, str] = {}

    async def connect(self, websocket: WebSocket, nombre_equipo: str):
        await websocket.accept()
        self.active_connections[nombre_equipo] = websocket

    def disconnect(self, nombre_equipo: str):
        if nombre_equipo in self.active_connections:
            del self.active_connections[nombre_equipo]
        if nombre_equipo in self.connection_info:
            del self.connection_info[nombre_equipo]
        if nombre_equipo in self.latest_screenshots:
            del self.latest_screenshots[nombre_equipo]

    def update_info(self, nombre_equipo: str, info: dict):
        self.connection_info[nombre_equipo] = info

    def get_info(self, nombre_equipo: str) -> Optional[dict]:
        return self.connection_info.get(nombre_equipo)

    def update_screenshot(self, nombre_equipo: str, image_data: str):
        self.latest_screenshots[nombre_equipo] = image_data

    def get_screenshot(self, nombre_equipo: str) -> Optional[str]:
        return self.latest_screenshots.get(nombre_equipo)

    def get_all_screenshots(self) -> dict:
        return dict(self.latest_screenshots)

    async def send_to_client(self, nombre_equipo: str, message: dict):
        if nombre_equipo in self.active_connections:
            websocket = self.active_connections[nombre_equipo]
            try:
                await websocket.send_json(message)
                return True
            except Exception:
                self.disconnect(nombre_equipo)
                return False
        return False

    async def broadcast(self, message: dict):
        disconnected = []
        for nombre_equipo, websocket in self.active_connections.items():
            try:
                await websocket.send_json(message)
            except Exception:
                disconnected.append(nombre_equipo)
        for nombre in disconnected:
            self.disconnect(nombre)

    def get_connected_clients(self) -> list:
        clients = []
        for nombre_equipo, info in self.connection_info.items():
            clients.append({
                "nombre_equipo": nombre_equipo,
                **info,
                "conectado": nombre_equipo in self.active_connections,
            })
        return clients


manager = ConnectionManager()
