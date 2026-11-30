from proposal_scan import scan_files


def test_scan_flags_without_leaking_secret():
    secret = 'sk-' + 'a' * 30
    result = scan_files({'x.py': ('token = ' + repr(secret) + '\nimport unknown_pkg\neval("1")').encode()})
    assert {f['code'] for f in result['findings']} == {'possible_secret', 'unreviewed_import', 'sensitive_call'}
    assert secret not in repr(result)
    assert result['review_required']


def test_clean_still_requires_review():
    result = scan_files({'x.py': b'import math\nx = math.sqrt(4)'})
    assert not result['findings'] and result['review_required']
    assert len(result['hashes']['x.py']) == 64


def test_invalid_source():
    assert scan_files({'x.py': b'\xff'})['findings'][0]['code'] == 'invalid_source'
