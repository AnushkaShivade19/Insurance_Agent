"""The passages table now belongs to the knowledge app. The table itself is not touched."""
from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [("chatbot", "0003_pgvector"), ("knowledge", "0001_initial")]

    operations = [
        migrations.SeparateDatabaseAndState(state_operations=[migrations.DeleteModel(name="KnowledgeChunk")]),
    ]
