"""Provider-neutral proposal validation. No execution or production access."""
import re
from pathlib import PurePosixPath

AGENT_ID = re.compile(r'[a-zA-Z0-9_-]{1,64}\Z')
SHA = re.compile(r'[a-f0-9]{40}\Z')


def validate_proposal(proposal, registry):
    """Registry must come from a trusted administrator, never the proposal.

    Identity must already have been authenticated by the calling transport.
    This function validates metadata only; it does not authorize deployment.
    """
    if not isinstance(proposal, dict):
        raise ValueError('invalid proposal')
    agent = proposal.get('agent')
    if not isinstance(agent, str) or not AGENT_ID.fullmatch(agent):
        raise ValueError('invalid agent')
    if registry.get(agent) != 'propose':
        raise PermissionError('agent not authorized')
    sha = proposal.get('base_commit')
    if not isinstance(sha, str) or not SHA.fullmatch(sha):
        raise ValueError('invalid base commit')
    paths = proposal.get('paths')
    if not isinstance(paths, list) or not 1 <= len(paths) <= 50:
        raise ValueError('invalid paths')
    for path in paths:
        if not isinstance(path, str) or not re.fullmatch(r'adria_core/(app|tests)/[A-Za-z0-9_/.-]+\.py', path):
            raise ValueError('path outside scope')
        if any(p in ('', '.', '..') or p.startswith('.') for p in path.split('/')):
            raise ValueError('unsafe path')
        if PurePosixPath(path).name in {'guardian.py', 'agent_bridge.py', 'agent_registry.py', 'confidentialite.py', 'agent_collaboration.py', 'continuous_evolution.py', 'development_sandbox.py', 'backup_manager.py', 'universal_agent_api.py', 'agent_handoff.py', 'council_budget.py', 'council_context.py', 'hybrid_privacy.py', 'backup_policy.py', 'backup_runtime.py', 'main.py', 'brain.py', 'mcp.py', 'routeur.py', 'voice_context.py', 'voice_gateway.py', 'ai_council.py', 'council_review.py', 'omega_router.py', 'learning_context.py', 'proactive_context.py', 'self_learning.py', 'proposal_scan.py', 'omega_ingress.py', 'omega_runtime.py',
                                          'resilience_gate.py', 'secondary_backup.py', 'secondary_restore.py',
                                          'memory_bundle.py', 'memory_continuity.py', 'migration_rehearsal.py'}:
            raise PermissionError('security module requires separate review')
    return {'agent': agent, 'base_commit': sha, 'paths': sorted(set(paths)), 'status': 'review_required'}
