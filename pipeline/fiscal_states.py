"""The states the fiscal calculation covers (D-460 (fiscal states lane)): one table read by pipeline/fiscal_fetch.py,
pipeline/fiscal_inputs.py, pipeline/fiscal.py and the fiscal tests.

What:   FIPS code, postal code and name for the 50 states and the District of Columbia. Montana (30) is sealed
        (validation/no_inspection.json): it is left out of COVERED, so no fiscal file is fetched, built or read for it.
Why:    Paul (2026-12-10): "i need these 46 working so spin up the agents you need to get it working". The fiscal
        code named five states in four places; one table serves every state.
"""

from __future__ import annotations

STATES: dict[str, tuple[str, str]] = {
    "01": ("al", "Alabama"), "02": ("ak", "Alaska"), "04": ("az", "Arizona"), "05": ("ar", "Arkansas"),
    "06": ("ca", "California"), "08": ("co", "Colorado"), "09": ("ct", "Connecticut"), "10": ("de", "Delaware"),
    "11": ("dc", "District of Columbia"), "12": ("fl", "Florida"), "13": ("ga", "Georgia"), "15": ("hi", "Hawaii"),
    "16": ("id", "Idaho"), "17": ("il", "Illinois"), "18": ("in", "Indiana"), "19": ("ia", "Iowa"),
    "20": ("ks", "Kansas"), "21": ("ky", "Kentucky"), "22": ("la", "Louisiana"), "23": ("me", "Maine"),
    "24": ("md", "Maryland"), "25": ("ma", "Massachusetts"), "26": ("mi", "Michigan"), "27": ("mn", "Minnesota"),
    "28": ("ms", "Mississippi"), "29": ("mo", "Missouri"), "30": ("mt", "Montana"), "31": ("ne", "Nebraska"),
    "32": ("nv", "Nevada"), "33": ("nh", "New Hampshire"), "34": ("nj", "New Jersey"), "35": ("nm", "New Mexico"),
    "36": ("ny", "New York"), "37": ("nc", "North Carolina"), "38": ("nd", "North Dakota"), "39": ("oh", "Ohio"),
    "40": ("ok", "Oklahoma"), "41": ("or", "Oregon"), "42": ("pa", "Pennsylvania"), "44": ("ri", "Rhode Island"),
    "45": ("sc", "South Carolina"), "46": ("sd", "South Dakota"), "47": ("tn", "Tennessee"), "48": ("tx", "Texas"),
    "49": ("ut", "Utah"), "50": ("vt", "Vermont"), "51": ("va", "Virginia"), "53": ("wa", "Washington"),
    "54": ("wv", "West Virginia"), "55": ("wi", "Wisconsin"), "56": ("wy", "Wyoming"),
}
SEALED = frozenset({"30"})  # Montana: validation/no_inspection.json; nothing is fetched, built or read for it
FIRST_FIVE = ("42", "33", "18", "20", "40")  # the states with a fiscal bundle before D-460
COVERED: tuple[str, ...] = tuple(f for f in STATES if f not in SEALED)
NEW: tuple[str, ...] = tuple(f for f in COVERED if f not in FIRST_FIVE)  # the 44 states and DC added by D-460 (45; the 46 without a bundle less sealed Montana)

USPS: dict[str, str] = {f: s for f, (s, _) in STATES.items() if f not in SEALED}
NAMES: dict[str, str] = {f: n for f, (_, n) in STATES.items() if f not in SEALED}


def check_not_sealed(fips: str) -> str:
    """Refuse a sealed or unknown state before anything is fetched or read."""
    if fips in SEALED:
        raise SystemExit(f"state {fips} is sealed (validation/no_inspection.json): no fiscal file is fetched, built or read for it")
    if fips not in STATES:
        raise SystemExit(f"state {fips}: not a state FIPS code")
    return fips
