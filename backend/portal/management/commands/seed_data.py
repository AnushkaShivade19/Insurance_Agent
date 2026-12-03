import random
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.models import User
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from accounts.models import Agent
from insurance.models import FAQ, InsuranceProduct, Policy

PRODUCTS = [
    ("Gramin Suraksha Health Plan", "HEALTH", 4500, 300000, 18, 65,
     "Comprehensive health coverage for rural families covering hospitalization and critical illness."),
    ("Kisan Fasal Bima Yojana", "CROP", 1200, 100000, 18, 70,
     "Protects farmers against crop loss due to natural calamities, pests, and diseases."),
    ("Sampoorna Jeevan Life Cover", "LIFE", 8000, 1000000, 18, 60,
     "Term life insurance providing financial security to your family in your absence."),
    ("Pashu Dhan Raksha (Livestock)", "LIVESTOCK", 2500, 60000, 18, 70,
     "Insurance cover for cattle and livestock against accidental death and diseases."),
    ("Tractor & Vehicle Shield", "VEHICLE", 3500, 400000, 18, 70,
     "Complete protection for your tractor and two-wheelers against accidents and theft."),
]

FAQS = [
    ("What is a premium?", "A premium is the money you pay, usually every year, to keep your insurance active."),
    ("What is sum assured?", "Sum assured is the most the insurance will pay you under the policy."),
    ("Who is a nominee?", "A nominee is the person who receives the money if the policyholder dies. "
                          "Tell your nominee about the policy and where the papers are kept."),
    ("What happens if I miss a premium?", "The policy can lapse, which means the cover stops. "
                                         "Contact an agent quickly to ask about restarting it."),
    ("What is cashless treatment?", "In cashless treatment the hospital is paid by the insurer for approved costs, "
                                    "so you do not pay the whole bill first."),
    ("What is a waiting period?", "A waiting period is the time after buying a policy during which some illnesses are not covered."),
]

AGENTS = [
    ("Sunita Patil", "Pune", "Maharashtra", "Crop", "Marathi, Hindi", 8, "4.8"),
    ("Ramesh Yadav", "Nashik", "Maharashtra", "Health", "Hindi, Marathi", 5, "4.5"),
    ("Lakshmi Reddy", "Warangal", "Telangana", "Livestock", "Telugu, Hindi", 10, "4.9"),
    ("Arjun Gowda", "Mysuru", "Karnataka", "Vehicle", "Kannada, English", 4, "4.3"),
]


class Command(BaseCommand):
    help = "Add sample products, FAQs and agents. Safe to run again; it never deletes anything."

    def add_arguments(self, parser):
        parser.add_argument("--demo-user", action="store_true",
                            help="Also create demo / demo12345 with active policies (DEBUG only)")

    def handle(self, *args, **options):
        for name, kind, premium, cover, low, high, description in PRODUCTS:
            InsuranceProduct.objects.get_or_create(name=name, defaults={
                "product_type": kind, "base_premium": premium, "coverage_amount": cover,
                "min_entry_age": low, "max_entry_age": high, "description": description,
                "key_features": "24x7 support\nSimple claim process\nPolicy document in your account",
            })
            # Plans made before cover was recorded have 0, and then every claim is refused. Fill only those.
            InsuranceProduct.objects.filter(name=name, coverage_amount=0).update(coverage_amount=cover)
        for policy in Policy.objects.filter(sum_assured=0).select_related("product"):
            if policy.product.coverage_amount:
                Policy.objects.filter(pk=policy.pk).update(sum_assured=policy.product.coverage_amount)
        for question, answer in FAQS:
            FAQ.objects.get_or_create(question=question, defaults={"answer": answer, "category": "Basics"})
        for name, location, state, specialization, languages, years, rating in AGENTS:
            Agent.objects.get_or_create(name=name, defaults={
                "location": location, "state": state, "specialization": specialization, "languages": languages,
                "phone_number": f"+9190000{random.randint(10000, 99999)}", "experience_years": years, "rating": rating,
            })
        if options["demo_user"]:
            self.create_demo_user()
        self.stdout.write(self.style.SUCCESS("Sample data is ready. Next: python manage.py ingest_knowledge"))

    def create_demo_user(self):
        if not settings.DEBUG:
            raise CommandError("The demo user is for local development only.")
        user, created = User.objects.get_or_create(username="demo", defaults={"first_name": "Asha", "email": "demo@example.com"})
        if created:
            user.set_password("demo12345")
            user.save()
        user.profile.phone_number, user.profile.city = "9000000000", "Pune"
        user.profile.save()
        start = timezone.localdate() - timedelta(days=120)
        for number, kind in (("BS-DEMO-CROP", "CROP"), ("BS-DEMO-COW", "LIVESTOCK")):
            product = InsuranceProduct.objects.filter(product_type=kind).first()
            Policy.objects.get_or_create(policy_number=number, defaults={
                "user": user, "product": product, "status": "ACTIVE", "start_date": start,
                "expiry_date": start + timedelta(days=365), "premium_amount": product.base_premium,
                "sum_assured": product.coverage_amount, "nominee_name": "Ravi", "nominee_relation": "Spouse",
            })
