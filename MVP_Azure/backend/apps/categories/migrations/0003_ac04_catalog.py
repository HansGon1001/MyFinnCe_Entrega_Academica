"""Frozen AC04 catalog v1. Source: docs/architecture/AC04_CATALOGO_V1.csv."""
from uuid import UUID, uuid5

from django.db import migrations

NAMESPACE = UUID("69c77c99-31d2-4b3f-9cf3-a49edc840401")
ROWS = (
    ("I01", "income", None, "Trabajo", 1),
    ("I01.01", "income", "I01", "Salario", 1),
    ("I01.02", "income", "I01", "Horas extras", 2),
    ("I01.03", "income", "I01", "Comisiones", 3),
    ("I01.04", "income", "I01", "Bonificaciones", 4),
    ("I01.05", "income", "I01", "Primas", 5),
    ("I01.06", "income", "I01", "Cesantías", 6),
    ("I02", "income", None, "Negocios", 2),
    ("I02.01", "income", "I02", "Ventas", 1),
    ("I02.02", "income", "I02", "Servicios profesionales", 2),
    ("I02.03", "income", "I02", "Trabajo independiente", 3),
    ("I02.04", "income", "I02", "Emprendimiento", 4),
    ("I03", "income", None, "Inversiones", 3),
    ("I03.01", "income", "I03", "Intereses", 1),
    ("I03.02", "income", "I03", "Dividendos", 2),
    ("I03.03", "income", "I03", "Rendimientos financieros", 3),
    ("I03.04", "income", "I03", "Arrendamientos", 4),
    ("I04", "income", None, "Ayudas económicas", 4),
    ("I04.01", "income", "I04", "Apoyo familiar", 1),
    ("I04.02", "income", "I04", "Subsidios", 2),
    ("I04.03", "income", "I04", "Becas", 3),
    ("I04.04", "income", "I04", "Regalos", 4),
    ("I05", "income", None, "Otros ingresos", 5),
    ("I05.01", "income", "I05", "Reembolsos", 1),
    ("I05.02", "income", "I05", "Premios", 2),
    ("I05.03", "income", "I05", "Ingresos extraordinarios", 3),
    ("E01", "expense", None, "Alimentación", 1),
    ("E01.01", "expense", "E01", "Mercado", 1),
    ("E01.02", "expense", "E01", "Restaurantes", 2),
    ("E01.03", "expense", "E01", "Comidas rápidas", 3),
    ("E01.04", "expense", "E01", "Cafeterías", 4),
    ("E01.05", "expense", "E01", "Domicilios", 5),
    ("E02", "expense", None, "Vivienda", 2),
    ("E02.01", "expense", "E02", "Arriendo", 1),
    ("E02.02", "expense", "E02", "Administración", 2),
    ("E02.03", "expense", "E02", "Mantenimiento", 3),
    ("E02.04", "expense", "E02", "Muebles", 4),
    ("E03", "expense", None, "Servicios públicos", 3),
    ("E03.01", "expense", "E03", "Energía", 1),
    ("E03.02", "expense", "E03", "Agua", 2),
    ("E03.03", "expense", "E03", "Gas", 3),
    ("E03.04", "expense", "E03", "Internet", 4),
    ("E03.05", "expense", "E03", "Telefonía", 5),
    ("E04", "expense", None, "Transporte", 4),
    ("E04.01", "expense", "E04", "Combustible", 1),
    ("E04.02", "expense", "E04", "Transporte público", 2),
    ("E04.03", "expense", "E04", "Parqueaderos", 3),
    ("E04.04", "expense", "E04", "Peajes", 4),
    ("E04.05", "expense", "E04", "Mantenimiento vehicular", 5),
    ("E04.06", "expense", "E04", "SOAT", 6),
    ("E05", "expense", None, "Educación", 5),
    ("E05.01", "expense", "E05", "Matrícula", 1),
    ("E05.02", "expense", "E05", "Cursos", 2),
    ("E05.03", "expense", "E05", "Libros", 3),
    ("E05.04", "expense", "E05", "Material académico", 4),
    ("E05.05", "expense", "E05", "Certificaciones", 5),
    ("E06", "expense", None, "Salud", 6),
    ("E06.01", "expense", "E06", "Medicamentos", 1),
    ("E06.02", "expense", "E06", "Consultas médicas", 2),
    ("E06.03", "expense", "E06", "Odontología", 3),
    ("E06.04", "expense", "E06", "Seguros médicos", 4),
    ("E07", "expense", None, "Deporte y bienestar", 7),
    ("E07.01", "expense", "E07", "Gimnasio", 1),
    ("E07.02", "expense", "E07", "Suplementos", 2),
    ("E07.03", "expense", "E07", "Equipamiento deportivo", 3),
    ("E08", "expense", None, "Compras personales", 8),
    ("E08.01", "expense", "E08", "Ropa", 1),
    ("E08.02", "expense", "E08", "Calzado", 2),
    ("E08.03", "expense", "E08", "Higiene personal", 3),
    ("E08.04", "expense", "E08", "Accesorios", 4),
    ("E09", "expense", None, "Tecnología", 9),
    ("E09.01", "expense", "E09", "Computadores", 1),
    ("E09.02", "expense", "E09", "Celulares", 2),
    ("E09.03", "expense", "E09", "Software", 3),
    ("E09.04", "expense", "E09", "Suscripciones tecnológicas", 4),
    ("E10", "expense", None, "Entretenimiento", 10),
    ("E10.01", "expense", "E10", "Videojuegos", 1),
    ("E10.02", "expense", "E10", "Cine", 2),
    ("E10.03", "expense", "E10", "Streaming", 3),
    ("E10.04", "expense", "E10", "Eventos", 4),
    ("E10.05", "expense", "E10", "Salidas", 5),
    ("E11", "expense", None, "Obligaciones financieras", 11),
    ("E11.01", "expense", "E11", "Intereses de créditos", 1),
    ("E11.02", "expense", "E11", "Comisiones bancarias", 2),
    ("E11.03", "expense", "E11", "Seguros", 3),
    ("E11.04", "expense", "E11", "Impuestos", 4),
    ("E12", "expense", None, "Familia y hogar", 12),
    ("E12.01", "expense", "E12", "Mascotas", 1),
    ("E12.02", "expense", "E12", "Regalos", 2),
    ("E12.03", "expense", "E12", "Ayuda familiar", 3),
    ("E12.04", "expense", "E12", "Artículos del hogar", 4),
    ("E13", "expense", None, "Viajes", 13),
    ("E13.01", "expense", "E13", "Alojamiento", 1),
    ("E13.02", "expense", "E13", "Tiquetes", 2),
    ("E13.03", "expense", "E13", "Turismo", 3),
    ("E14", "expense", None, "Otros gastos", 14),
    ("E14.01", "expense", "E14", "Imprevistos", 1),
    ("E14.02", "expense", "E14", "Donaciones", 2),
    ("E14.03", "expense", "E14", "Gastos diversos", 3),
)


