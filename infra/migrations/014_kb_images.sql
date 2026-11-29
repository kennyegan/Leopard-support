-- Screenshots that belong to TechSpot article steps. Served only through the signed-in API.
ALTER TABLE sections ADD COLUMN IF NOT EXISTS step_images jsonb NOT NULL DEFAULT '[]';
ALTER TABLE sections ADD COLUMN IF NOT EXISTS images jsonb NOT NULL DEFAULT '[]';
CREATE TABLE IF NOT EXISTS kb_images (
 corpus_version text NOT NULL, id text NOT NULL, content_type text NOT NULL, data bytea NOT NULL,
 PRIMARY KEY(corpus_version, id)
);
