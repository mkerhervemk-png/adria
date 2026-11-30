"""Offline release preflight. Trusted host inputs only; never installs anything."""
import hashlib
from pathlib import Path
from backup_manager import BackupManager


def sha256(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def preflight(collaboration, proposal, artifact, expected_artifact, evidence,
              backup, expected_manifest, restore_stage, minimum_tests=1):
    """Evidence must originate from an independent trusted runner, not an agent.

    A successful result is a preflight report, not deployment authorization.
    """
    report = {'ready_for_manual_review': False, 'deployment_authorized': False}
    try:
        review = collaboration.status(proposal)
        if review['status'] != 'peer_reviewed':
            raise ValueError('peer review missing')
        actual = sha256(artifact)
        if actual != expected_artifact or evidence['artifact_sha256'] != actual or evidence['proposal_digest'] != review['digest']:
            raise ValueError('evidence mismatch')
        if type(evidence['passed']) is not int or evidence['passed'] < minimum_tests or type(evidence['failed']) is not int or evidence['failed'] != 0 or evidence['exit_code'] != 0:
            raise ValueError('tests not successful')
        BackupManager.prepare_restore(backup, restore_stage, expected_manifest)
        if collaboration.status(proposal) != review or sha256(artifact) != actual:
            raise ValueError('release changed during preflight')
        report['ready_for_manual_review'] = True
    except (OSError, ValueError, KeyError, TypeError, RuntimeError) as exc:
        report['reason'] = type(exc).__name__
    return report
