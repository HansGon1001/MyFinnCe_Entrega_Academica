"""Database integrity for two-level catalogs; applied only via authorized migration."""
from django.db import migrations

SQL = [
    """ALTER TABLE categories_categorytemplate ADD CONSTRAINT cat_template_parent_type_fk
       FOREIGN KEY (parent_template_id, type) REFERENCES categories_categorytemplate(id, type)""",
    """ALTER TABLE categories_category ADD CONSTRAINT category_parent_owner_type_fk
       FOREIGN KEY (owner_id, parent_id, type) REFERENCES categories_category(owner_id, id, type)""",
    """CREATE FUNCTION myfinnce_app.ac04_validate_category() RETURNS trigger
       LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
       DECLARE parent_row myfinnce_app.categories_category%ROWTYPE;
               template_row myfinnce_app.categories_categorytemplate%ROWTYPE;
       BEGIN
         IF TG_OP = 'UPDATE' THEN
           IF (NEW.id, NEW.owner_id, NEW.type, NEW.parent_id, NEW.template_id)
               IS DISTINCT FROM (OLD.id, OLD.owner_id, OLD.type, OLD.parent_id, OLD.template_id)
             OR (OLD.template_id IS NOT NULL AND NEW.name IS DISTINCT FROM OLD.name) THEN
               RAISE EXCEPTION 'category structure is immutable' USING ERRCODE='23514';
           END IF;
           IF OLD.template_id IS NULL AND NOT OLD.active AND NEW.active THEN
               RAISE EXCEPTION 'archived category' USING ERRCODE='23514';
           END IF;
         END IF;
         IF NEW.parent_id IS NOT NULL THEN
           SELECT * INTO parent_row FROM myfinnce_app.categories_category
             WHERE id=NEW.parent_id AND owner_id=NEW.owner_id AND type=NEW.type;
           IF NOT FOUND OR parent_row.parent_id IS NOT NULL OR NEW.id=NEW.parent_id THEN
             RAISE EXCEPTION 'invalid category parent' USING ERRCODE='23514';
           END IF;
         END IF;
         IF NEW.template_id IS NOT NULL THEN
           SELECT * INTO template_row FROM myfinnce_app.categories_categorytemplate WHERE id=NEW.template_id;
           IF NOT FOUND OR NEW.name IS DISTINCT FROM template_row.name OR NEW.type IS DISTINCT FROM template_row.type
             OR (NEW.parent_id IS NULL) IS DISTINCT FROM (template_row.parent_template_id IS NULL)
             OR (NEW.parent_id IS NOT NULL AND parent_row.template_id IS DISTINCT FROM template_row.parent_template_id) THEN
               RAISE EXCEPTION 'invalid category template' USING ERRCODE='23514';
           END IF;
         ELSIF TG_OP='INSERT' OR (TG_OP='UPDATE' AND NEW.name IS DISTINCT FROM OLD.name) THEN
           IF EXISTS (SELECT 1 FROM myfinnce_app.categories_category c
                WHERE c.owner_id=NEW.owner_id AND c.type=NEW.type AND c.parent_id IS NOT DISTINCT FROM NEW.parent_id
                  AND c.template_id IS NOT NULL AND lower(c.name)=lower(NEW.name)) THEN
             RAISE EXCEPTION 'fixed category name collision' USING ERRCODE='23505', CONSTRAINT='category_fixed_name_collision';
           END IF;
         END IF;
         RETURN NEW;
       END $$""",
    "REVOKE ALL ON FUNCTION myfinnce_app.ac04_validate_category() FROM PUBLIC",
    """CREATE TRIGGER ac04_category_integrity BEFORE INSERT OR UPDATE ON categories_category
       FOR EACH ROW EXECUTE FUNCTION myfinnce_app.ac04_validate_category()""",
]
REVERSE = [
    "DROP TRIGGER ac04_category_integrity ON categories_category",
    "DROP FUNCTION myfinnce_app.ac04_validate_category()",
    "ALTER TABLE categories_category DROP CONSTRAINT category_parent_owner_type_fk",
    "ALTER TABLE categories_categorytemplate DROP CONSTRAINT cat_template_parent_type_fk",
]


class Migration(migrations.Migration):
    dependencies = [("categories", "0003_ac04_catalog")]
    operations = [migrations.RunSQL(SQL, reverse_sql=REVERSE)]
