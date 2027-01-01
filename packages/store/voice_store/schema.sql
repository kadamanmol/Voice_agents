CREATE TABLE IF NOT EXISTS business (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  name text NOT NULL
);
-- Two businesses may share a name.
ALTER TABLE business DROP CONSTRAINT IF EXISTS business_name_key;
ALTER TABLE business ADD COLUMN IF NOT EXISTS retell_key text;  -- encrypted

-- Someone who signed in. The login service holds passwords, and we never see them.
CREATE TABLE IF NOT EXISTS person (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  issuer text NOT NULL,
  subject text NOT NULL,
  name text NOT NULL,
  email text NOT NULL,
  email_verified boolean NOT NULL,
  UNIQUE (issuer, subject)
);

CREATE TABLE IF NOT EXISTS member (
  business_id uuid NOT NULL REFERENCES business ON DELETE CASCADE,
  person_id uuid NOT NULL REFERENCES person ON DELETE CASCADE,
  role text NOT NULL CHECK (role IN ('owner', 'member')),
  joined_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (business_id, person_id)
);

CREATE TABLE IF NOT EXISTS session (
  token_hash text PRIMARY KEY,
  person_id uuid NOT NULL REFERENCES person ON DELETE CASCADE,
  business_id uuid REFERENCES business ON DELETE SET NULL,
  expires_at timestamptz NOT NULL
);

CREATE TABLE IF NOT EXISTS invitation (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  business_id uuid NOT NULL REFERENCES business ON DELETE CASCADE,
  email text NOT NULL,
  role text NOT NULL CHECK (role IN ('owner', 'member')),
  expires_at timestamptz NOT NULL,
  UNIQUE (business_id, email)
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
  agent_id text,  -- empty when the action is not about an agent
  who text NOT NULL,
  what text NOT NULL,
  at timestamptz NOT NULL DEFAULT now()
);
ALTER TABLE action ALTER COLUMN agent_id DROP NOT NULL;

-- The first release of a new agent has no older version.
ALTER TABLE release ALTER COLUMN old_version DROP NOT NULL;

-- What the caller asked for, and who dealt with it. Plain json keeps the order of the answers.
ALTER TABLE call
  ADD COLUMN IF NOT EXISTS answers json,
  ADD COLUMN IF NOT EXISTS handled_by text,
  ADD COLUMN IF NOT EXISTS handled_at timestamptz;
UPDATE call SET answers = (report->'answers')::json WHERE answers IS NULL AND report ? 'answers';
