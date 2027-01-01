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

-- Calls read from a voice platform. An uploaded recording leaves these empty.
ALTER TABLE call
  ADD COLUMN IF NOT EXISTS platform_id text,
  ADD COLUMN IF NOT EXISTS agent_id text,
  ADD COLUMN IF NOT EXISTS version integer,
  ADD COLUMN IF NOT EXISTS phone boolean,
  ADD COLUMN IF NOT EXISTS early_hangup boolean;
CREATE UNIQUE INDEX IF NOT EXISTS call_platform ON call (business_id, platform_id);

-- A platform call the business deleted here, so that the next import does not bring it back.
CREATE TABLE IF NOT EXISTS deleted_call (
  business_id uuid NOT NULL REFERENCES business ON DELETE CASCADE,
  platform_id text NOT NULL,
  PRIMARY KEY (business_id, platform_id)
);

CREATE TABLE IF NOT EXISTS release (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  business_id uuid NOT NULL REFERENCES business ON DELETE CASCADE,
  agent_id text NOT NULL,
  old_version integer NOT NULL,
  new_version integer NOT NULL,
  changes jsonb NOT NULL,
  fingerprint text NOT NULL,
  status text NOT NULL DEFAULT 'testing'
    CHECK (status IN ('testing', 'approved', 'live', 'finished', 'returned', 'dropped')),
  approved_by text,
  approved_at timestamptz,
  -- {"+1...": {"share": 10, "original": {...}, "current": {...}}}
  numbers jsonb NOT NULL DEFAULT '{}',
  created_at timestamptz NOT NULL DEFAULT now()
);
-- One open release for each agent.
CREATE UNIQUE INDEX IF NOT EXISTS release_open ON release (business_id, agent_id)
  WHERE status IN ('testing', 'approved', 'live');

CREATE TABLE IF NOT EXISTS action (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  business_id uuid NOT NULL REFERENCES business ON DELETE CASCADE,
  agent_id text NOT NULL,
  who text NOT NULL,
  what text NOT NULL,
  at timestamptz NOT NULL DEFAULT now()
);
