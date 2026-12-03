import ast

from django.conf import settings
from django.test import SimpleTestCase

LAYERS = ["core", "speech", "accounts", "insurance", "claims", "knowledge", "assessment", "chatbot", "evals", "mcpserver", "portal"]


class LayerTests(SimpleTestCase):
    def test_apps_import_only_from_lower_layers(self):
        """Keeps the design in docs/ARCHITECTURE.md true. Migrations and tests may look anywhere."""
        wrong = []
        for level, app in enumerate(LAYERS):
            for file in (settings.BASE_DIR / app).rglob("*.py"):
                if "migrations" in file.parts or "tests" in file.relative_to(settings.BASE_DIR).parts or file.name == "tests.py":
                    continue
                for node in ast.walk(ast.parse(file.read_text(encoding="utf-8"))):
                    names = []
                    if isinstance(node, ast.Import):
                        names = [alias.name for alias in node.names]
                    elif isinstance(node, ast.ImportFrom) and node.level == 0:
                        names = [node.module]
                    wrong += [f"{file.relative_to(settings.BASE_DIR)} imports {name}" for name in names
                              if name.split(".")[0] in LAYERS[level + 1:]]
        self.assertEqual(wrong, [])
