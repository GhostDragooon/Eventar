from rag_api.redact import redact


def test_email():
    assert redact("from jane.doe+cpd@clinic.hk about points") == "from [email] about points"


def test_hkid_with_and_without_brackets():
    assert redact("HKID A123456(7) and AB987654A") == "HKID [hkid] and [hkid]"


def test_long_numbers_only():
    assert redact("licence 1234567, cycle 2026, 90 points") == "licence [number], cycle 2026, 90 points"


def test_order_email_before_number():
    # The digits inside an email go with the email, not to [number].
    assert redact("1234567@x.org") == "[email]"
