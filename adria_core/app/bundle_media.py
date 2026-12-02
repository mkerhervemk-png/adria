"""Capture and verify the ADRIA media directories in an offline bundle."""
from pathlib import Path
import shutil

from backup_manager import ALLOW, inventory


def _tree(root):
    return {
        'directories': sorted(path.relative_to(root).as_posix()
                              for path in root.rglob('*') if path.is_dir()),
        'files': inventory(root, exclude_manifest=False),
    }


def describe(root):
    if root.is_symlink() or not root.is_dir():
        raise ValueError('invalid ADRIA media directory')
    names = {path.name for path in root.iterdir()}
    if not names <= set(ALLOW) or any(not (root / name).is_dir() for name in names):
        raise ValueError('unexpected ADRIA media inventory')
    return {'missing': sorted(set(ALLOW) - names), **_tree(root)}


def capture(source, target):
    source = Path(source)
    if source.is_symlink() or not source.is_dir():
        raise ValueError('invalid media source')
    target.mkdir(mode=0o700)
    for name in ALLOW:
        directory = source / name
        if directory.is_symlink():
            raise ValueError('symbolic link forbidden')
        if not directory.exists():
            continue
        if not directory.is_dir():
            raise ValueError('invalid ADRIA media directory')
        original = _tree(directory)
        shutil.copytree(directory, target / name, symlinks=True)
        if original != _tree(target / name) or original != _tree(directory):
            raise ValueError('source changed during media capture')
    result = describe(target)
    present = {name for name in ALLOW if (source / name).exists()}
    if present != set(ALLOW) - set(result['missing']):
        raise ValueError('source changed during media capture')
    return result
