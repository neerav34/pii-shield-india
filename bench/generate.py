"""Seeded synthetic dataset with gold spans and hard negatives. Synthetic data only.

Every identifier is generated here (Aadhaar with a computed Verhoeff digit, PAN with valid
structure, ...). Nothing is copied from a real person. Gold spans are computed while rendering.
"""

import argparse
import json
import random
import re
import string
from dataclasses import dataclass

from pii_shield.detectors.upi import DEFAULT_UPI_HANDLES
from pii_shield.detectors.verhoeff import verhoeff_check_digit, verhoeff_valid

HOLDER = "PCHFATBLJG"
NON_HOLDER = [c for c in string.ascii_uppercase if c not in HOLDER]
FIRST = "rahul priya amit sneha vikram anita rohit kavya arjun meera".split()
LAST = "sharma verma iyer patel singh nair gupta rao".split()
DOMAINS = ["example.com", "mail.example.org", "test.example.in", "corp.example.co.in"]
LISTED = sorted(DEFAULT_UPI_HANDLES)
UNLISTED = ["newpsp", "fintechx", "bankzed"]
WORDS4 = ["FREE", "SALE", "CODE", "DEAL", "MEGA", "FLAT"]
WORDS6 = ["COUPON", "OFFERS", "REWARD", "BONUSE", "CASHBK"]

SLOT = re.compile(r"%(\w+(?::\w+)?)%")

# --- templates -------------------------------------------------------------------------------
POS = [
    "Hi, my PAN is %PAN% and my mobile is %PHONE:plus%. Please update my KYC.",
    "Aadhaar: %AADHAAR%\nPAN: %PAN%",
    "Customer %EMAIL% called from %PHONE:prefix% about the refund to %UPI%",
    'Ticket #%N%: {"pan":"%PAN%","phone":"%PHONE:bare%","email":"%EMAIL%"}',
    "id,name,pan,mobile\n%N%,Test User,%PAN%,%PHONE:bare%",
    "Applicant: Test User\nDOB: 01/01/1990\nPAN: %PAN%\nAadhaar: %AADHAAR:space%\nPhone: %PHONE:sep%",
    "Bhai mera Aadhaar %AADHAAR% hai aur mobile number %PHONE:bare% hai, jaldi update karo",
    "Mera UPI id %UPI% hai, paisa bhej do. IFSC %IFSC%",
    "Please call me on %PHONE:plus% or whatsapp %PHONE:bare%",
    "My UID is %AADHAAR:hyphen%, linked to mobile %PHONE:prefix%",
    "Refund to account at IFSC %IFSC%, contact %EMAIL%",
    "Send the amount to %UPI% (gpay) and confirm on %EMAIL%.",
    "pan: %PAN%, aadhaar: %AADHAAR:space%, ph: %PHONE:sep%",
    "Dear %NAME%,\nYour PAN %PAN% is verified.\nWe will write to %EMAIL%.\nRegards",
    "KYC form\n- Name: %NAME%\n- PAN: %PAN%\n- IFSC: %IFSC%\n- Mobile: %PHONE:plus%",
    "Reply to %EMAIL% (not %UPI%) with your %PAN% scan",
    "Customer says: my number is %PHONE:sep% and Aadhaar ends %AADHAAR:space%, pls verify",
    "payee=%UPI%&amount=%N%&note=rent",
    "Verified: PAN %PAN%.",
    "(%PAN%) is the PAN; mail %EMAIL%",
    "To: %EMAIL%\nSubject: KYC\nBody: aadhaar %AADHAAR% pan %PAN%",
    "Mobile: %PHONE:plus%; alt contact %PHONE:prefix%",
    "Transfer to IFSC %IFSC% via %UPI%",
    "Pls note my phone %PHONE:bare% and email %EMAIL%",
    "%PAN%,%AADHAAR%,%PHONE:plus%\n%PAN%,%AADHAAR:space%,%PHONE:sep%",
    "Support chat:\nUser: my pan is %PAN%\nAgent: thanks, and your mobile?\nUser: %PHONE:plus%",
]
# Cases our rules are designed to miss (lowercase PAN, bare phone without context, unlisted UPI).
LIMIT = [
    "pls link pan %PAN:lower% with my aadhaar",
    "reach me on %PHONE:bare% after 6",
    "pay %UPI:unlisted% thanks",
    "my id is %PHONE:bare%, ping me",
    "forward to %UPI:unlisted% and keep pan %PAN:lower% handy",
    "text %PHONE:bare% for details",
]
NEG = [
    "Order #%NEG_ORDER% placed. Tracking %NEG_TRACK%.",
    "Invoice %NEG_INVOICE% total Rs 12,34,567.00 due 12-03-2024",
    "Your OTP is %NEG_OTP%. Reference %NEG_AADHAARLIKE% failed validation.",
    "Timestamp %NEG_TS% session %NEG_UUID%",
    "Order id %NEG_PHONEISH% shipped yesterday",
    "Tracking number %NEG_PHONEISH% for your parcel",
    "Card %NEG_CARD% expires 12/27",
    "Code: %NEG_PANLIKE% (not a PAN)",
    "Use coupon %NEG_IFSCLIKE% today",
    "Build %NEG_HASH% version 4.12.1 released 2024-03-12",
    "Booking ref %NEG_AADHAARLIKE%, seats 12A 12B",
    "ticket=%NEG_ORDER%;id=%NEG_PHONEISH%;ts=%NEG_TS%",
    "The user typed %NEG_PANLIKE% and %NEG_IFSCLIKE% in the promo box",
    "Parcel %NEG_TRACK% left the hub at 10:30",
    "Reference %NEG_AADHAARLIKE%, reference %NEG_AADHAARLIKE%",
    "me@localhost is only a dev address; ping 100 for police",
]
PLAIN = [
    "Thanks for reaching out, we will get back to you within 24 hours.",
    "Please share a screenshot of the error and the steps to reproduce it.",
    "Aap ka order kal tak deliver ho jayega. Dhanyavaad!",
    "def add(a, b):\n    return a + b  # simple helper",
    "The meeting is at 10:30 on 12-03-2024 in room 4B.",
    "Your refund of Rs 1,250.00 will be processed in 3 to 5 working days.",
]
# A hard negative may be appended to any positive text.
DISTRACTORS = [
    " Ref %NEG_ORDER%.",
    " (ts %NEG_TS%)",
    " Card %NEG_CARD%.",
    " Code %NEG_PANLIKE%.",
]


