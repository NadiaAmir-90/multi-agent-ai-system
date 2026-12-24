CREATE TABLE IF NOT EXISTS studio_edit_sources (
    owner_hash text NOT NULL,
    project_id text NOT NULL,
    revision integer NOT NULL,
    source_id text NOT NULL,
    kind text NOT NULL,
    page_id text NOT NULL,
    digest text NOT NULL,
    body text NOT NULL,
    terms tsvector GENERATED ALWAYS AS (to_tsvector('simple', body)) STORED,
    PRIMARY KEY (owner_hash, project_id, revision, source_id),
    FOREIGN KEY (project_id,revision) REFERENCES studio_versions(project_id,revision) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS studio_edit_terms ON studio_edit_sources USING gin(terms);
DO $$
BEGIN
    IF to_regtype('vector') IS NOT NULL THEN
        CREATE TABLE IF NOT EXISTS studio_edit_vectors (
            owner_hash text NOT NULL,
            project_id text REFERENCES studio_projects(project_id) ON DELETE CASCADE,
            digest text NOT NULL,
            model text NOT NULL,
            embedding vector(1536) NOT NULL,
            PRIMARY KEY (owner_hash, project_id, digest, model)
        );
    END IF;
END $$;
