"""Punto de entrada de los comandos de Django."""

import sys

from django.core.management import execute_from_command_line
from django.db import connections

from config.database_guard import DatabaseGuardError
from config.database_tools import (
    DATABASE_COMMANDS, migration_command, migration_operation, refuse_database_lifecycle,
    validate_makemigrations, validate_migration_database,
)


def main(argv):
    if len(argv) > 1 and argv[1] in DATABASE_COMMANDS:
        try:
            command, *args = argv[1:]
            if command == "makemigrations":
                validate_makemigrations(args)
            elif command in ("migrate", "provision_demo_users", "sqlmigrate"):
                token = migration_operation.set(migration_command(command, args))
                try:
                    validate_migration_database()
                    return execute_from_command_line(argv)
                finally:
                    try:
                        connections.close_all()
                    finally:
                        migration_operation.reset(token)
            else:
                refuse_database_lifecycle()
        except DatabaseGuardError as error:
            raise SystemExit(str(error)) from None
    execute_from_command_line(argv)


if __name__ == "__main__":
    main(sys.argv)
