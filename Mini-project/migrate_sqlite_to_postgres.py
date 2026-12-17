import sqlite3
import os
from dotenv import load_dotenv
from sqlalchemy import create_engine, text

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL")

if not DATABASE_URL:
    raise Exception("DATABASE_URL not found in .env file")

if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1)

DATABASE_URL = DATABASE_URL.replace(
    "postgresql://",
    "postgresql+psycopg2://",
    1
)

engine = create_engine(DATABASE_URL)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SQLITE_PATH = os.path.join(BASE_DIR, "share_and_reuse_backup.db")

sqlite_conn = sqlite3.connect(SQLITE_PATH)
sqlite_conn.row_factory = sqlite3.Row

print("Connections configured successfully.")


# ---------------- MIGRATION HELPERS ----------------

def get_sqlite_rows(table):
    return sqlite_conn.execute(
        f"SELECT * FROM {table}"
    ).fetchall()


def get_migration_id(source_table, source_id, pg_conn):
    result = pg_conn.execute(
        text("""
            SELECT target_id
            FROM migration_tracking
            WHERE source_table = :source_table
              AND source_id = :source_id
        """),
        {
            "source_table": source_table,
            "source_id": source_id
        }
    ).fetchone()

    return result[0] if result else None


def save_migration_id(source_table, source_id, target_id, pg_conn):
    pg_conn.execute(
        text("""
            INSERT INTO migration_tracking
                (source_table, source_id, target_id)
            VALUES (:source_table, :source_id, :target_id)
            ON CONFLICT (source_table, source_id)
            DO NOTHING
        """),
        {
            "source_table": source_table,
            "source_id": source_id,
            "target_id": target_id
        }
    )


print("Migration helper functions loaded.")


# ---------------- MIGRATE USERS ----------------

def migrate_users(pg_conn):
    old_users = get_sqlite_rows("users")

    for user in old_users:
        user_data = dict(user)
        old_id = user_data["id"]
        email = user_data["email"]

        mapped_id = get_migration_id("users", old_id, pg_conn)

        if mapped_id:
            print(f"User already migrated: {email}")
            continue

        existing = pg_conn.execute(
            text("SELECT id FROM users WHERE email = :email"),
            {"email": email}
        ).fetchone()

        if existing:
            new_id = existing[0]

            save_migration_id("users", old_id, new_id, pg_conn)

            print(f"Existing user mapped: {email}")
            continue

        user_data.pop("id")

        user_data["is_active"] = bool(user_data["is_active"])

        columns = list(user_data.keys())
        column_sql = ", ".join(columns)
        value_sql = ", ".join(f":{column}" for column in columns)

        result = pg_conn.execute(
            text(f"""
                INSERT INTO users ({column_sql})
                VALUES ({value_sql})
                RETURNING id
            """),
            user_data
        )

        new_id = result.fetchone()[0]

        save_migration_id("users", old_id, new_id, pg_conn)

        print(f"Migrated user: {email}")


print("User migration function loaded.")


# ---------------- MIGRATE ORGANIZATIONS ----------------

def migrate_organizations(pg_conn):
    old_organizations = get_sqlite_rows("organizations")

    for organization in old_organizations:
        org_data = dict(organization)
        old_id = org_data["id"]
        old_user_id = org_data["user_id"]

        mapped_id = get_migration_id("organizations", old_id, pg_conn)

        if mapped_id:
            print(f"Organization already migrated: {old_id}")
            continue

        mapped_user_id = get_migration_id("users", old_user_id, pg_conn)

        if not mapped_user_id:
            print(f"Skipping organization: {old_id} - user not migrated")
            continue

        org_data.pop("id")
        org_data["user_id"] = mapped_user_id

        for column in [
            "accepts_food",
            "accepts_clothes",
            "accepts_damaged_clothes",
            "is_verified"
        ]:
            org_data[column] = bool(org_data[column])

        columns = list(org_data.keys())
        column_sql = ", ".join(columns)
        value_sql = ", ".join(f":{column}" for column in columns)

        result = pg_conn.execute(
            text(f"""
                INSERT INTO organizations ({column_sql})
                VALUES ({value_sql})
                RETURNING id
            """),
            org_data
        )

        new_id = result.fetchone()[0]

        save_migration_id("organizations", old_id, new_id, pg_conn)

        print(f"Migrated organization: {old_id}")


