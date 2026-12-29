-- PostgreSQL schema for Voice AI Agent (Home Appliance Repair Confirmation)

CREATE TABLE IF NOT EXISTS customers (
    id SERIAL PRIMARY KEY,
    name VARCHAR(120) NOT NULL,
    phone VARCHAR(20) NOT NULL UNIQUE,
    address TEXT NOT NULL,
    landmark TEXT DEFAULT '',
    language_pref VARCHAR(16) DEFAULT 'en',
    do_not_call BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS technicians (
    id SERIAL PRIMARY KEY,
    name VARCHAR(120) NOT NULL,
    phone VARCHAR(20) NOT NULL UNIQUE,
    specialty VARCHAR(120) NOT NULL,
    active BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE IF NOT EXISTS visits (
    id SERIAL PRIMARY KEY,
    customer_id INTEGER NOT NULL REFERENCES customers(id) ON DELETE CASCADE,
    technician_id INTEGER NOT NULL REFERENCES technicians(id) ON DELETE RESTRICT,
    visit_date DATE NOT NULL,
    slot VARCHAR(10) NOT NULL CHECK (slot IN ('09-11', '11-13', '14-16', '16-18')),
    appliance VARCHAR(80) NOT NULL,
    problem TEXT NOT NULL,
    status VARCHAR(32) NOT NULL DEFAULT 'pending_confirmation'
        CHECK (status IN (
            'pending_confirmation',
            'confirmed',
            'tentative',
            'reschedule_requested',
            'cancelled',
            'needs_human'
        )),
    urgency VARCHAR(16) NOT NULL DEFAULT 'normal' CHECK (urgency IN ('normal', 'urgent')),
    retry_count INTEGER NOT NULL DEFAULT 0,
    needs_human BOOLEAN NOT NULL DEFAULT FALSE,
    decision_reason TEXT DEFAULT '',
    created_at TIMESTAMP NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMP NOT NULL DEFAULT NOW()
);

-- Prevent double-booking active visits for the same technician, date, and slot
CREATE UNIQUE INDEX IF NOT EXISTS uq_active_visit_slot
    ON visits (technician_id, visit_date, slot)
    WHERE status <> 'cancelled';

CREATE TABLE IF NOT EXISTS waiting_list (
    id SERIAL PRIMARY KEY,
    customer_id INTEGER NOT NULL REFERENCES customers(id) ON DELETE CASCADE,
    visit_date DATE NOT NULL,
    preferred_slot VARCHAR(10) CHECK (preferred_slot IN ('09-11', '11-13', '14-16', '16-18')),
    appliance VARCHAR(80) NOT NULL,
    problem TEXT NOT NULL,
    priority INTEGER NOT NULL DEFAULT 1,
    status VARCHAR(24) NOT NULL DEFAULT 'waiting'
        CHECK (status IN ('waiting', 'assigned', 'expired')),
    created_at TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS call_responses (
    id SERIAL PRIMARY KEY,
    visit_id INTEGER REFERENCES visits(id) ON DELETE CASCADE,
    customer_id INTEGER NOT NULL REFERENCES customers(id) ON DELETE CASCADE,
    attempt_no INTEGER NOT NULL DEFAULT 1,
    raw_input TEXT NOT NULL,
    key_pressed VARCHAR(16),
    outcome VARCHAR(40) NOT NULL,
    notes TEXT DEFAULT '',
    created_at TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS final_schedule (
    id SERIAL PRIMARY KEY,
    visit_id INTEGER NOT NULL UNIQUE REFERENCES visits(id) ON DELETE CASCADE,
    technician_id INTEGER NOT NULL REFERENCES technicians(id) ON DELETE RESTRICT,
    customer_id INTEGER NOT NULL REFERENCES customers(id) ON DELETE CASCADE,
    visit_date DATE NOT NULL,
    slot VARCHAR(10) NOT NULL CHECK (slot IN ('09-11', '11-13', '14-16', '16-18')),
    status VARCHAR(32) NOT NULL DEFAULT 'confirmed',
    decision_reason TEXT NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_final_schedule_slot UNIQUE (technician_id, visit_date, slot)
);
