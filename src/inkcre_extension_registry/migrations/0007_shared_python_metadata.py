from tortoise import fields, migrations
from tortoise.migrations import operations as ops


class Migration(migrations.Migration):
    dependencies = [("models", "0006_auto_20261013_1914")]

    initial = False

    operations = [
        ops.AlterField(
            model_name="PythonFile",
            name="metadata_r2_key",
            field=fields.CharField(max_length=1024),
        ),
    ]
