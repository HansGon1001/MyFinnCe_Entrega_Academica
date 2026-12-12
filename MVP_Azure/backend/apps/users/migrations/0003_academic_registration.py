from django.db import migrations


# Only the migration owner can write the user table directly. Grant EXECUTE
# individually to the application role AFTER reviewing and applying the migration.
FORWARD = """
CREATE FUNCTION myfinnce_app.register_academic_user(
    p_id uuid, p_email text, p_name text, p_password text
) RETURNS uuid
LANGUAGE sql
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $function$
    INSERT INTO myfinnce_app.users_user
        (id, email, name, password, date_joined, last_login, is_active, is_staff, is_superuser)
    SELECT p_id, lower(btrim(p_email)), btrim(p_name), p_password, statement_timestamp(),
           NULL, TRUE, FALSE, FALSE
    WHERE length(btrim(p_email)) BETWEEN 3 AND 254
      AND length(btrim(p_name)) BETWEEN 1 AND 150
      AND length(p_password) <= 128
      AND p_password LIKE 'argon2$argon2id$%'
    ON CONFLICT DO NOTHING
    RETURNING id;
$function$;
REVOKE ALL ON FUNCTION myfinnce_app.register_academic_user(uuid, text, text, text) FROM PUBLIC;
"""

REVERSE = "DROP FUNCTION myfinnce_app.register_academic_user(uuid, text, text, text);"


class Migration(migrations.Migration):
    dependencies = [("users", "0002_loginattempt")]
    operations = [migrations.RunSQL(FORWARD, REVERSE)]
