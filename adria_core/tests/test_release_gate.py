from types import SimpleNamespace
from unittest.mock import Mock, patch
from release_gate import preflight, sha256


def test_preflight(tmp_path):
    artifact = tmp_path / 'release.zip'
    artifact.write_bytes(b'candidate')
    digest = sha256(artifact)
    review = Mock()
    review.status.return_value = {'status': 'peer_reviewed', 'digest': 'proposal'}
    evidence = dict(artifact_sha256=digest, proposal_digest='proposal', passed=625, failed=0, exit_code=0)
    def run():
        return preflight(review, 'id', artifact, digest, evidence, 'backup', 'manifest', tmp_path / 'restore', 625)
    with patch('release_gate.BackupManager.prepare_restore') as restore:
        assert run() == {'ready_for_manual_review': True, 'deployment_authorized': False}
        evidence['failed'] = 1
        assert not run()['ready_for_manual_review']
        assert restore.call_count == 1
        evidence['failed'] = 0
        restore.side_effect = ValueError('invalid backup')
        assert not run()['ready_for_manual_review']
        artifact.write_bytes(b'changed')
        assert not run()['ready_for_manual_review']
        assert restore.call_count == 2