print("Organization migration function loaded.")
# ---------------- MIGRATE FOOD DETAILS ----------------

def migrate_food_details(pg_conn):
    old_food_details = get_sqlite_rows("food_details")

    for food in old_food_details:
        food_data = dict(food)
        old_id = food_data["id"]
        old_donation_id = food_data["donation_id"]

        mapped_id = get_migration_id("food_details", old_id, pg_conn)

        if mapped_id:
            print(f"Food detail already migrated: {old_id}")
            continue

        mapped_donation_id = get_migration_id(
            "donations", old_donation_id, pg_conn
        )

        if not mapped_donation_id:
            print(f"Skipping food detail: {old_id}")
            continue

        food_data.pop("id")
        food_data["donation_id"] = mapped_donation_id

        if "is_urgent" in food_data:
            food_data["is_urgent"] = bool(food_data["is_urgent"])

        columns = list(food_data.keys())
        column_sql = ", ".join(columns)
        value_sql = ", ".join(f":{column}" for column in columns)

        result = pg_conn.execute(
            text(f"""
                INSERT INTO food_details ({column_sql})
                VALUES ({value_sql})
                RETURNING id
            """),
            food_data
        )

        new_id = result.fetchone()[0]

        save_migration_id("food_details", old_id, new_id, pg_conn)

        print(f"Migrated food detail: {old_id}")
        # ---------------- MIGRATE CLOTHES DETAILS ----------------

def migrate_clothes_details(pg_conn):
    old_clothes_details = get_sqlite_rows("clothes_details")

    for clothes in old_clothes_details:
        clothes_data = dict(clothes)
        old_id = clothes_data["id"]
        old_donation_id = clothes_data["donation_id"]

        mapped_id = get_migration_id("clothes_details", old_id, pg_conn)

        if mapped_id:
            print(f"Clothes detail already migrated: {old_id}")
            continue

        mapped_donation_id = get_migration_id(
            "donations", old_donation_id, pg_conn
        )

        if not mapped_donation_id:
            print(f"Skipping clothes detail: {old_id}")
            continue

        clothes_data.pop("id")
        clothes_data["donation_id"] = mapped_donation_id

        if "clean_washed" in clothes_data:
            clothes_data["clean_washed"] = bool(clothes_data["clean_washed"])

        columns = list(clothes_data.keys())
        column_sql = ", ".join(columns)
        value_sql = ", ".join(f":{column}" for column in columns)

        result = pg_conn.execute(
            text(f"""
                INSERT INTO clothes_details ({column_sql})
                VALUES ({value_sql})
                RETURNING id
            """),
            clothes_data
        )

        new_id = result.fetchone()[0]

        save_migration_id("clothes_details", old_id, new_id, pg_conn)

        print(f"Migrated clothes detail: {old_id}")
        # ---------------- MIGRATE DONATION ASSIGNMENTS ----------------

def migrate_assignments(pg_conn):
    old_assignments = get_sqlite_rows("donation_assignments")

    for assignment in old_assignments:
        assignment_data = dict(assignment)
        old_id = assignment_data["id"]
        old_donation_id = assignment_data["donation_id"]
        old_organization_id = assignment_data["organization_id"]

        mapped_id = get_migration_id("donation_assignments", old_id, pg_conn)

        if mapped_id:
            print(f"Assignment already migrated: {old_id}")
            continue

        mapped_donation_id = get_migration_id(
            "donations", old_donation_id, pg_conn
        )

        mapped_organization_id = get_migration_id(
            "organizations", old_organization_id, pg_conn
        )

        if not mapped_donation_id or not mapped_organization_id:
            print(f"Skipping assignment: {old_id}")
            continue

        assignment_data.pop("id")
        assignment_data["donation_id"] = mapped_donation_id
        assignment_data["organization_id"] = mapped_organization_id

        columns = list(assignment_data.keys())
        column_sql = ", ".join(columns)
        value_sql = ", ".join(f":{column}" for column in columns)

        result = pg_conn.execute(
            text(f"""
                INSERT INTO donation_assignments ({column_sql})
                VALUES ({value_sql})
                RETURNING id
            """),
            assignment_data
        )

        new_id = result.fetchone()[0]

        save_migration_id("donation_assignments", old_id, new_id, pg_conn)

        print(f"Migrated assignment: {old_id}")
   
