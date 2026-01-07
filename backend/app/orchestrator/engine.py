from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import List, Dict, Optional

from app.orchestrator.llm import OllamaClient
from app.settings import settings
from app.storage.db import db_session, Project, Agent, Message
from app.docker.manager import DockerAgentManager
from app.bus import xadd, stream_key_for_agent, stream_key_for_project

ROLE_PRESETS = {
    "orchestrator": {
        "name": "Orchestrator",
        "system": "You orchestrate projects. Ask clarifying questions if needed. Keep responses short and practical."
    },
    "frontend": {
        "name": "Frontend Engineer",
        "system": "You are a senior frontend engineer. Produce maintainable React code, clear folder structure, and practical UI."
    },
    "backend": {
        "name": "Backend Engineer",
        "system": "You are a senior backend engineer. Produce maintainable FastAPI code, clean architecture, tests if useful."
    },
    "designer": {
        "name": "UI/UX Designer",
        "system": "You are a pragmatic product designer. Produce IA, UI guidelines, and concise specs for engineers."
    },
    "game_engineer": {
        "name": "Game Engineer",
        "system": "You are a game software engineer. Focus on gameplay loop, performance, clean architecture."
    },
    "game_designer": {
        "name": "Game Designer",
        "system": "You are a game designer. Focus on core mechanics, UX, levels, and fun factor."
    },
}

def _suggest_team(goal: str) -> List[str]:
    g = goal.lower()
    if any(k in g for k in ["web", "homepage", "landing", "dashboard", "saas", "website"]):
        return ["frontend", "backend", "designer"]
    if any(k in g for k in ["game", "billiard", "pool", "unity", "godot"]):
        return ["game_engineer", "game_designer"]
    # default generalist split
    return ["frontend", "backend"]

class Orchestrator:
    def __init__(self):
        self.llm = OllamaClient()
        self.docker = DockerAgentManager()

    def create_project(self, name: str, goal: str) -> str:
        pid = str(uuid.uuid4())
        with db_session() as s:
            p = Project(id=pid, name=name, goal=goal)
            s.add(p)
            # Always create orchestrator agent record (not a worker container)
            a = Agent(
                id=str(uuid.uuid4()),
                project_id=pid,
                name=ROLE_PRESETS["orchestrator"]["name"],
                role="orchestrator",
                system_prompt=ROLE_PRESETS["orchestrator"]["system"],
            )
            s.add(a)
            s.commit()
        return pid

    def list_project(self, project_id: str):
        with db_session() as s:
            p = s.get(Project, project_id)
            if not p:
                return None
            return {
                "id": p.id,
                "name": p.name,
                "goal": p.goal,
                "agents": [{"id": a.id, "name": a.name, "role": a.role} for a in p.agents],
            }

    def spawn_project_agents(self, project_id: str) -> List[dict]:
        with db_session() as s:
            p = s.get(Project, project_id)
            if not p:
                raise ValueError("project not found")

            roles = _suggest_team(p.goal)
            created = []

            for role in roles:
                preset = ROLE_PRESETS[role]
                agent_id = str(uuid.uuid4())
                agent = Agent(
                    id=agent_id,
                    project_id=project_id,
                    name=preset["name"],
                    role=role,
                    system_prompt=preset["system"],
                )
                s.add(agent)
                created.append({"id": agent_id, "name": agent.name, "role": agent.role})

            s.commit()

        # Start worker containers (for non-orchestrator agents)
        for a in created:
            self.docker.ensure_worker_running(project_id=project_id, agent_id=a["id"], role=a["role"], name=a["name"])
        return created

    async def handle_user_message(self, project_id: str, user_text: str) -> Dict[str, str]:
        # Persist user message
        with db_session() as s:
            s.add(Message(project_id=project_id, sender="user", content=user_text))
            s.commit()

        # Minimal clarifying-question policy (Sprint 9)
        prompt = [
            {"role": "system", "content": ROLE_PRESETS["orchestrator"]["system"]},
            {"role": "user", "content": f"Project goal: {self._project_goal(project_id)}\nUser said: {user_text}\n\nIf requirements are missing, ask up to 3 concise questions. Otherwise, propose next actions and assign roles briefly."}
        ]
        text = await self.llm.chat(settings.orchestrator_model, prompt, temperature=0.2)

        # Persist orchestrator response
        with db_session() as s:
            s.add(Message(project_id=project_id, sender="Orchestrator", content=text))
            s.commit()

        # Also publish to project events stream for WS clients
        xadd(stream_key_for_project(project_id), {"type": "message", "sender": "Orchestrator", "content": text})

        return {"sender": "Orchestrator", "content": text}

    def dispatch_task_to_role(self, project_id: str, role: str, title: str, description: str) -> bool:
        # Find an agent by role
        with db_session() as s:
            p = s.get(Project, project_id)
            if not p:
                return False
            agent = next((a for a in p.agents if a.role == role), None)
            if not agent:
                return False

        xadd(stream_key_for_agent(agent.id), {
            "type": "task",
            "project_id": project_id,
            "agent_id": agent.id,
            "role": role,
            "title": title,
            "description": description,
        })
        return True

    def _project_goal(self, project_id: str) -> str:
        with db_session() as s:
            p = s.get(Project, project_id)
            return p.goal if p else ""
