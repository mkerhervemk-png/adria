"""Administrator-only offline backup and rehearsal CLI; never activates a restore."""
import argparse
import json
from resilience_gate import capture, check_complete, coverage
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
    for action in ('verify', 'rehearse'):
        p = sub.add_parser(action)
        p.add_argument('bundle'); p.add_argument('digest')
        p.add_argument('--require-media', action='store_true',
                       help='require a bundle that inventories the ADRIA media directories')
        if action == 'rehearse': p.add_argument('destination')
    args = parser.parse_args(argv)
    if args.action == 'capture':
        if args.expect_no_omega_db and args.media is None:
            parser.error('--expect-no-omega-db requires --media')
        checksum = capture(args.primary, args.data, args.destination,
                           writers_stopped=args.writers_stopped, media=args.media,
                           expect_no_omega_db=args.expect_no_omega_db)
        result = {'manifest_sha256': checksum}
    elif args.action == 'verify':
        data = check_complete(args.bundle, args.digest, require_media=args.require_media)
        result = {'verified': True, **coverage(data)}
    else:
        result = rehearse(args.bundle, args.destination, args.digest,
                          require_media=args.require_media)
    print(json.dumps(result))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
