from elitebet.decoder import decrypt_envelope, encrypt_envelope


def test_encrypt_decrypt_round_trip() -> None:
    payload = {"sportcode": "Basketball", "sportgroup": "NBA", "clientid": ""}
    envelope = encrypt_envelope(payload)
    assert "resp" in envelope and "iv" in envelope and "tag" in envelope
    plain = decrypt_envelope(envelope)
    assert plain == payload