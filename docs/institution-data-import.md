# Institution Data Import

The `institution` and `course` tables intentionally match Corpus Server's
PostgreSQL schema and retain Corpus UUIDs. Import them once after applying the
Intern Activity Tracker migrations and before enabling user login.

```bash
pg_dump "$CORPUS_DATABASE_URL" \
  --data-only \
  --column-inserts \
  --table=public.institution \
  --table=public.course \
  --file=/tmp/corpus-institutions.sql

psql "$DATABASE_URL" \
  --variable=ON_ERROR_STOP=1 \
  --single-transaction \
  --file=/tmp/corpus-institutions.sql
```

The destination tables must be empty. The foreign key from `course` to
`institution` ensures courses cannot be restored without their parent rows.

Verify the import before application traffic is enabled:

```sql
SELECT COUNT(*) AS institutions FROM institution;
SELECT COUNT(*) AS courses FROM course;
SELECT COUNT(*) AS orphaned_courses
FROM course AS c
LEFT JOIN institution AS i ON i.id = c.institution_id
WHERE i.id IS NULL;
```

`orphaned_courses` must be zero. This procedure is an initial seed, not a
repeatable synchronization mechanism.
