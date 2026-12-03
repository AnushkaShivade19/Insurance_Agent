from django.db import migrations

from claims.catalog import CLAIM_CATALOG


def seed(apps, schema_editor):
    Claim = apps.get_model('claims', 'Claim')
    ClaimStep = apps.get_model('claims', 'ClaimStep')
    Requirement = apps.get_model('claims', 'DocumentRequirement')

    # An old view saved a status that was never one of the choices.
    Claim.objects.filter(status='Pending').update(status='FILED')

    for product_type, entry in CLAIM_CATALOG.items():
        if not ClaimStep.objects.filter(product_type=product_type).exists():
            ClaimStep.objects.bulk_create([
                ClaimStep(product_type=product_type, step_number=n, description=text)
                for n, text in enumerate(entry['steps'], start=1)
            ])
        for order, (code, name, help_text, mandatory, hindi, marathi) in enumerate(entry['documents'], start=1):
            Requirement.objects.get_or_create(product_type=product_type, code=code, defaults={
                'name': name, 'help_text': help_text, 'is_mandatory': mandatory,
                'translations': {'hi': hindi, 'mr': marathi}, 'order': order,
            })


class Migration(migrations.Migration):
    dependencies = [('claims', '0003_claim_documents')]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
