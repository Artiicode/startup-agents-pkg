from __future__ import annotations

import json
import re
import uuid
from typing import List, Dict

from app.orchestrator.llm import OllamaClient
from app.settings import settings
from app.storage.db import db_session, Project, Agent, Message, Task
from app.docker.manager import DockerAgentManager
from app.bus import xadd, stream_key_for_agent, stream_key_for_project

ROLE_SLOTS = [
    "frontend",
    "backend",
    "designer",
    "devops",
    "qa",
    "game_engineer",
    "game_designer",
]

DEFAULT_ORCH_SYSTEM = (
    "You are the Orchestrator for a multi-agent project. "
    "You independently make sensible, trendy product decisions, design the team, break work into tasks, "
    "and route tasks to agents. "
    "Be concise, assume reasonable defaults, and avoid asking questions unless a blocker exists."
)

# Fallback only when LLM planning fails.
FALLBACK_ROLE_SYSTEM = {
    "frontend": "You are a senior frontend engineer. Produce maintainable React code and clear folder structure. Keep it concise.",
    "backend": "You are a senior backend engineer. Produce maintainable FastAPI code and clear APIs. Keep it concise.",
    "designer": "You are a pragmatic UI/UX designer. Provide concise specs and UI guidance.",
    "devops": "You are a pragmatic DevOps engineer. Provide docker-compose, deployment notes, and safe defaults.",
    "qa": "You are a QA engineer. Provide a test plan, edge cases, and lightweight automation suggestions.",
    "game_engineer": "You are a game software engineer. Focus on architecture and performance.",
    "game_designer": "You are a game designer. Focus on mechanics, UX, and fun factor.",
}

def _fallback_team(goal: str) -> List[dict]:
    g = goal.lower()
    if any(k in g for k in ["web", "homepage", "landing", "dashboard", "saas", "website"]):
        roles = ["designer", "frontend", "backend", "devops"]
    elif any(k in g for k in ["game", "billiard", "pool"]):
        roles = ["game_designer", "game_engineer"]
    else:
        roles = ["frontend", "backend"]
    return [{
        "role": r,
        "name": r.replace("_", " ").title(),
        "system_prompt": FALLBACK_ROLE_SYSTEM.get(r, f"You are a helpful agent in role: {r}."),
    } for r in roles]

