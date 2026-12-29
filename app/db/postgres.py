"""PostgreSQL helper functions with transactional slot-conflict handling."""

from datetime import date, timedelta
from pathlib import Path
from typing import Any

import psycopg
from psycopg.rows import dict_row

from app.config import get_settings

ALL_SLOTS = ("09-11", "11-13", "14-16", "16-18")


def tomorrow_date() -> date:
    return date.today() + timedelta(days=1)


def get_conn() -> psycopg.Connection:
    settings = get_settings()
    return psycopg.connect(settings.postgres_dsn, row_factory=dict_row)


def init_schema() -> None:
    schema_path = Path(__file__).parent / "schema.sql"
    sql = schema_path.read_text(encoding="utf-8")
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(sql)
        conn.commit()


def get_free_slots(visit_date: date) -> dict[str, list[int]]:
    """Return {slot: [free_technician_ids]} for the given date."""
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute("SELECT id FROM technicians WHERE active = TRUE ORDER BY id")
        tech_ids = [row["id"] for row in cur.fetchall()]

        cur.execute(
            """
            SELECT technician_id, slot
            FROM visits
            WHERE visit_date = %s AND status <> 'cancelled'
            """,
            (visit_date,),
        )
        booked = {(row["technician_id"], row["slot"]) for row in cur.fetchall()}

    free: dict[str, list[int]] = {}
    for slot in ALL_SLOTS:
        available_techs = [tid for tid in tech_ids if (tid, slot) not in booked]
        if available_techs:
            free[slot] = available_techs
    return free


