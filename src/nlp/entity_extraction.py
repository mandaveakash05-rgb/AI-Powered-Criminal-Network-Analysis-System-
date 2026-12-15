import re
import pandas as pd
from pathlib import Path
from typing import List, Dict, Any

# ============================================================
# PROJECT PATH
# ============================================================

PROJECT_ROOT = Path(__file__).resolve().parents[2]
REPORT_DIR = PROJECT_ROOT / "reports"
REPORT_DIR.mkdir(parents=True, exist_ok=True)

# ============================================================
# SAMPLE CRIME REPORT FOR STANDALONE RUN
# ============================================================

SAMPLE_CRIME_REPORT = """
On 15 August 2026, police received intelligence about a suspicious meeting involving
Person 28 and Person 37 near Central Market, Pune.

Person 28 was using phone number 9876543210 and was seen travelling in vehicle MH12AB1234.
Person 37 contacted Person 48 using phone number 9123456780.
Financial transfers were routed to Account ACC987654 and handle @cyber_shadow.

The meeting was reportedly connected with ABC Organization and occurred near Railway Station, Pune.
A weapon (Glock 19) and contraband shipment were mentioned in intelligence log IP 192.168.1.45.

Investigators are requested to examine the financial and communication links between these individuals.
"""

KNOWN_LOCATIONS = [
    "Central Market", "Railway Station", "Pune", "Mumbai", "Solapur",
    "Kolhapur", "Satara", "Nashik", "Highway", "Bus Stand", "Airport", "Camp"
]

KNOWN_WEAPONS = [
    "Glock 19", "Glock", "AK-47", "Pistol", "Revolver", "Firearm", "Contraband", "Explosives"
]

def extract_entities_from_text(text: str) -> List[Dict[str, str]]:
    """
    Extract structured entities from unstructured crime report text.
    Returns list of dicts: [{'entity': '...', 'entity_type': '...'}]
    """
    entities = []

    # 1. Person Extraction (Matches "Person XX" or full name patterns)
    person_patterns = [
        r"\bPerson\s+\d+\b",
        r"\b[A-Z][a-z]+\s+(?:Patil|Sharma|More|Jadhav|Pawar|Deshmukh|Shinde|Joshi|Mane|Chavan|Kulkarni|Kumar|Singh)\b"
    ]
    for pattern in person_patterns:
        for match in re.findall(pattern, text, flags=re.IGNORECASE):
            entities.append({"entity": match.strip(), "entity_type": "PERSON"})

    # 2. Phone Numbers (10-digit Indian numbers or formatted phone numbers)
    phone_pattern = r"\b(?:\+91[- ]?)?[6-9]\d{9}\b"
    for match in re.findall(phone_pattern, text):
        entities.append({"entity": match.strip(), "entity_type": "PHONE"})

    # 3. Vehicle Numbers (Indian format e.g. MH12AB1234, MH-14-CD-5678)
    vehicle_pattern = r"\b[A-Z]{2}[- ]?\d{2}[- ]?[A-Z]{1,2}[- ]?\d{4}\b"
    for match in re.findall(vehicle_pattern, text):
        entities.append({"entity": match.strip(), "entity_type": "VEHICLE"})

    # 4. Organizations / Syndicates
    org_patterns = [
        r"\b[A-Z][A-Za-z0-9]+\s+(?:Organization|Company|Group|Syndicate|Cartel|Gang|Corp|Limited|Ltd)\b",
        r"\b(?:ABC|Apex|Delta|Omega|Titan)\s+(?:Organization|Syndicate|Group)\b"
    ]
    for pattern in org_patterns:
        for match in re.findall(pattern, text, flags=re.IGNORECASE):
            entities.append({"entity": match.strip(), "entity_type": "ORGANIZATION"})

    # 5. Financial Accounts / UPI / IBAN
    acc_pattern = r"\b(?:ACC\d+|UPI[A-Za-z0-9_@]+|ACCT-\d{4,8})\b"
    for match in re.findall(acc_pattern, text, flags=re.IGNORECASE):
        entities.append({"entity": match.strip(), "entity_type": "ACCOUNT"})

    # 6. Locations
    for loc in KNOWN_LOCATIONS:
        if re.search(r"\b" + re.escape(loc) + r"\b", text, flags=re.IGNORECASE):
            entities.append({"entity": loc, "entity_type": "LOCATION"})

    # 7. Weapons / Contraband
    for weapon in KNOWN_WEAPONS:
        if re.search(r"\b" + re.escape(weapon) + r"\b", text, flags=re.IGNORECASE):
            entities.append({"entity": weapon, "entity_type": "WEAPON"})

    # 8. Cyber Handles & IP Addresses
    cyber_handle_pattern = r"@[A-Za-z0-9_]+"
    for match in re.findall(cyber_handle_pattern, text):
        entities.append({"entity": match.strip(), "entity_type": "CYBER_ALIAS"})

    ip_pattern = r"\b(?:\d{1,3}\.){3}\d{1,3}\b"
    for match in re.findall(ip_pattern, text):
        entities.append({"entity": match.strip(), "entity_type": "IP_ADDRESS"})

    # Deduplicate keeping order
    seen = set()
    deduped = []
    for item in entities:
        key = (item["entity"].lower(), item["entity_type"])
        if key not in seen:
            seen.add(key)
            deduped.append(item)

    return deduped


if __name__ == "__main__":
    print("\n" + "=" * 60)
    print("AI NLP ENTITY EXTRACTION ENGINE")
    print("=" * 60)

    results = extract_entities_from_text(SAMPLE_CRIME_REPORT)
    entities_df = pd.DataFrame(results)

    for item in results:
        print(f"[{item['entity_type']}] {item['entity']}")

    output_file = REPORT_DIR / "extracted_entities.csv"
    entities_df.to_csv(output_file, index=False)

    print("\n" + "=" * 60)
    print(f"Extraction completed. Total entities: {len(entities_df)}")
    print(f"Saved to: {output_file}")
    print("=" * 60)