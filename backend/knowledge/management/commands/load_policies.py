import logging

from django.core.management.base import BaseCommand

from knowledge import policies


class Command(BaseCommand):
    help = "Download the policy PDFs listed in data/policy_documents.json and add them to the knowledge base."

    def add_arguments(self, parser):
        parser.add_argument("--rebuild", action="store_true", help="read every PDF again, for example after changing the chunking")

    def handle(self, *args, rebuild=False, **options):
        logging.getLogger("pypdf").setLevel(logging.ERROR)  # it reports every odd font
        entries = policies.manifest()
        chunks = failed = kept = 0
        for entry in entries:
            if not rebuild and policies.is_current(entry):
                kept += 1
                continue
            try:
                count = policies.save(entry, policies.fetch(entry))
            except Exception as error:
                failed += 1
                self.stdout.write(self.style.ERROR(f"FAIL  {entry['slug']}: {str(error)[:150]}"))
                continue
            chunks += count
            self.stdout.write(f"OK    {entry['slug']}: {count} chunks")
        removed = policies.remove_missing([entry["slug"] for entry in entries])
        linked = policies.link_plans()
        self.stdout.write(f"{linked} of this site's plans are checked against a wording.")
        self.stdout.write(self.style.SUCCESS(
            f"{chunks} chunks added, {kept} documents unchanged, {removed} removed, {failed} failed."))
