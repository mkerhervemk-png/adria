"""Stage authenticated proposals as inert data, never execute agent code."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile
import uuid
from proposal_scan import scan_files

MAX_FILE = 256 * 1024
MAX_TOTAL = 2 * 1024 * 1024


class DevelopmentSandbox:
    def __init__(self, root, registry, base_commit):
        self.root = Path(root).resolve(strict=True)
        if not self.root.is_dir():
            raise ValueError('workspace must be a directory')
        self.registry = registry
        self.base_commit = base_commit

    def stage(self, agent, token, proposal, files):
        validated = self.registry.submit(agent, token, proposal)
        if validated['base_commit'] != self.base_commit:
            raise ValueError('stale base commit')
        if not isinstance(files, dict) or set(files) != set(validated['paths']):
            raise ValueError('file list mismatch')
        if any(Path(p).name in {'development_sandbox.py', 'backup_manager.py'} for p in files):
            raise PermissionError('protected infrastructure')
        if any(not isinstance(v, bytes) or len(v) > MAX_FILE for v in files.values()):
            raise ValueError('invalid file content or size')
        if sum(map(len, files.values())) > MAX_TOTAL:
            raise ValueError('proposal too large')
        ident = uuid.uuid4().hex
        temp = Path(tempfile.mkdtemp(prefix='.stage-', dir=self.root))
        try:
            manifest = dict(validated, id=ident, hashes={}, static_review=scan_files(files))
            for path, content in sorted(files.items()):
                target = temp / 'payload' / path
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(content)
                manifest['hashes'][path] = hashlib.sha256(content).hexdigest()
            (temp / 'manifest.json').write_text(json.dumps(manifest, sort_keys=True), encoding='utf-8')
            os.rename(temp, self.root / ident)
        finally:
            if temp.exists():
                shutil.rmtree(temp)
        return manifest
