from __future__ import annotations

import os
import docker
from docker.errors import NotFound
from app.settings import settings

class DockerAgentManager:
    """Spawns agent worker containers per agent_id.

    Local-dev design:
    - Backend talks to Docker daemon via mounted socket.
    - Workers connect to Redis/Qdrant/Ollama through compose network.
    """

    def __init__(self):
        self.client = docker.DockerClient(base_url=f"unix://{settings.docker_socket}")

    def _container_name(self, agent_id: str) -> str:
        return f"agentos-worker-{agent_id[:8]}"

    def ensure_worker_running(self, project_id: str, agent_id: str, role: str, name: str):
        cname = self._container_name(agent_id)
        try:
            c = self.client.containers.get(cname)
            if c.status != "running":
                c.start()
            return
        except NotFound:
            pass

        env = {
            "AGENT_ID": agent_id,
            "PROJECT_ID": project_id,
            "AGENT_ROLE": role,
            "AGENT_NAME": name,
            "REDIS_URL": settings.redis_url,
            "QDRANT_URL": settings.qdrant_url,
            "OLLAMA_BASE_URL": settings.ollama_base_url,
            "WORKER_MODEL": settings.worker_model,
            "BACKEND_URL": settings.backend_base_url,
        }

        # network: use default compose network if present; docker SDK can join by name.
        # We'll try "agentos-sprint9_default" if running under compose; otherwise default bridge.
        net = os.environ.get("COMPOSE_NETWORK", "")  # optional override
        network = net if net else None

        self.client.containers.run(
            settings.agent_worker_image,
            name=cname,
            detach=True,
            environment=env,
            restart_policy={"Name": "unless-stopped"},
            network=network,
        )
