# Seed Firestore database for Ionosphere & MUF Propagation Assistant
from google.cloud import firestore

PROJECT_ID = "qwiklabs-gcp-03-21cc666e3dae"

db = firestore.Client(project=PROJECT_ID)

COLLECTION_NAME = "muf_predictions"

ITEMS = [
    {
        "id": "seattle_20260815_2000",
        "location": "Seattle, WA",
        "date_time": "2026-08-15T20:00:00Z",
        "muf_mhz": 22.4,
        "usable_bands": [
            "160m (1.8-2.0 MHz)",
            "80m (3.5-4.0 MHz)",
            "40m (7.0-7.3 MHz)",
            "30m (10.1-10.15 MHz)",
            "20m (14.0-14.35 MHz)",
            "17m (18.1-18.168 MHz)",
            "15m (21.0-21.45 MHz)",
        ],
        "solar_flux_index": 152,
        "sunspot_number": 118,
        "status": "Excellent HF Propagation",
        "notes": "15m band open across Pacific. 10m band marginally open near local noon.",
    },
    {
        "id": "chicago_20260815_1800",
        "location": "Chicago, IL",
        "date_time": "2026-08-15T18:00:00Z",
        "muf_mhz": 25.8,
        "usable_bands": [
            "160m (1.8-2.0 MHz)",
            "80m (3.5-4.0 MHz)",
            "40m (7.0-7.3 MHz)",
            "30m (10.1-10.15 MHz)",
            "20m (14.0-14.35 MHz)",
            "17m (18.1-18.168 MHz)",
            "15m (21.0-21.45 MHz)",
            "12m (24.89-24.968 MHz)",
        ],
        "solar_flux_index": 160,
        "sunspot_number": 125,
        "status": "Strong High-Band Openings",
        "notes": "12m band wide open to Europe and South America.",
    },
    {
        "id": "london_20260815_1200",
        "location": "London, UK",
        "date_time": "2026-08-15T12:00:00Z",
        "muf_mhz": 28.5,
        "usable_bands": [
            "160m (1.8-2.0 MHz)",
            "80m (3.5-4.0 MHz)",
            "40m (7.0-7.3 MHz)",
            "30m (10.1-10.15 MHz)",
            "20m (14.0-14.35 MHz)",
            "17m (18.1-18.168 MHz)",
            "15m (21.0-21.45 MHz)",
            "12m (24.89-24.968 MHz)",
            "10m (28.0-30.0 MHz)",
        ],
        "solar_flux_index": 165,
        "sunspot_number": 130,
        "status": "Peak Daytime Propagation",
        "notes": "All HF bands open up to 10m.",
    },
    {
        "id": "tokyo_20260815_0300",
        "location": "Tokyo, Japan",
        "date_time": "2026-08-15T03:00:00Z",
        "muf_mhz": 11.2,
        "usable_bands": [
            "160m (1.8-2.0 MHz)",
            "80m (3.5-4.0 MHz)",
            "40m (7.0-7.3 MHz)",
            "30m (10.1-10.15 MHz)",
        ],
        "solar_flux_index": 145,
        "sunspot_number": 105,
        "status": "Nighttime Low-Band Conditions",
        "notes": "Low HF bands (40m/80m/160m) active for night DX.",
    },
]


def seed():
    print(f"Seeding collection '{COLLECTION_NAME}' in project '{PROJECT_ID}'...")
    for item in ITEMS:
        doc_id = item["id"]
        doc_data = {k: v for k, v in item.items() if k != "id"}
        db.collection(COLLECTION_NAME).document(doc_id).set(doc_data)
        print(f"  - Seeded document: {doc_id}")
    print("Seeding complete!")


if __name__ == "__main__":
    seed()
