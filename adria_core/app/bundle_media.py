"""Capture and verify the ADRIA media directories in an offline bundle."""
from pathlib import Path, PurePosixPath
import shutil

from backup_manager import ALLOW, inventory


def archive_path(value):
    if not isinstance(value, str) or not value or "\x00" in value:
        raise ValueError('invalid archive_dossier')
    path = PurePosixPath(value)
    if path.anchor != '/' or '..' in path.parts:
        raise ValueError('archive_dossier must be an absolute path without parent traversal')
    return path


def archive_media_name(path):
    relative = path.parts[2:]
    if path.parts[1:2] == ('media',) and relative and relative[0] in ALLOW:
        return '/'.join(relative)
    return None


def check_archive_acknowledgment(path, uncovered_path):
    if archive_media_name(path) is not None:
        if uncovered_path is not None:
            raise ValueError('--uncovered-path does not match an uncovered archive_dossier')
    elif uncovered_path != path:
        raise ValueError(f'archive_dossier {path} is outside the ADRIA media allowlist; '
                          'declare it with --uncovered-path and back it up separately')


def describe_archive(path, media, *, uncovered_path=None):
    check_archive_acknowledgment(path, uncovered_path)
    name = archive_media_name(path)
    status = 'uncovered'
    if name is not None:
        if any(name == file or name.startswith(file + '/') for file in media['files']):
            raise ValueError('archive_dossier is not a directory')
        status = 'captured' if name in media['directories'] else 'absent'
    return {'path': str(path), 'status': status}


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
