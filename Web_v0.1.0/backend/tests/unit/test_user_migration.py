from django.db.migrations.loader import MigrationLoader
from django.db.migrations.operations.models import CreateModel
from django.db.models.functions import Lower


def test_user_initial_migration_creates_the_swappable_identity_after_auth():
    loader = MigrationLoader(None)
    key = ("users", "0001_initial")
    migration = loader.graph.nodes[key]

    assert migration.initial
    operation, = migration.operations
    assert isinstance(operation, CreateModel)
    assert operation.name == "User"
    plan = loader.graph.forwards_plan(key)
    assert plan.index(("contenttypes", "0002_remove_content_type_name")) < plan.index(
        ("auth", "0012_alter_user_first_name_max_length"),
    ) < plan.index(key)

    state = loader.project_state([key])
    user = state.apps.get_model("users", "User")
    assert user._meta.pk.get_internal_type() == "UUIDField"
    assert user._meta.get_field("email").unique
    assert not user._meta.get_field("email").null
    assert user._meta.get_field("name").max_length == 150
    assert user._meta.get_field("groups").related_model._meta.label == "auth.Group"
    assert user._meta.get_field("user_permissions").related_model._meta.label == "auth.Permission"
    constraint, = user._meta.constraints
    assert constraint.expressions == (Lower("email"),)
