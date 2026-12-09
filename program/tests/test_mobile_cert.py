from zkdesk import mobile


def test_only_official_signing_key_is_accepted():
    ok = mobile.CERT_APP_SHA256
    assert len(ok) == 64 and set(ok) != {"0"}
    assert mobile.app_cert_ok(ok) and mobile.app_cert_ok(ok.upper())
    assert not mobile.app_cert_ok("") and not mobile.app_cert_ok(None)
    assert not mobile.app_cert_ok("ab" * 32)