@dataclass
class Item:
    id: int
    kind: str  # positive | design_limit | hard_negative | plain
    text: str
    gold: list[tuple[str, int, int]]


class Maker:
    def __init__(self, seed: int) -> None:
        self.r = random.Random(seed)

    def digits(self, n: int) -> str:
        return "".join(self.r.choice(string.digits) for _ in range(n))

    def letters(self, n: int) -> str:
        return "".join(self.r.choice(string.ascii_uppercase) for _ in range(n))

    def group(self, d: str, style: str) -> str:
        sep = {"plain": "", "space": " ", "hyphen": "-"}[style]
        return sep.join([d[:4], d[4:8], d[8:]])

    def aadhaar(self, style: str | None = None) -> str:
        p = str(self.r.randint(2, 9)) + self.digits(10)
        return self.group(
            p + verhoeff_check_digit(p), style or self.r.choice(["plain", "space", "hyphen"])
        )

    def aadhaar_like(self) -> str:
        while True:  # right shape, wrong checksum
            d = str(self.r.randint(2, 9)) + self.digits(11)
            if not verhoeff_valid(d):
                return self.group(d, self.r.choice(["plain", "space", "hyphen"]))

    def pan(self) -> str:
        return (
            self.letters(3)
            + self.r.choice(HOLDER)
            + self.letters(1)
            + self.digits(4)
            + self.letters(1)
        )

    def mobile(self) -> str:
        return str(self.r.randint(6, 9)) + self.digits(9)

    def phone(self, style: str) -> str:
        m = self.mobile()
        pre = self.r.choice(["+91 ", "+91", "+91-"])
        return {
            "plus": pre + (m[:5] + " " + m[5:] if pre.endswith((" ", "-")) else m),
            "prefix": self.r.choice(["91", "0", "91 "]) + m,
            "sep": m[:5] + self.r.choice([" ", "-"]) + m[5:],
            "bare": m,
        }[style]

    def local(self) -> str:
        name = self.r.choice(FIRST)
        return self.r.choice([name + "." + self.r.choice(LAST), name + self.digits(2), name + "_k"])

    def upi(self, unlisted: bool = False) -> str:
        return self.local() + "@" + self.r.choice(UNLISTED if unlisted else LISTED)

    def email(self, upishape: bool = False) -> str:
        dom = "okaxis.com" if upishape else self.r.choice(DOMAINS)
        return self.local() + "@" + dom

    def ifsc(self) -> str:
        return (
            self.letters(4)
            + "0"
            + "".join(self.r.choice(string.ascii_uppercase + string.digits) for _ in range(6))
        )

    def fill(self, slot: str) -> tuple[str | None, str]:
        name, _, arg = slot.partition(":")
        r = self.r
        if name == "PAN":
            v = self.pan()
            return "PAN", v.lower() if arg == "lower" else v
        if name == "AADHAAR":
            return "AADHAAR", self.aadhaar(arg or None)
        if name == "PHONE":
            return "PHONE", self.phone(arg)
        if name == "UPI":
            return "UPI", self.upi(arg == "unlisted")
        if name == "IFSC":
            return "IFSC", self.ifsc()
        if name == "EMAIL":
            return "EMAIL", self.email()
        if name == "N":
            return None, str(r.randint(1000, 99999))
        if name == "NAME":
            return None, r.choice(FIRST).title() + " " + r.choice(LAST).title()
        negs = {
            "NEG_ORDER": lambda: f"ORD-{r.randint(2019, 2025)}-{self.digits(6)}",
            "NEG_INVOICE": lambda: f"INV/{r.randint(2019, 2025)}/{self.digits(6)}",
            "NEG_TRACK": lambda: self.digits(13),
            "NEG_OTP": lambda: self.digits(6),
            "NEG_AADHAARLIKE": self.aadhaar_like,
            "NEG_TS": lambda: r.choice(["17", "16"]) + self.digits(r.choice([8, 11])),
            "NEG_UUID": lambda: "-".join(
                "".join(r.choice("0123456789abcdef") for _ in range(n)) for n in (8, 4, 4, 4, 12)
            ),
            "NEG_PHONEISH": self.mobile,
            "NEG_CARD": lambda: " ".join(
                str(r.choice([4, 5])) + self.digits(3) if i == 0 else self.digits(4)
                for i in range(4)
            ),
            "NEG_PANLIKE": lambda: (
                self.letters(3)
                + r.choice(NON_HOLDER)
                + self.letters(1)
                + self.digits(4)
                + self.letters(1)
            ),
            "NEG_IFSCLIKE": lambda: r.choice(WORDS4) + "0" + r.choice(WORDS6),
            "NEG_HASH": lambda: "".join(r.choice("0123456789abcdef") for _ in range(12)),
        }
        return None, negs[name]()

    def render(self, tpl: str) -> tuple[str, list[tuple[str, int, int]]]:
        out: list[str] = []
        gold: list[tuple[str, int, int]] = []
        pos = n = 0
        for m in SLOT.finditer(tpl):
            lit = tpl[pos : m.start()]
            out.append(lit)
            n += len(lit)
            typ, val = self.fill(m.group(1))
            if typ:
                gold.append((typ, n, n + len(val)))
            out.append(val)
            n += len(val)
            pos = m.end()
        out.append(tpl[pos:])
        return "".join(out), gold


def generate(size: int, seed: int) -> list[Item]:
    mk = Maker(seed)
    r = mk.r
    items: list[Item] = []
    for i in range(size):
        x = r.random()
        if x < 0.55:
            kind, tpl = "positive", r.choice(POS)
            if r.random() < 0.3:
                tpl += r.choice(DISTRACTORS)
        elif x < 0.65:
            kind, tpl = "design_limit", r.choice(LIMIT)
        elif x < 0.90:
            kind, tpl = "hard_negative", r.choice(NEG)
        else:
            kind, tpl = "plain", r.choice(PLAIN)
        text, gold = mk.render(tpl)
        items.append(Item(i, kind, text, gold))
    return items


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--size", type=int, default=5000)
    ap.add_argument("--seed", type=int, default=1234)
    ap.add_argument("--out", default="bench/data/dataset.jsonl")
    a = ap.parse_args()
    import os

    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    with open(a.out, "w") as f:
        for it in generate(a.size, a.seed):
            f.write(
                json.dumps({"id": it.id, "kind": it.kind, "text": it.text, "gold": it.gold}) + "\n"
            )
    print(f"wrote {a.size} items (seed {a.seed}) to {a.out}")


if __name__ == "__main__":
    main()
