"""Advisory static scan of inert Python proposals; never executes source."""
import ast
import hashlib
import re
import sys

_SECRET = re.compile(r'(?:sk-[A-Za-z0-9_-]{20,}|-----BEGIN (?:[A-Z ]+ )?PRIVATE KEY-----|(?:api_key|password|token|secret)\s*=\s*[\"\'][^\"\'\n]{12,}[\"\'])', re.I)
_RISK = {'eval', 'exec', 'compile', '__import__', 'system', 'popen', 'Popen', 'run', 'unlink', 'rmtree', 'remove', 'chmod', 'chown', 'loads'}


def scan_files(files, allowed_imports=()):
    allowed = set(allowed_imports) | set(sys.stdlib_module_names)
    findings = []
    hashes = {}
    for path, content in sorted(files.items()):
        hashes[path] = hashlib.sha256(content).hexdigest()
        def flag(code, line=0):
            findings.append({'path': path, 'line': line, 'code': code})
        try:
            source = content.decode('utf-8')
            tree = ast.parse(source)
        except (UnicodeError, SyntaxError, ValueError, RecursionError):
            flag('invalid_source')
            continue
        for match in _SECRET.finditer(source):
            flag('possible_secret', source.count('\n', 0, match.start()) + 1)
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom) and not node.level:
                names = [node.module or '']
            else:
                names = []
            if any(n.split('.')[0] not in allowed for n in names):
                flag('unreviewed_import', node.lineno)
            if isinstance(node, ast.Call):
                name = getattr(node.func, 'id', getattr(node.func, 'attr', ''))
                if name in _RISK:
                    flag('sensitive_call', node.lineno)
    return {'hashes': hashes, 'findings': findings, 'review_required': True}
