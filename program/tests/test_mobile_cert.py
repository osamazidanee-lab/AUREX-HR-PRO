from zkdesk import mobile


def test_cert_ok_accepts_build_keys_only():
    for k in mobile.CERT_BUILD_SHA256:
        assert mobile.app_cert_ok(k) and mobile.app_cert_ok(k.upper())
    assert not mobile.app_cert_ok("") and not mobile.app_cert_ok(None)
    assert not mobile.app_cert_ok("ab" * 32)


def test_latest_build_keys_listed():
    assert mobile.app_cert_ok("bd6c1f842c9c1919fe75e2562cf98984898df05a92ea69b43f3f20d90a7f6300")
    assert mobile.app_cert_ok("945098096b88d0eb4da0683f588dab72256c5e24e6af6f9b48c94ba3325a4047")
