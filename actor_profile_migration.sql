-- SkillBridge: safe, repeatable migration for Actor measurements.
-- Selects the SkillBridge database and adds each column only if it is missing.
USE SkillBridge;

SET @height_sql = IF(
    (SELECT COUNT(*)
       FROM information_schema.columns
      WHERE table_schema = DATABASE()
        AND table_name = 'Profile'
        AND column_name = 'height_cm') = 0,
    'ALTER TABLE Profile ADD COLUMN height_cm DECIMAL(5,2) NULL',
    'SELECT ''Profile.height_cm already exists'' AS migration_status'
);
PREPARE height_stmt FROM @height_sql;
EXECUTE height_stmt;
DEALLOCATE PREPARE height_stmt;

SET @weight_sql = IF(
    (SELECT COUNT(*)
       FROM information_schema.columns
      WHERE table_schema = DATABASE()
        AND table_name = 'Profile'
        AND column_name = 'body_weight_kg') = 0,
    'ALTER TABLE Profile ADD COLUMN body_weight_kg DECIMAL(5,2) NULL',
    'SELECT ''Profile.body_weight_kg already exists'' AS migration_status'
);
PREPARE weight_stmt FROM @weight_sql;
EXECUTE weight_stmt;
DEALLOCATE PREPARE weight_stmt;
