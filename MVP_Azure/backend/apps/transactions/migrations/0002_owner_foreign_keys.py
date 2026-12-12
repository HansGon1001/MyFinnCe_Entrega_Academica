from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [("transactions", "0001_initial")]

    operations = [
        migrations.RunSQL(
            sql=[
                """ALTER TABLE transactions_transaction ADD CONSTRAINT movement_category_owner_type_fk
                   FOREIGN KEY (owner_id, category_id, type)
                   REFERENCES categories_category (owner_id, id, type)""",
                """ALTER TABLE transactions_accountentry ADD CONSTRAINT entry_movement_owner_fk
                   FOREIGN KEY (owner_id, transaction_id)
                   REFERENCES transactions_transaction (owner_id, id)""",
                """ALTER TABLE transactions_accountentry ADD CONSTRAINT entry_account_owner_fk
                   FOREIGN KEY (owner_id, account_id)
                   REFERENCES accounts_account (owner_id, id)""",
            ],
            reverse_sql=[
                "ALTER TABLE transactions_accountentry DROP CONSTRAINT entry_account_owner_fk",
                "ALTER TABLE transactions_accountentry DROP CONSTRAINT entry_movement_owner_fk",
                "ALTER TABLE transactions_transaction DROP CONSTRAINT movement_category_owner_type_fk",
            ],
        ),
    ]
