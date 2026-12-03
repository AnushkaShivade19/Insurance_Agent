"""Keyword search in PostgreSQL: a stored tsvector (title weighted above text) with a GIN index.

Before this, every new process loaded all passages into memory to build a keyword index (about 25 seconds on
Neon for 6,000 passages), which a serverless cold start cannot afford. PostgreSQL only: SQLite keeps the
in-memory index (development and tests).
"""
from django.db import migrations


def forward(apps, schema_editor):
    if schema_editor.connection.vendor != "postgresql":
        return
    schema_editor.execute(
        "ALTER TABLE chatbot_knowledgechunk ADD COLUMN IF NOT EXISTS search tsvector GENERATED ALWAYS AS ("
        "setweight(to_tsvector('english'::regconfig, coalesce(title, '')), 'A') || "
        "setweight(to_tsvector('english'::regconfig, coalesce(text, '')), 'B')) STORED")
    schema_editor.execute("CREATE INDEX IF NOT EXISTS chatbot_chunk_search_gin ON chatbot_knowledgechunk USING gin (search)")


def backward(apps, schema_editor):
    if schema_editor.connection.vendor == "postgresql":
        schema_editor.execute("ALTER TABLE chatbot_knowledgechunk DROP COLUMN IF EXISTS search")


class Migration(migrations.Migration):
    dependencies = [("knowledge", "0001_initial")]
    operations = [migrations.RunPython(forward, backward)]
