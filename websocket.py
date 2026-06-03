from fastapi import WebSocket
from typing import Dict
import json


class ConnectionManager:

    def __init__(self):
        self.active_connections: Dict[int, WebSocket] = {}

    async def connect(
        self,
        user_id: int,
        websocket: WebSocket
    ):
        await websocket.accept()

        self.active_connections[user_id] = websocket

        await self.broadcast(
            {
                "type": "user_online",
                "user_id": user_id
            }
        )

    def disconnect(
        self,
        user_id: int
    ):
        if user_id in self.active_connections:
            del self.active_connections[user_id]

    async def send_personal_message(
        self,
        message: dict,
        user_id: int
    ):
        websocket = self.active_connections.get(
            user_id
        )

        if websocket:
            try:
                await websocket.send_json(
                    message
                )
            except:
                self.disconnect(user_id)

    async def broadcast(
        self,
        message: dict
    ):
        disconnected = []

        for user_id, websocket in self.active_connections.items():

            try:
                await websocket.send_json(
                    message
                )

            except:
                disconnected.append(
                    user_id
                )

        for user_id in disconnected:
            self.disconnect(user_id)

    def get_online_users(self):
        return list(
            self.active_connections.keys()
        )


manager = ConnectionManager()