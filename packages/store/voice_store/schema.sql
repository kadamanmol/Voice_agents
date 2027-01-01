CREATE TABLE IF NOT EXISTS business (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  name text NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS call (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  business_id uuid NOT NULL REFERENCES business ON DELETE CASCADE,
  name text NOT NULL,
  agent_channel smallint NOT NULL CHECK (agent_channel IN (0, 1)),
  language text NOT NULL,
  status text NOT NULL DEFAULT 'waiting'
    CHECK (status IN ('waiting', 'working', 'done', 'failed')),
  problem text,
  report jsonb,
  created_at timestamptz NOT NULL DEFAULT now(),
  started_at timestamptz,
  delete_after timestamptz NOT NULL DEFAULT now() + interval '30 days'
);

CREATE INDEX IF NOT EXISTS call_queue ON call (created_at) WHERE status IN ('waiting', 'working');