def forwards(apps, schema_editor):
    alias = schema_editor.connection.alias
    Template = apps.get_model("categories", "CategoryTemplate")
    Category = apps.get_model("categories", "Category")
    User = apps.get_model("users", "User")
    templates = {}
    for code, kind, parent_code, name, order in ROWS:
        identifier = uuid5(NAMESPACE, code)
        template, _ = Template.objects.using(alias).get_or_create(
            id=identifier, defaults=dict(code=code, name=name, type=kind,
            parent_template_id=templates.get(parent_code), catalog_version=1, display_order=order))
        if (template.code, template.name, template.type, template.parent_template_id,
            template.catalog_version, template.display_order) != (
            code, name, kind, templates.get(parent_code), 1, order):
            raise RuntimeError("AC04 template collision")
        templates[code] = identifier
    for owner_id in User.objects.using(alias).values_list("id", flat=True).iterator(chunk_size=200):
        parents = {}
        for code, kind, parent_code, name, order in ROWS:
            category, _ = Category.objects.using(alias).get_or_create(
                owner_id=owner_id, template_id=templates[code],
                defaults=dict(name=name, type=kind, parent_id=parents.get(parent_code)))
            if (category.name, category.type, category.parent_id) != (name, kind, parents.get(parent_code)):
                raise RuntimeError("AC04 instance collision")
            parents[code] = category.id


def backwards(apps, schema_editor):
    alias = schema_editor.connection.alias
    Category = apps.get_model("categories", "Category")
    Template = apps.get_model("categories", "CategoryTemplate")
    Movement = apps.get_model("transactions", "Transaction")
    fixed = Category.objects.using(alias).filter(template__isnull=False)
    if Movement.objects.using(alias).filter(category_id__in=fixed.values("id")).exists():
        raise RuntimeError("AC04 rollback blocked: movements reference new categories")
    if Category.objects.using(alias).filter(template__isnull=True, parent__isnull=False).exists():
        raise RuntimeError("AC04 rollback blocked: custom hierarchy exists")
    # Preserve all legacy rows; remove only unused fixed instances, children first.
    fixed.filter(parent__isnull=False).delete()
    fixed.filter(parent__isnull=True).delete()
    Template.objects.using(alias).filter(parent_template__isnull=False).delete()
    Template.objects.using(alias).filter(parent_template__isnull=True).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("categories", "0002_ac04_hierarchy"),
        ("transactions", "0002_owner_foreign_keys"),
        ("users", "0003_academic_registration"),
    ]
    operations = [migrations.RunPython(forwards, backwards)]
