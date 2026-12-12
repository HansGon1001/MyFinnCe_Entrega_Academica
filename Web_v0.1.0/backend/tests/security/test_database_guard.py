from dataclasses import replace
from unittest.mock import Mock, call

import pytest

from config.database_guard import (
    Authorization, DatabaseGuardError, Destination, Operation, ServerIdentity, guarded_connection,
)


@pytest.fixture
def case():
    target = Destination(
        "test", "default", "test.example.invalid", 15432,
        "fixture_test", "fixture_schema", "fixture_role",
    )
    identity = ServerIdentity(
        "servidor simulado", target.port, target.database, target.schema,
        target.role, target.role, (target.schema,), "marcador simulado",
    )
    authorized = Authorization(
        target, frozenset({Operation.DDL, Operation.DML, Operation.RUN_TESTS, Operation.RESET_TEST}),
        identity.server_id, identity.marker,
    )
    events = Mock()
    events.connector.return_value = events.connection
    events.connection.read_identity.return_value = identity
    return target, identity, events, {
        "environment": target.environment,
        "alias": target.alias,
        "schema": target.schema,
        "databases": {target.alias: {
            "ENGINE": "django.db.backends.postgresql",
            "HOST": target.host,
            "PORT": str(target.port),
            "NAME": target.database,
            "USER": target.role,
            "TEST": {"NAME": target.database},
        }},
        "operation": Operation.DML,
        "connector": events.connector,
        "policy": (authorized,),
    }


def perform(request):
    with guarded_connection(**request) as connection:
        connection.perform_operation(request["operation"])


def assert_preconnection_denial(events, request, message):
    with pytest.raises(DatabaseGuardError, match=message):
        perform(request)
    assert events.mock_calls == []


def use_destination(request, target):
    request["environment"] = target.environment
    request["schema"] = target.schema
    request["databases"][target.alias].update(
        HOST=target.host, PORT=str(target.port), NAME=target.database, USER=target.role,
        TEST={"NAME": target.database} if target.environment == "test" else {},
    )


@pytest.fixture
def shared_local_case(case):
    target, _, events, request = case
    test = replace(
        request["policy"][0],
        destination=replace(target, host="127.0.0.1", port=5432, database="myfinnce_test", role="test_app"),
        operations=frozenset({Operation.DML}), marker="marcador TEST simulado",
    )
    development = replace(
        test,
        destination=replace(test.destination, environment="development", database="myfinnce_dev", role="dev_app"),
        marker="marcador DEV simulado",
    )
    request["policy"] = (development, test)
    use_destination(request, test.destination)
    return development, test, events, request


@pytest.mark.parametrize("profile_index", [0, 1], ids=["dev", "test"])
def test_accepts_both_approved_bases_on_shared_local_server(shared_local_case, profile_index):
    development, test, events, request = shared_local_case
    approved = (development, test)[profile_index]
    target = approved.destination
    use_destination(request, target)
    events.connection.read_identity.return_value = ServerIdentity(
        approved.server_id, target.port, target.database, target.schema,
        target.role, target.role, (target.schema,), approved.marker,
    )

    perform(request)

    assert events.mock_calls == [
        call.connector(target), call.connection.read_identity(),
        call.connection.perform_operation(Operation.DML), call.connection.close(),
    ]


@pytest.mark.parametrize("field,value", [
    ("environment", "azure"), ("database", "myfinnce_dev"), ("database", "postgres"),
    ("database", "other_database"), ("role", "dev_app"), ("role", "other_role"),
])
def test_unapproved_local_destination_fails_even_if_listed_in_policy(shared_local_case, field, value):
    _, test, events, request = shared_local_case
    invalid = replace(test.destination, **{field: value})
    use_destination(request, invalid)
    request["policy"] = (replace(test, destination=invalid),)
    assert_preconnection_denial(events, request, "bases y roles DEV y TEST")


@pytest.mark.parametrize("field,value", [
    ("alias", "other"), ("schema", "other_schema"), ("operation", Operation.DDL),
])
def test_shared_host_does_not_grant_alias_schema_or_operation(shared_local_case, field, value):
    _, _, events, request = shared_local_case
    request[field] = value
    assert_preconnection_denial(events, request, "alias default|autorización inequívoca")


@pytest.mark.parametrize("change", ["same_marker", "missing_marker", "different_server", "different_host", "different_port"])
def test_shared_policy_requires_one_server_and_distinct_base_markers(shared_local_case, change):
    development, test, events, request = shared_local_case
    variants = {
        "same_marker": replace(development, marker=test.marker),
        "missing_marker": replace(development, marker=""),
        "different_server": replace(development, server_id="otro servidor"),
        "different_host": replace(development, destination=replace(development.destination, host="127.0.0.2")),
        "different_port": replace(development, destination=replace(development.destination, port=55432)),
    }
    request["policy"] = (variants[change], test)
    assert_preconnection_denial(events, request, "comparte un servidor")


