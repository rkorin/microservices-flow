BEGIN;
SELECT pg_advisory_xact_lock(21121926, 1);
DO $migration$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM public.migrations WHERE id = '0003') THEN
        INSERT INTO metronome.schedules (schedule_id, job_type, interval_seconds, cache_ttl_seconds)
        VALUES ('hyrs-v1', 'hyperliquid.read_symbols', 30, 7200),
               ('rpc-gas-v1', 'rpc.gas', 120, 7200);
        INSERT INTO public.migrations (id, description) VALUES ('0003', 'Seed Metronome schedules');
    END IF;
END;
$migration$ LANGUAGE plpgsql;
COMMIT;
