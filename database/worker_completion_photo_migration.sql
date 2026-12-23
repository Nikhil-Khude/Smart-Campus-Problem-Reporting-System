USE smart_campus;

-- Add the column only when upgrading a database that does not have it yet.
SET @completion_photo_column_exists = (
    SELECT COUNT(*)
    FROM information_schema.columns
    WHERE table_schema = DATABASE()
      AND table_name = 'WORKER_ASSIGNMENT'
      AND column_name = 'completion_image_path'
);

SET @completion_photo_migration = IF(
    @completion_photo_column_exists = 0,
    'ALTER TABLE WORKER_ASSIGNMENT ADD COLUMN completion_image_path VARCHAR(500) NULL AFTER assignment_status',
    'SELECT ''completion_image_path already exists'' AS migration_status'
);

PREPARE completion_photo_statement FROM @completion_photo_migration;
EXECUTE completion_photo_statement;
DEALLOCATE PREPARE completion_photo_statement;
