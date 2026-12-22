"""Hand-written cases, NOT produced by the generator's templates. Synthetic values only.

Inline markers `[[TYPE:value]]` give the gold spans. Same author as the detector rules, so this is
less circular than generated data but not independent; RESULTS.md says so.
"""

import re

from pii_shield.detectors.verhoeff import verhoeff_check_digit, verhoeff_valid


def _a(prefix11: str, sep: str = "") -> str:
    d = prefix11 + verhoeff_check_digit(prefix11)
    return sep.join([d[:4], d[4:8], d[8:]])


A1, A2, A3 = _a("29876543210"), _a("34567890123", " "), _a("78901234567", "-")
BAD = "234567890123"  # 12 digits, wrong checksum
assert not verhoeff_valid(BAD)

RAW = [
    # --- positives -------------------------------------------------------------------------
    "Please update my PAN: [[PAN:ABCPE1234F]]",
    "pls link pan [[PAN:abcpe1234f]] with aadhaar",
    "PAN-[[PAN:AAAPL1234C]].",
    "(PAN [[PAN:BCDFH5678K]]) is attached",
    f"My Aadhaar number is [[AADHAAR:{A1}]].",
    f"Aadhaar no. [[AADHAAR:{A2}]] (spaced)",
    f"UID: [[AADHAAR:{A3}]]",
    "Call [[PHONE:+91 98765 43210]] after 6pm",
    "WhatsApp me: [[PHONE:+919812345678]]",
    "mobile no - [[PHONE:98123 45678]]",
    "Ph: [[PHONE:09812345678]]",
    "reach me on [[PHONE:9812345678]]",
    "contact: [[PHONE:9812345678]]",
    "chat on wa.me/[[PHONE:919812345678]] anytime",
    "Send money to [[UPI:rahul.sharma@okaxis]] please",
    "UPI ID: [[UPI:9812345678@ybl]]",
    "gpay id [[UPI:anita_k@oksbi]]",
    "pay [[UPI:name@newbankx]] thanks",
    "IFSC [[IFSC:HDFC0001234]], A/c 1234567890",
    "Branch code [[IFSC:SBIN0004321]]",
    "email me at [[EMAIL:test.user+kyc@example.com]]",
    "From: [[EMAIL:support@mail.example.org]]",
    "write to [[EMAIL:rahul@okaxis.com]] for the invoice",
    "mail [[EMAIL:ABCPE1234F@example.com]] about the form",
    "Mera PAN [[PAN:AAAPL1234C]] aur mobile [[PHONE:+91 90000 12345]] hai",
    '{"pan":"[[PAN:AAAPL1234C]]","email":"[[EMAIL:a@example.com]]"}',
    "name,pan,mobile\nTest,[[PAN:AAAPL1234C]],[[PHONE:+919000012345]]",
    f"KYC details:\nPAN: [[PAN:ABCPE1234F]]\nAadhaar: [[AADHAAR:{A1}]]\nIFSC: [[IFSC:ICIC0000001]]",
    "Hi team, customer wants refund to [[UPI:meera.iyer@ibl]]; ping [[EMAIL:ops@example.com]]",
    f"Aadhaar [[AADHAAR:{A2}]], PAN [[PAN:ABCPE1234F]], phone [[PHONE:+91-98123-45678]]",
    # --- negatives -------------------------------------------------------------------------
    "Order number 9812345678 shipped",
    "Order id 9812345678 shipped",
    "Invoice INV/2024/000123 for Rs 12,34,567.00",
    "Timestamp 1712345678 and 1712345678901",
    "Card 4111 1111 1111 1111 expires 12/27",
    f"Reference {BAD} failed validation",
    "Code ABCXE1234F is a coupon",
    "FREE0COUPON expires soon",
    "Version 4.12.1 build a1b2c3d4",
    "Meet at 10:30 on 12-03-2024",
    "Plain sentence with no identifiers.",
    "not an email@ or @handle",
    "me@localhost is a dev address",
    "Call 100 for police",
    "Score 98765 43210 in the quiz",
    "UUID 3f2b8c1e-9a4d-4e7b-8c2a-1d5e6f7a8b9c in the log",
]

_MARK = re.compile(r"\[\[(\w+):(.*?)\]\]")


def parse(raw: str) -> tuple[str, list[tuple[str, int, int]]]:
    out, gold, pos, n = [], [], 0, 0
    for m in _MARK.finditer(raw):
        lit = raw[pos : m.start()]
        out.append(lit)
        n += len(lit)
        out.append(m.group(2))
        gold.append((m.group(1), n, n + len(m.group(2))))
        n += len(m.group(2))
        pos = m.end()
    out.append(raw[pos:])
    return "".join(out), gold


def cases() -> list[tuple[str, list[tuple[str, int, int]]]]:
    return [parse(r) for r in RAW]