# ---------------- MIGRATE DONATIONS ----------------

def migrate_donations(pg_conn):
    old_donations = get_sqlite_rows("donations")

    for donation in old_donations:
        donation_data = dict(donation)
        old_id = donation_data["id"]
        old_donor_id = donation_data["donor_id"]

        mapped_id = get_migration_id("donations", old_id, pg_conn)

        if mapped_id:
            print(f"Donation already migrated: {old_id}")
            continue

        mapped_donor_id = get_migration_id("users", old_donor_id, pg_conn)

        if not mapped_donor_id:
            print(f"Skipping donation: {old_id} - donor not migrated")
            continue

        donation_data.pop("id")
        donation_data["donor_id"] = mapped_donor_id

        columns = list(donation_data.keys())
        column_sql = ", ".join(columns)
        value_sql = ", ".join(f":{column}" for column in columns)

        result = pg_conn.execute(
            text(f"""
                INSERT INTO donations ({column_sql})
                VALUES ({value_sql})
                RETURNING id
            """),
            donation_data
        )

        new_id = result.fetchone()[0]

        save_migration_id("donations", old_id, new_id, pg_conn)

        print(f"Migrated donation: {old_id}")

     # ---------------- MIGRATE REPORTS & FEEDBACK ----------------

def migrate_reports_feedback(pg_conn):
    old_reports = get_sqlite_rows("reports_feedback")

    for report in old_reports:
        report_data = dict(report)
        old_id = report_data["id"]

        mapped_id = get_migration_id("reports_feedback", old_id, pg_conn)

        if mapped_id:
            print(f"Report already migrated: {old_id}")
            continue

        old_reporter_id = report_data["reporter_id"]
        old_reported_user_id = report_data["reported_user_id"]
        old_donation_id = report_data["donation_id"]

        mapped_reporter_id = get_migration_id(
            "users", old_reporter_id, pg_conn
        )

        mapped_reported_user_id = get_migration_id(
            "users", old_reported_user_id, pg_conn
        ) if old_reported_user_id is not None else None

        mapped_donation_id = get_migration_id(
            "donations", old_donation_id, pg_conn
        ) if old_donation_id is not None else None

        if not mapped_reporter_id:
            print(f"Skipping report: {old_id} - reporter not migrated")
            continue

        report_data.pop("id")
        report_data["reporter_id"] = mapped_reporter_id
        report_data["reported_user_id"] = mapped_reported_user_id
        report_data["donation_id"] = mapped_donation_id

        columns = list(report_data.keys())
        column_sql = ", ".join(columns)
        value_sql = ", ".join(f":{column}" for column in columns)

        result = pg_conn.execute(
            text(f"""
                INSERT INTO reports_feedback ({column_sql})
                VALUES ({value_sql})
                RETURNING id
            """),
            report_data
        )

        new_id = result.fetchone()[0]

        save_migration_id("reports_feedback", old_id, new_id, pg_conn)

        print(f"Migrated report: {old_id}")
# ---------------- EXECUTE MIGRATION ----------------

with engine.begin() as pg_conn:
    migrate_users(pg_conn)
    migrate_organizations(pg_conn)
    migrate_donations(pg_conn)
    migrate_food_details(pg_conn)
    migrate_clothes_details(pg_conn)
    migrate_assignments(pg_conn)
    migrate_reports_feedback(pg_conn)

print("ALL DATABASE MIGRATIONS COMPLETED SUCCESSFULLY!")