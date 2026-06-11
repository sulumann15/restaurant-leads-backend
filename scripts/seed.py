"""Seed the database with reproducible sample restaurant-sector data.

Idempotent-ish: it skips seeding if customers already exist. Run inside the
container: ``docker-compose exec api python scripts/seed.py``.
"""
import os
import random
import sys
from datetime import datetime, timedelta, timezone
from decimal import Decimal

# Make `app` importable when run as a script.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.database import SessionLocal  # noqa: E402
from app.models.customer import Customer  # noqa: E402
from app.models.lead import Lead, LeadStatus  # noqa: E402
from app.models.order import Order  # noqa: E402

random.seed(42)

RESTAURANTS = [
    "The Copper Skillet", "Bella Napoli", "Saigon Street", "Maple & Ash",
    "Taco Libre", "The Green Fork", "Harbor Oyster Co.", "Spice Route",
    "Sunrise Diner", "Olive & Vine", "Smokehouse 71", "Pho Real",
    "The Daily Grind Cafe", "Coastal Catch", "Nonna's Kitchen",
]
FIRST_NAMES = ["Maria", "James", "Aisha", "Liam", "Sofia", "Noah", "Priya",
               "Diego", "Emma", "Kenji", "Fatima", "Lucas", "Hannah", "Omar", "Chloe"]
LAST_NAMES = ["Garcia", "Smith", "Khan", "Murphy", "Rossi", "Chen", "Patel",
              "Nguyen", "Johnson", "Tanaka", "Ali", "Silva", "Brown", "Haddad", "Dubois"]
LEAD_NOTES = [
    "Runs 3 locations downtown, looking to streamline online ordering.",
    "Single family-owned bistro, interested in loyalty program.",
    "Fast-casual chain evaluating POS vendors this quarter.",
    "Food truck operator, budget-conscious but high volume.",
    "Fine-dining, wants reservation + analytics integration.",
    "New opening next month, needs everything set up fast.",
    "Currently on a competitor, contract up for renewal soon.",
    "Just browsing, no urgent timeline.",
]
ORDER_STATUSES = ["placed", "preparing", "completed", "cancelled"]


def main() -> None:
    db = SessionLocal()
    try:
        if db.query(Customer).count() > 0:
            print("Database already seeded; skipping.")
            return

        now = datetime.now(timezone.utc)

        # --- Customers (existing accounts) ---
        customers = []
        for i in range(10):
            name = RESTAURANTS[i]
            slug = name.lower().replace(" ", "").replace("&", "and").replace(".", "").replace("'", "")
            c = Customer(
                name=name,
                email=f"owner@{slug}.com",
                phone=f"+1-555-{random.randint(1000, 9999)}",
                created_at=now - timedelta(days=random.randint(30, 400)),
            )
            db.add(c)
            customers.append(c)
        db.flush()  # assign IDs

        # --- Orders for those customers ---
        order_count = 0
        for c in customers:
            for _ in range(random.randint(1, 5)):
                db.add(Order(
                    customer_id=c.id,
                    total_amount=Decimal(f"{random.uniform(25, 850):.2f}"),
                    item_count=random.randint(1, 30),
                    status=random.choice(ORDER_STATUSES),
                    created_at=now - timedelta(days=random.randint(0, 60)),
                ))
                order_count += 1

        # --- Leads (prospects in the pipeline) ---
        statuses = list(LeadStatus)
        for i in range(15):
            restaurant = RESTAURANTS[(i + 10) % len(RESTAURANTS)]
            slug = restaurant.lower().replace(" ", "").replace("&", "and").replace(".", "").replace("'", "")
            db.add(Lead(
                first_name=FIRST_NAMES[i % len(FIRST_NAMES)],
                last_name=LAST_NAMES[i % len(LAST_NAMES)],
                email=f"lead{i}@{slug}.com",
                phone=f"+1-555-{random.randint(1000, 9999)}",
                company=restaurant,
                status=random.choice(statuses),
                notes=random.choice(LEAD_NOTES),
                created_at=now - timedelta(days=random.randint(0, 45)),
            ))

        db.commit()
        print(f"Seeded {len(customers)} customers, {order_count} orders, 15 leads.")
    finally:
        db.close()


if __name__ == "__main__":
    main()
