from app.services.auth_service import generate_otp_code, hash_otp, verify_otp_code


def test_otp_is_six_digits():
    for _ in range(20):
        code = generate_otp_code()
        assert len(code) == 6
        assert code.isdigit()


def test_otp_hash_is_verifiable_and_not_plaintext():
    code = "123456"
    stored = hash_otp(code)
    assert stored != code
    assert verify_otp_code(code, stored) is True
    assert verify_otp_code("654321", stored) is False
