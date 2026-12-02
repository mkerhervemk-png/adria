"""Start the proposal and review API on a development machine."""
import argparse
import json
import os
from pathlib import Path
import sys

from aiohttp import web

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "adria_core" / "app"))
from agent_bridge import AGENT_ID, SHA
from agent_collaboration import AgentCollaboration
from agent_registry import AgentRegistry
from development_sandbox import DevelopmentSandbox
from universal_agent_api import create_app


def prepare(root, base, agents, reviewers):
    if not SHA.fullmatch(base):
        raise ValueError("Le commit de base doit être un SHA Git complet.")
    if (not agents or len(agents) != len(set(agents)) or
            not all(AGENT_ID.fullmatch(agent) for agent in agents) or not set(reviewers).issubset(agents)):
        raise ValueError("Identités invalides ou réviseur absent des agents.")
    root = Path(root)
    root.mkdir(mode=0o700, parents=False, exist_ok=False)
    proposals = root / "proposals"
    proposals.mkdir(mode=0o700)
    credentials = root / "credentials"
    credentials.mkdir(mode=0o700)
    registry = AgentRegistry()
    for agent in agents:
        token = registry.issue(agent)
        fd = os.open(credentials / (agent + ".json"), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as file:
            json.dump({"X-ADRIA-Agent": agent, "Authorization": "Bearer " + token}, file)

    sandbox = DevelopmentSandbox(proposals, registry, base)
    collaboration = AgentCollaboration(sandbox, reviewers)
    return create_app(sandbox, collaboration, allowed_agents=agents)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--session", required=True, help="Nouveau dossier privé hors dépôt et hors données HA")
    parser.add_argument("--base", required=True, help="SHA du checkout de développement")
    parser.add_argument("--agent", action="append", required=True)
    parser.add_argument("--reviewer", action="append", default=[])
    parser.add_argument("--port", type=int, default=8765)
    options = parser.parse_args()
    try:
        if not 1024 <= options.port <= 65535:
            raise ValueError("Port local hors plage.")
        app = prepare(options.session, options.base, options.agent, options.reviewer)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print("Atelier ADRIA prêt sur 127.0.0.1. Les identifiants sont dans le sous-dossier credentials.")
    web.run_app(app, host="127.0.0.1", port=options.port, access_log=None, print=None)


if __name__ == "__main__":
    main()
