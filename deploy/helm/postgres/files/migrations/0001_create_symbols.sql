BEGIN;

SELECT pg_advisory_xact_lock(21121926, 1);

CREATE TABLE IF NOT EXISTS public.migrations (
    id text PRIMARY KEY,
    description text NOT NULL,
    applied_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    applied_by text NOT NULL DEFAULT current_user,
    CONSTRAINT migrations_id_format CHECK (id ~ '^[0-9]{4}$')
);

DO $migration$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM public.migrations
        WHERE id = '0001'
    ) THEN
        CREATE TABLE public.symbols (
            open numeric NOT NULL,
            close numeric NOT NULL,
            min numeric NOT NULL,
            max numeric NOT NULL,
            symbol text NOT NULL,
            opendate bigint NOT NULL,
            CONSTRAINT symbols_pkey PRIMARY KEY (symbol, opendate),
            CONSTRAINT symbols_symbol_not_blank CHECK (symbol <> '' AND symbol = btrim(symbol)),
            CONSTRAINT symbols_price_range CHECK (
                min <= max
                AND open BETWEEN min AND max
                AND close BETWEEN min AND max
            )
        );

        INSERT INTO public.migrations (id, description)
        VALUES ('0001', 'Create symbols OHLC table');
    END IF;
END;
$migration$ LANGUAGE plpgsql;

COMMIT;
