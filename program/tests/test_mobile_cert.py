from zkdesk import mobile


def test_cert_ok_accepts_build_keys_only():
    for k in mobile.CERT_BUILD_SHA256:
        assert mobile.app_cert_ok(k) and mobile.app_cert_ok(k.upper())
    assert not mobile.app_cert_ok("") and not mobile.app_cert_ok(None)
    assert not mobile.app_cert_ok("ab" * 32)
