BEGIN;
SELECT pg_advisory_xact_lock(21121926, 1);
DO $migration$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM public.migrations WHERE id = '0002') THEN
        CREATE SCHEMA metronome;
        CREATE TABLE metronome.schedules (
            schedule_id text PRIMARY KEY CHECK (schedule_id <> '' AND schedule_id <> 'keys' AND schedule_id = btrim(schedule_id)),
            job_type text NOT NULL UNIQUE CHECK (btrim(job_type) <> ''),
            enabled boolean NOT NULL DEFAULT true,
            interval_seconds integer NOT NULL CHECK (interval_seconds > 0),
            cache_ttl_seconds integer NOT NULL DEFAULT 7200 CHECK (cache_ttl_seconds > 0),
            created_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
            updated_at timestamptz NOT NULL DEFAULT transaction_timestamp()
        );
        CREATE FUNCTION metronome.update_schedule_timestamp() RETURNS trigger AS $body$
        BEGIN
            NEW.updated_at := transaction_timestamp();
            RETURN NEW;
        END;
        $body$ LANGUAGE plpgsql;
        CREATE TRIGGER schedules_updated_at BEFORE UPDATE ON metronome.schedules
            FOR EACH ROW WHEN (OLD.* IS DISTINCT FROM NEW.*)
            EXECUTE FUNCTION metronome.update_schedule_timestamp();
        INSERT INTO public.migrations (id, description) VALUES ('0002', 'Create Metronome schedules');
    END IF;
END;
$migration$ LANGUAGE plpgsql;
COMMIT;