def log_call_response(
    visit_id: int | None,
    customer_id: int,
    attempt_no: int,
    raw_input: str,
    key_pressed: str | None,
    outcome: str,
    notes: str = "",
) -> None:
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO call_responses
                (visit_id, customer_id, attempt_no, raw_input, key_pressed, outcome, notes)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            """,
            (visit_id, customer_id, attempt_no, raw_input, key_pressed, outcome, notes),
        )
        conn.commit()


def set_do_not_call(customer_id: int, visit_id: int | None, reason: str) -> None:
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            "UPDATE customers SET do_not_call = TRUE WHERE id = %s",
            (customer_id,),
        )
        if visit_id is not None:
            cur.execute(
                """
                UPDATE visits
                SET needs_human = TRUE,
                    status = 'needs_human',
                    decision_reason = %s,
                    updated_at = NOW()
                WHERE id = %s
                """,
                (reason, visit_id),
            )
        conn.commit()


def update_visit_status(
    visit_id: int,
    status: str,
    *,
    urgency: str | None = None,
    needs_human: bool | None = None,
    decision_reason: str | None = None,
    problem: str | None = None,
    increment_retry: bool = False,
) -> None:
    with get_conn() as conn:
        try:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE visits
                    SET status = %s,
                        urgency = COALESCE(%s, urgency),
                        needs_human = COALESCE(%s, needs_human),
                        decision_reason = COALESCE(%s, decision_reason),
                        problem = COALESCE(%s, problem),
                        retry_count = CASE WHEN %s THEN retry_count + 1 ELSE retry_count END,
                        updated_at = NOW()
                    WHERE id = %s
                    """,
                    (status, urgency, needs_human, decision_reason, problem, increment_retry, visit_id),
                )
                if status == "cancelled":
                    cur.execute("DELETE FROM final_schedule WHERE visit_id = %s", (visit_id,))
            conn.commit()
        except psycopg.errors.UniqueViolation:
            conn.rollback()
            # Slot was already reassigned (e.g., after cancellation); keep status and flag human
            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE visits
                    SET needs_human = COALESCE(%s, TRUE),
                        decision_reason = COALESCE(%s, decision_reason),
                        updated_at = NOW()
                    WHERE id = %s
                    """,
                    (needs_human, decision_reason, visit_id),
                )
            conn.commit()


def confirm_or_reschedule_visit(
    visit_id: int,
    target_slot: str,
    visit_date: date,
    reason: str,
) -> dict[str, Any]:
    """
    Confirm or move a visit to target_slot inside a transaction.
    Uses UNIQUE (technician_id, visit_date, slot) to prevent double booking.
    """
    with get_conn() as conn:
        try:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT id, customer_id, technician_id, slot FROM visits WHERE id = %s FOR UPDATE",
                    (visit_id,),
                )
                visit = cur.fetchone()
                if not visit:
                    return {"ok": False, "error": "visit_not_found"}

                # Keep current technician if staying in the same slot; otherwise pick a free one
                chosen_tech_id = visit["technician_id"]
                if target_slot != visit["slot"]:
                    cur.execute(
                        """
                        SELECT t.id
                        FROM technicians t
                        WHERE t.active = TRUE
                          AND NOT EXISTS (
                              SELECT 1 FROM visits v
                              WHERE v.technician_id = t.id
                                AND v.visit_date = %s
                                AND v.slot = %s
                                AND v.status <> 'cancelled'
                          )
                        ORDER BY t.id
                        LIMIT 1
                        """,
                        (visit_date, target_slot),
                    )
                    free_tech = cur.fetchone()
                    if not free_tech:
                        conn.rollback()
                        return {"ok": False, "error": "slot_full"}
                    chosen_tech_id = free_tech["id"]

                cur.execute(
                    """
                    UPDATE visits
                    SET technician_id = %s,
                        slot = %s,
                        status = 'confirmed',
                        needs_human = FALSE,
                        decision_reason = %s,
                        updated_at = NOW()
                    WHERE id = %s
                    """,
                    (chosen_tech_id, target_slot, reason, visit_id),
                )

                cur.execute(
                    """
                    INSERT INTO final_schedule
                        (visit_id, technician_id, customer_id, visit_date, slot, status, decision_reason)
                    VALUES (%s, %s, %s, %s, %s, 'confirmed', %s)
                    ON CONFLICT (visit_id) DO UPDATE
                    SET technician_id = EXCLUDED.technician_id,
                        slot = EXCLUDED.slot,
                        status = EXCLUDED.status,
                        decision_reason = EXCLUDED.decision_reason
                    """,
                    (visit_id, chosen_tech_id, visit["customer_id"], visit_date, target_slot, reason),
                )
            conn.commit()
            return {"ok": True, "technician_id": chosen_tech_id, "slot": target_slot}
        except psycopg.errors.UniqueViolation:
            conn.rollback()
            return {"ok": False, "error": "slot_conflict"}


def promote_from_waiting_list(
    technician_id: int,
    visit_date: date,
    freed_slot: str,
) -> dict[str, Any] | None:
    """
    Fill a freed slot from the waiting list inside a transaction.
    Spare slots that were never booked stay open for reschedules.
    """
    with get_conn() as conn:
        try:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT w.*, c.name AS customer_name, c.do_not_call
                    FROM waiting_list w
                    JOIN customers c ON c.id = w.customer_id
                    WHERE w.visit_date = %s
                      AND w.status = 'waiting'
                      AND c.do_not_call = FALSE
                      AND (w.preferred_slot IS NULL OR w.preferred_slot = %s)
                    ORDER BY
                      CASE WHEN w.preferred_slot = %s THEN 0 ELSE 1 END,
                      w.priority ASC,
                      w.id ASC
                    LIMIT 1
                    FOR UPDATE OF w SKIP LOCKED
                    """,
                    (visit_date, freed_slot, freed_slot),
                )
                candidate = cur.fetchone()
                if not candidate:
                    return None

                reason = f"Promoted {candidate['customer_name']} from waiting list into freed {freed_slot} slot."
                cur.execute(
                    """
                    INSERT INTO visits
                        (customer_id, technician_id, visit_date, slot, appliance, problem, status, decision_reason)
                    VALUES (%s, %s, %s, %s, %s, %s, 'confirmed', %s)
                    RETURNING id
                    """,
                    (
                        candidate["customer_id"],
                        technician_id,
                        visit_date,
                        freed_slot,
                        candidate["appliance"],
                        candidate["problem"],
                        reason,
                    ),
                )
                new_visit_id = cur.fetchone()["id"]

                cur.execute(
                    """
                    INSERT INTO final_schedule
                        (visit_id, technician_id, customer_id, visit_date, slot, status, decision_reason)
                    VALUES (%s, %s, %s, %s, %s, 'confirmed', %s)
                    """,
                    (new_visit_id, technician_id, candidate["customer_id"], visit_date, freed_slot, reason),
                )
                cur.execute(
                    "UPDATE waiting_list SET status = 'assigned' WHERE id = %s",
                    (candidate["id"],),
                )
            conn.commit()
            return {
                "waiting_list_id": candidate["id"],
                "visit_id": new_visit_id,
                "customer_name": candidate["customer_name"],
                "technician_id": technician_id,
                "slot": freed_slot,
                "reason": reason,
            }
        except psycopg.errors.UniqueViolation:
            conn.rollback()
            return None


def get_tomorrow_schedule_by_technician(visit_date: date | None = None) -> list[dict[str, Any]]:
    target = visit_date or tomorrow_date()
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT
                t.name AS technician_name,
                fs.slot,
                c.name AS customer_name,
                c.phone,
                c.landmark,
                v.appliance,
                v.problem,
                fs.status,
                fs.decision_reason
            FROM final_schedule fs
            JOIN technicians t ON t.id = fs.technician_id
            JOIN customers c ON c.id = fs.customer_id
            JOIN visits v ON v.id = fs.visit_id
            WHERE fs.visit_date = %s
            ORDER BY t.id, fs.slot
            """,
            (target,),
        )
        return list(cur.fetchall())