def test_dev_identity_cannot_authorize_test_write_on_same_server(shared_local_case):
    development, test, events, request = shared_local_case
    target = test.destination
    events.connection.read_identity.return_value = ServerIdentity(
        test.server_id, target.port, target.database, target.schema,
        target.role, target.role, (target.schema,), development.marker,
    )

    with pytest.raises(DatabaseGuardError, match="identidad o el marcador"):
        perform(request)

    assert events.mock_calls == [
        call.connector(target), call.connection.read_identity(), call.connection.close(),
    ]


def test_shared_local_destinations_are_disabled_by_default(shared_local_case):
    _, _, events, request = shared_local_case
    del request["policy"]
    assert_preconnection_denial(events, request, "autorización inequívoca")


@pytest.mark.parametrize("operation", [Operation.DML, Operation.DDL, Operation.RUN_TESTS, Operation.RESET_TEST])
def test_authorized_test_connection_is_verified_before_use(case, operation):
    target, _, events, request = case
    request["operation"] = operation
    perform(request)
    assert events.mock_calls == [
        call.connector(target), call.connection.read_identity(),
        call.connection.perform_operation(operation), call.connection.close(),
    ]


@pytest.mark.parametrize("field,value,message", [
    ("environment", None, "entorno explícito"),
    ("environment", "", "entorno explícito"),
    ("environment", "production", "entorno explícito"),
    ("schema", "other_schema", "autorización inequívoca"),
    ("schema", "", "nombres explícitos"),
    ("alias", "other", "alias default"),
    ("operation", Operation.READ, "autorización inequívoca"),
])
def test_request_fields_must_be_allowed(case, field, value, message):
    _, _, events, request = case
    request[field] = value
    assert_preconnection_denial(events, request, message)


@pytest.mark.parametrize("field,value,message", [
    ("HOST", "other.example.invalid", "autorización inequívoca"),
    ("PORT", 5432, "autorización inequívoca"),
    ("NAME", "other_test", "autorización inequívoca"),
    ("USER", "other_role", "autorización inequívoca"),
    ("NAME", "", "nombres explícitos"),
    ("NAME", "MYFINNCE_DB", "nombres explícitos"),
    ("NAME", "postgresql://test.example.invalid/%6Dyfinnce_db", "nombres explícitos"),
    ("NAME", "host=test.example.invalid dbname=myfinnce_db", "nombres explícitos"),
    ("USER", None, "nombres explícitos"),
    ("HOST", "", "único host"),
    ("HOST", "test.example.invalid,other.example.invalid", "único host"),
    ("HOST", "/tmp", "único host"),
    ("HOST", "0.0.0.0", "único host"),
    ("HOST", "127.1", "único host"),
    ("PORT", "", "puerto PostgreSQL"),
    ("PORT", "015432", "puerto PostgreSQL"),
    ("PORT", "15432,5432", "puerto PostgreSQL"),
    ("PORT", True, "puerto PostgreSQL"),
    ("PORT", 65536, "puerto PostgreSQL"),
    ("ENGINE", "django.db.backends.dummy", "estructurada"),
    ("URL", "postgresql://test.example.invalid/fixture_test", "parámetros no admitidos"),
    ("OPTIONS", {"service": "otro"}, "opciones"),
    ("OPTIONS", {"hostaddr": "192.0.2.1"}, "opciones"),
    ("OPTIONS", {"dbname": "myfinnce_db"}, "opciones"),
    ("OPTIONS", {"options": "-csearch_path=myfinnce"}, "opciones"),
    ("OPTIONS", {"conninfo": "postgresql://test.example.invalid/%6Dyfinnce_db"}, "opciones"),
    ("OPTIONS", {"assume_role": "otro"}, "opciones"),
    ("TEST", {"NAME": "fixture_dev"}, "TEST.NAME"),
    ("TEST", {"NAME": "fixture_azure"}, "TEST.NAME"),
    ("TEST", {"NAME": "myfinnce_db"}, "TEST.NAME"),
    ("TEST", {}, "TEST.NAME"),
    ("TEST", {"NAME": "fixture_test", "MIRROR": "dev"}, "alternativas de TEST"),
    ("TEST", {"NAME": "fixture_test", "DEPENDENCIES": ["dev"]}, "alternativas de TEST"),
])
def test_invalid_django_configuration(case, field, value, message):
    _, _, events, request = case
    config = request["databases"]["default"]
    config[field] = value
    if field == "NAME" and value == "other_test":
        config["TEST"]["NAME"] = value
    assert_preconnection_denial(events, request, message)


@pytest.mark.parametrize("field,value", [("database", "myfinnce_db"), ("schema", "myfinnce")])
def test_historical_target_is_prohibited_even_in_policy(case, field, value):
    target, _, events, request = case
    if field == "database":
        request["databases"]["default"].update(NAME=value, TEST={"NAME": value})
    else:
        request["schema"] = value
    request["policy"] = (replace(request["policy"][0], destination=replace(target, **{field: value})),)
    assert_preconnection_denial(events, request, "histórico")


