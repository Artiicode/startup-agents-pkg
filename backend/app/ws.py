from __future__ import annotations

import json
from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.bus import stream_key_for_project, xread, xadd
from app.orchestrator.engine import Orchestrator

router = APIRouter()
orch = Orchestrator()

@router.websocket("/ws/{project_id}")
async def ws_project(websocket: WebSocket, project_id: str):
    await websocket.accept()

    # subscribe to project event stream
    stream = stream_key_for_project(project_id)
    last_id = "0-0"

    try:
        while True:
            # non-blocking: read inbound from client if any
            try:
                raw = await websocket.receive_text()
                msg = json.loads(raw)
                if msg.get("type") == "user_message":
                    content = msg.get("content", "")
                    await orch.handle_user_message(project_id, content)
            except WebSocketDisconnect:
                break
            except Exception:
                # ignore malformed inbound
                pass

            # read events
            res = xread(stream, last_id, block_ms=250)
            if not res:
                continue
            for _stream_name, entries in res:
                for entry_id, fields in entries:
                    last_id = entry_id
                    data = json.loads(fields["data"])
                    await websocket.send_text(json.dumps(data, ensure_ascii=False))
    except WebSocketDisconnect:
        return
