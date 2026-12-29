"""Seed PostgreSQL and MongoDB with tomorrow's mock bookings, technicians, and waiting list."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.db.mongo import get_mongo_db
from app.db.postgres import get_conn, get_free_slots, init_schema, tomorrow_date


TECHNICIANS = [
    ("Ramesh Kumar", "+919800000001", "AC & Refrigerator"),
    ("Suresh Patel", "+919800000002", "Washing Machine & Microwave"),
    ("Vikram Singh", "+919800000003", "RO Purifier & Geyser"),
]

# 10 booked customers + 4 waiting list customers = 14 customers
CUSTOMERS = [
    ("Aarav Sharma", "+919900000001", "12 MG Road, Indiranagar", "Near Metro Pillar 45", "en"),
    ("Priya Verma", "+919900000002", "44 Koramangala 4th Block", "Opposite BDA Complex", "hinglish"),
    ("Rohit Gupta", "+919900000003", "88 HSR Layout Sector 2", "Behind Agara Lake", "hi"),
    ("Neha Joshi", "+919900000004", "19 Jayanagar 3rd Block", "Near Cool Joint", "en"),
    ("Ankit Mehta", "+919900000005", "7 Whitefield Main Rd", "Next to Forum Mall", "hinglish"),
    ("Sunita Nair", "+919900000006", "55 Malleswaram 8th Cross", "Near Sampige Theatre", "en"),
    ("Karan Malhotra", "+919900000007", "31 BTM Layout Stage 2", "Near Udupi Garden", "hinglish"),
    ("Pooja Reddy", "+919900000008", "92 Marathahalli Bridge", "Beside Innovative Multiplex", "hi"),
    ("Deepak Yadav", "+919900000009", "14 Rajajinagar 1st Block", "Near Orion Mall", "hi"),
    ("Meera Iyer", "+919900000010", "63 JP Nagar Phase 5", "Opposite Central Mall", "en"),
    # Waiting list (4)
    ("Vikash Tiwari", "+919900000011", "27 Electronic City Phase 1", "Near Infosys Gate 2", "hi"),
    ("Sanya Kapoor", "+919900000012", "51 Bellandur Outer Ring Rd", "Near EcoSpace", "en"),
    ("Manish Chauhan", "+919900000013", "39 Yelahanka New Town", "Near Mother Dairy", "hinglish"),
    ("Divya Menon", "+919900000014", "76 Banashankari 3rd Stage", "Near Devegowda Petrol Bunk", "en"),
]

# 10 visits for tomorrow:
# 09-11: 3 (FULL)
# 11-13: 3 (FULL)
# 14-16: 2 (1 spare)
# 16-18: 2 (1 spare)
BOOKINGS = [
    (0, 0, "09-11", "Split AC", "Not cooling properly"),
    (1, 1, "09-11", "Washing Machine", "Spin cycle making loud noise"),
    (2, 2, "09-11", "RO Water Purifier", "Low water flow"),
    (3, 0, "11-13", "Refrigerator", "Freezer frosting up"),
    (4, 1, "11-13", "Microwave", "Turntable not rotating"),
    (5, 2, "11-13", "Geyser", "Water not heating"),
    (6, 0, "14-16", "Window AC", "Water leaking indoors"),
    (7, 1, "14-16", "Washing Machine", "Drain pipe blocked"),
    (8, 0, "16-18", "Refrigerator", "Door seal loose"),
    (9, 2, "16-18", "RO Water Purifier", "Filter change due"),
]

WAITING_LIST = [
    (10, "09-11", "Split AC", "Gas refill needed", 1),
    (11, "11-13", "Washing Machine", "Not starting", 2),
    (12, "14-16", "Geyser", "Thermostat issue", 3),
    (13, None, "Microwave", "Sparking inside", 4),
]


def seed() -> None:
    init_schema()
    visit_date = tomorrow_date()

    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            "TRUNCATE final_schedule, call_responses, waiting_list, visits, technicians, customers RESTART IDENTITY CASCADE"
        )

        tech_ids = []
        for name, phone, specialty in TECHNICIANS:
            cur.execute(
                "INSERT INTO technicians (name, phone, specialty) VALUES (%s, %s, %s) RETURNING id",
                (name, phone, specialty),
            )
            tech_ids.append(cur.fetchone()["id"])

        cust_ids = []
        for name, phone, address, landmark, lang in CUSTOMERS:
            cur.execute(
                """
                INSERT INTO customers (name, phone, address, landmark, language_pref)
                VALUES (%s, %s, %s, %s, %s) RETURNING id
                """,
                (name, phone, address, landmark, lang),
            )
            cust_ids.append(cur.fetchone()["id"])

        for c_idx, t_idx, slot, appliance, problem in BOOKINGS:
            cur.execute(
                """
                INSERT INTO visits (customer_id, technician_id, visit_date, slot, appliance, problem)
                VALUES (%s, %s, %s, %s, %s, %s)
                """,
                (cust_ids[c_idx], tech_ids[t_idx], visit_date, slot, appliance, problem),
            )

        for c_idx, pref_slot, appliance, problem, priority in WAITING_LIST:
            cur.execute(
                """
                INSERT INTO waiting_list (customer_id, visit_date, preferred_slot, appliance, problem, priority)
                VALUES (%s, %s, %s, %s, %s, %s)
                """,
                (cust_ids[c_idx], visit_date, pref_slot, appliance, problem, priority),
            )

        conn.commit()

    # Reset MongoDB collections cleanly
    mongo_db = get_mongo_db()
    mongo_db.transcripts.delete_many({})
    mongo_db.extracted_json.delete_many({})
    mongo_db.agent_decision_logs.delete_many({})

    free = get_free_slots(visit_date)
    print(f"Seeded database for visit_date={visit_date}")
    print("  Technicians: 3 | Booked visits: 10 | Waiting list: 4")
    print(f"  Free slots (tech IDs): {free}")


if __name__ == "__main__":
    seed()