@pytest.mark.parametrize("variable", [
    "PGHOST", "PGHOSTADDR", "PGPORT", "PGDATABASE", "PGUSER", "PGSERVICE", "PGSERVICEFILE",
    "PGOPTIONS", "PGPASSFILE", "DATABASE_URL", "DJANGO_DATABASE_URL",
])
def test_process_override_is_rejected_even_if_empty(case, monkeypatch, variable):
    _, _, events, request = case
    monkeypatch.setenv(variable, "")
    assert_preconnection_denial(events, request, "variables de conexión")


def test_secondary_alias_is_refused_even_if_not_selected(case):
    _, _, events, request = case
    request["databases"]["other"] = request["databases"]["default"].copy()
    assert_preconnection_denial(events, request, "alias default")


def test_default_policy_has_no_operational_destinations(case):
    _, _, events, request = case
    del request["policy"]
    assert_preconnection_denial(events, request, "autorización inequívoca")


def test_ambiguous_policy_refused(case):
    _, _, events, request = case
    request["policy"] *= 2
    assert_preconnection_denial(events, request, "autorización inequívoca")


@pytest.mark.parametrize("shared", ["endpoint", "server_id"])
def test_policy_cannot_share_a_server_between_environments(case, shared):
    target, _, events, request = case
    entry = request["policy"][0]
    other = replace(target, environment="development", database="fixture_dev", role="fixture_dev_role")
    if shared == "server_id":
        other = replace(other, host="alias.example.invalid")
    other_id = entry.server_id if shared == "server_id" else "otro identificador simulado"
    request["policy"] += (replace(entry, destination=other, server_id=other_id),)
    assert_preconnection_denial(events, request, "comparte un servidor")


@pytest.mark.parametrize("environment", ["development", "azure"])
def test_test_name_is_forbidden_outside_test_even_for_ddl(case, environment):
    target, _, events, request = case
    request.update(environment=environment, operation=Operation.DDL)
    request["policy"] = (replace(request["policy"][0], destination=replace(target, environment=environment)),)
    assert_preconnection_denial(events, request, "TEST.NAME")


@pytest.mark.parametrize("field", ["server_id", "marker"])
def test_missing_identity_in_policy_refused(case, field):
    _, _, events, request = case
    request["policy"] = (replace(request["policy"][0], **{field: ""}),)
    assert_preconnection_denial(events, request, "servidor y el marcador")


@pytest.mark.parametrize("environment,operation,message", [
    ("development", Operation.RUN_TESTS, "limitada a TEST"),
    ("azure", Operation.RUN_TESTS, "limitada a TEST"),
    ("development", Operation.RESET_TEST, "limitada a TEST"),
    ("azure", Operation.RESET_TEST, "limitada a TEST"),
    ("development", Operation.CREATE_DATABASE, "aprovisionador autorizado"),
    ("azure", Operation.CREATE_DATABASE, "aprovisionador autorizado"),
    ("test", Operation.CREATE_DATABASE, "aprovisionador autorizado"),
    ("development", Operation.DROP_DATABASE, "aprovisionador autorizado"),
    ("azure", Operation.DROP_DATABASE, "aprovisionador autorizado"),
    ("test", Operation.DROP_DATABASE, "aprovisionador autorizado"),
])
def test_lifecycle_restrictions_cannot_be_overridden_by_policy(case, environment, operation, message):
    target, _, events, request = case
    request.update(environment=environment, operation=operation)
    if environment != "test":
        request["databases"]["default"]["TEST"] = {}
    request["policy"] = (replace(
        request["policy"][0], destination=replace(target, environment=environment),
        operations=frozenset({operation}),
    ),)
    assert_preconnection_denial(events, request, message)


@pytest.mark.parametrize("field,value", [
    ("server_id", "servidor diferente"), ("port", 15433), ("database", "fixture_dev"),
    ("schema", "myfinnce"), ("role", "otro_rol"), ("session_role", "otro_rol"),
    ("search_path", ("fixture_schema", "myfinnce")), ("marker", "marcador diferente"),
])
@pytest.mark.parametrize("operation", [Operation.DDL, Operation.DML, Operation.RESET_TEST])
def test_mismatch_refused_before_mutation(case, field, value, operation):
    target, identity, events, request = case
    request["operation"] = operation
    events.connection.read_identity.return_value = replace(identity, **{field: value})

    with pytest.raises(DatabaseGuardError, match="identidad o el marcador"):
        perform(request)
    assert events.mock_calls == [call.connector(target), call.connection.read_identity(), call.connection.close()]


@pytest.mark.parametrize("failure", ["connector", "verification"])
def test_connector_or_identity_errors_are_sanitized(case, failure):
    target, _, events, request = case
    failing_call = events.connector if failure == "connector" else events.connection.read_identity
    failing_call.side_effect = RuntimeError("detalle interno simulado")

    with pytest.raises(DatabaseGuardError) as error:
        perform(request)
    assert "detalle interno simulado" not in str(error.value)
    assert error.value.__suppress_context__
    expected = [call.connector(target)]
    if failure == "verification":
        expected.extend([call.connection.read_identity(), call.connection.close()])
    assert events.mock_calls == expected