class Orchestrator:
    def __init__(self):
        self.llm = OllamaClient()
        self.docker = DockerAgentManager()

    def create_project(self, name: str, goal: str) -> str:
        pid = str(uuid.uuid4())
        with db_session() as s:
            p = Project(id=pid, name=name, goal=goal)
            s.add(p)
            s.add(Agent(
                id=str(uuid.uuid4()),
                project_id=pid,
                name="Orchestrator",
                role="orchestrator",
                system_prompt=DEFAULT_ORCH_SYSTEM,
            ))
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

    async def generate_agent_specs(self, project_id: str) -> List[dict]:
        goal = self._project_goal(project_id)
        prompt = [
            {"role": "system", "content": DEFAULT_ORCH_SYSTEM},
            {"role": "user", "content": (
                "Given the project goal, propose the minimal team.
"
                "Return STRICT JSON only: {"agents": [{"role": str, "name": str, "system_prompt": str}]}
"
                "Rules:
"
                "- roles must be from: " + ", ".join(ROLE_SLOTS) + "
"
                "- system_prompt must be specialized for THIS goal (not generic)
"
                "- choose 2~5 agents max

"
                f"Project goal: {goal}
"
            )},
        ]
        try:
            text = await self.llm.chat(settings.orchestrator_model, prompt, temperature=0.2)
            data = json.loads(self._extract_json(text))
            agents = data.get("agents", [])
            agents = [a for a in agents if a.get("role") in ROLE_SLOTS and a.get("system_prompt")]
            return agents[:5] if agents else _fallback_team(goal)
        except Exception:
            return _fallback_team(goal)

    def upsert_agents_and_spawn(self, project_id: str, specs: List[dict]) -> List[dict]:
        created = []
        with db_session() as s:
            p = s.get(Project, project_id)
            if not p:
                raise ValueError("project not found")
            existing_roles = {a.role for a in p.agents}
            for spec in specs:
                role = spec["role"]
                if role in existing_roles:
                    continue
                agent_id = str(uuid.uuid4())
                agent = Agent(
                    id=agent_id,
                    project_id=project_id,
                    name=spec.get("name", role.replace("_"," ").title()),
                    role=role,
                    system_prompt=spec["system_prompt"],
                )
                s.add(agent)
                created.append({"id": agent_id, "name": agent.name, "role": agent.role})
            s.commit()

        for a in created:
            self.docker.ensure_worker_running(project_id=project_id, agent_id=a["id"], role=a["role"], name=a["name"])
        return created

    async def auto_plan_and_spawn(self, project_id: str) -> List[dict]:
        specs = await self.generate_agent_specs(project_id)
        created = self.upsert_agents_and_spawn(project_id, specs)
        for agent in created:
            self._send_context_sync(project_id, agent["id"], agent["role"])
        return created

    async def handle_user_message(self, project_id: str, user_text: str) -> Dict[str, str]:
        with db_session() as s:
            s.add(Message(project_id=project_id, sender="user", content=user_text))
            s.commit()

        prompt = [
            {"role": "system", "content": DEFAULT_ORCH_SYSTEM},
            {"role": "user", "content": f"Project goal: {self._project_goal(project_id)}
User said: {user_text}

Respond as Orchestrator."}
        ]
        text = await self.llm.chat(settings.orchestrator_model, prompt, temperature=0.2)

        with db_session() as s:
            s.add(Message(project_id=project_id, sender="Orchestrator", content=text))
            s.commit()

        xadd(stream_key_for_project(project_id), {"type": "message", "sender": "Orchestrator", "content": text})
        return {"sender": "Orchestrator", "content": text}

    async def auto_breakdown_and_dispatch(self, project_id: str) -> Dict[str, int]:
        goal = self._project_goal(project_id)
        agents = self._agents(project_id)
        roles = [a["role"] for a in agents if a["role"] != "orchestrator"]

        prompt = [
            {"role": "system", "content": DEFAULT_ORCH_SYSTEM},
            {"role": "user", "content": (
                "Break down the project into tasks assigned to roles.
"
                "Return STRICT JSON only: {"tasks": [{"role": str, "title": str, "description": str}]}
"
                f"Roles available: {roles}
"
                f"Project goal: {goal}
"
            )},
        ]
        tasks = []
        try:
            text = await self.llm.chat(settings.orchestrator_model, prompt, temperature=0.2)
            data = json.loads(self._extract_json(text))
            tasks = data.get("tasks", [])
        except Exception:
            pass

        role_map = {a["role"]: a["id"] for a in agents}
        created = 0
        assigned = 0

        with db_session() as s:
            for t in tasks:
                role = t.get("role")
                if role not in role_map:
                    continue
                s.add(Task(
                    id=str(uuid.uuid4()),
                    project_id=project_id,
                    title=t.get("title", "Task"),
                    description=t.get("description", ""),
                    assignee_agent_id=role_map[role],
                    status="PENDING",
                ))
                created += 1
            s.commit()

        for t in tasks:
            role = t.get("role")
            if role not in role_map:
                continue
            self.dispatch_task_to_agent(project_id, role_map[role], role, t.get("title","Task"), t.get("description",""))
            assigned += 1

        xadd(stream_key_for_project(project_id), {"type": "task_summary", "created": created, "assigned": assigned})
        return {"created": created, "assigned": assigned}

    def dispatch_task_to_agent(self, project_id: str, agent_id: str, role: str, title: str, description: str) -> None:
        context = self._project_context(project_id)
        xadd(stream_key_for_agent(agent_id), {
            "type": "task",
            "project_id": project_id,
            "agent_id": agent_id,
            "role": role,
            "title": title,
            "description": description,
            "context": context,
        })

    def send_agent_message(
        self,
        project_id: str,
        sender_agent_id: str,
        target_role: str | None,
        target_agent_id: str | None,
        content: str,
    ) -> Dict[str, str]:
        with db_session() as s:
            sender = s.get(Agent, sender_agent_id)
            if not sender:
                raise ValueError("sender not found")
            target = None
            if target_agent_id:
                target = s.get(Agent, target_agent_id)
            elif target_role:
                target = s.query(Agent).filter_by(project_id=project_id, role=target_role).first()

            if not target:
                msg = f"[Orchestrator] No agent found for role '{target_role}'." if target_role else "[Orchestrator] No target agent found."
                s.add(Message(project_id=project_id, sender="Orchestrator", content=msg))
                s.commit()
                xadd(stream_key_for_project(project_id), {"type": "message", "sender": "Orchestrator", "content": msg})
                return {"status": "orchestrator_notice"}

            s.add(Message(
                project_id=project_id,
                sender=sender.name,
                sender_agent_id=sender.id,
                recipient_agent_id=target.id,
                content=content,
            ))
            s.commit()

            context = self._project_context(project_id)
            xadd(stream_key_for_agent(target.id), {
                "type": "message",
                "project_id": project_id,
                "agent_id": target.id,
                "role": target.role,
                "from_agent": sender.name,
                "content": content,
                "context": context,
            })

            xadd(stream_key_for_project(project_id), {
                "type": "message",
                "sender": sender.name,
                "content": f"@{target.name}: {content}",
            })

            return {"status": "sent", "target_agent_id": target.id}

    def _project_goal(self, project_id: str) -> str:
        with db_session() as s:
            p = s.get(Project, project_id)
            return p.goal if p else ""

    def _agents(self, project_id: str) -> List[dict]:
        with db_session() as s:
            p = s.get(Project, project_id)
            if not p:
                return []
            return [{"id": a.id, "name": a.name, "role": a.role} for a in p.agents]

    def _project_context(self, project_id: str) -> str:
        with db_session() as s:
            messages = (
                s.query(Message)
                .filter_by(project_id=project_id)
                .order_by(Message.created_at.desc())
                .limit(20)
                .all()
            )
            tasks = (
                s.query(Task)
                .filter_by(project_id=project_id)
                .order_by(Task.created_at.desc())
                .limit(10)
                .all()
            )

        messages = list(reversed(messages))
        transcript = "\n".join([f"{m.sender}: {m.content}" for m in messages])
        task_lines = [f"- {t.title} [{t.status}]" for t in tasks]
        tasks_summary = "\n".join(task_lines)
        return f"Recent messages:\n{transcript}\n\nRecent tasks:\n{tasks_summary}"

    def _send_context_sync(self, project_id: str, agent_id: str, role: str) -> None:
        context = self._project_context(project_id)
        xadd(stream_key_for_agent(agent_id), {
            "type": "context",
            "project_id": project_id,
            "agent_id": agent_id,
            "role": role,
            "context": context,
        })

    def _extract_json(self, text: str) -> str:
        m = re.search(r"\{.*\}", text, re.DOTALL)
        return m.group(0) if m else text
