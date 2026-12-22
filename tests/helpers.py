from pii_shield.detectors.verhoeff import verhoeff_check_digit


def make_aadhaar(prefix11: str) -> str:
    return prefix11 + verhoeff_check_digit(prefix11)


def found(detector, text):
    return [text[m.start : m.end] for m in detector.find(text)]
