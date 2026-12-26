BEGIN;

ALTER TABLE problem_bank.problems
    ADD COLUMN generated_key text UNIQUE CHECK (generated_key ~ '^[0-9a-f]{64}$');

ALTER TABLE problem_bank.problem_revisions
    DROP CONSTRAINT problem_revisions_source_check,
    DROP CONSTRAINT problem_revisions_answer_format_check,
    ADD COLUMN generation_metadata jsonb,
    ADD CONSTRAINT problem_revisions_source_format_check CHECK (
        (source = 'manual' AND answer_format IN ('integer', 'integer_matrix')
            AND generation_metadata IS NULL)
        OR (source = 'generated' AND answer_format = 'exact_json'
            AND generation_metadata IS NOT NULL
            AND jsonb_typeof(generation_metadata) = 'object')
    );

ALTER TABLE problem_bank.answer_keys
    DROP CONSTRAINT answer_keys_value_check,
    ADD CONSTRAINT answer_keys_value_check CHECK (jsonb_typeof(value) <> 'null');

-- Keep the existing answer-key format for manually authored revisions.
CREATE FUNCTION problem_bank.check_generated_answer_format()
RETURNS trigger
LANGUAGE plpgsql
SET search_path = pg_catalog
AS $$
BEGIN
    IF jsonb_typeof(NEW.value) NOT IN ('number', 'array') AND NOT EXISTS (
        SELECT 1
        FROM problem_bank.problem_revisions
        WHERE id = NEW.revision_id AND source = 'generated'
    ) THEN
        RAISE EXCEPTION 'Manual answer keys must be numbers or arrays'
            USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER check_generated_answer_format
    BEFORE INSERT OR UPDATE OF revision_id, value ON problem_bank.answer_keys
    FOR EACH ROW EXECUTE FUNCTION problem_bank.check_generated_answer_format();

REVOKE ALL ON FUNCTION problem_bank.check_generated_answer_format() FROM PUBLIC;

COMMIT;
