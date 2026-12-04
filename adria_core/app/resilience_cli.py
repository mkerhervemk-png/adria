"""Administrator-only offline backup and rehearsal CLI; never activates a restore."""
import argparse
import json
from pathlib import Path
from resilience_gate import capture, check_complete, configured_archive, coverage, read_archive_option
from migration_rehearsal import rehearse


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='action', required=True)
    p = sub.add_parser('capture')
    p.add_argument('primary'); p.add_argument('data'); p.add_argument('destination')
    p.add_argument('--writers-stopped', action='store_true', required=True)
    p.add_argument('--media', help='root of the four allowlisted ADRIA media directories')
    p.add_argument('--expect-no-omega-db', action='store_true',
                   help='require and record absence of adria_omega.db (requires --media)')
    archive = p.add_mutually_exclusive_group()
    archive.add_argument('--options', type=Path, help='options.json from the same offline slot')
    archive.add_argument('--archive-dossier', help='archive_dossier value verified on the offline slot')
    p.add_argument('--uncovered-path', action='append', default=[],
                   help='acknowledge the exact archive path that requires a separate backup')
    for action in ('verify', 'rehearse'):
        p = sub.add_parser(action)
        p.add_argument('bundle'); p.add_argument('digest')
        p.add_argument('--require-media', action='store_true',
                       help='require a bundle that inventories the ADRIA media directories')
        p.add_argument('--require-archive', action='store_true',
                       help='require the configured archive_dossier to be in the bundle')
        if action == 'rehearse': p.add_argument('destination')
    args = parser.parse_args(argv)
    if args.action == 'capture':
        if args.expect_no_omega_db and args.media is None:
            parser.error('--expect-no-omega-db requires --media')
        try:
            path = args.archive_dossier
            if args.options is not None:
                path = str(read_archive_option(args.options))
            elif path is None:
                configured = configured_archive(args.data)
                path = str(configured) if configured is not None else None
            if args.media is not None and path is None:
                parser.error('--media requires slot options.json, --options or --archive-dossier')
            checksum = capture(args.primary, args.data, args.destination,
                               writers_stopped=args.writers_stopped, media=args.media,
                               expect_no_omega_db=args.expect_no_omega_db, archive_dossier=path,
                               uncovered=args.uncovered_path)
        except (OSError, ValueError) as error:
            parser.error(str(error))
        result = {'manifest_sha256': checksum, 'options_checked': path is not None,
                  'uncovered_custom_paths': sorted(set(args.uncovered_path))}
    elif args.action == 'verify':
        data = check_complete(args.bundle, args.digest, require_media=args.require_media,
                              require_archive=args.require_archive)
        result = {'verified': True, **coverage(data)}
    else:
        result = rehearse(args.bundle, args.destination, args.digest,
                          require_media=args.require_media, require_archive=args.require_archive)
    print(json.dumps(result))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
