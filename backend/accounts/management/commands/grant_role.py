"""Give or take a role: python manage.py grant_role asha claims_officer [--remove]"""
from django.contrib.auth.models import Group, User
from django.core.management.base import BaseCommand, CommandError

from core.rbac import STAFF_ROLES, roles_of


class Command(BaseCommand):
    help = "Grant or remove a role (agent, claims_officer, analyst, admin)."

    def add_arguments(self, parser):
        parser.add_argument("username")
        parser.add_argument("role", choices=STAFF_ROLES)
        parser.add_argument("--remove", action="store_true")

    def handle(self, *args, username, role, remove=False, **options):
        user = User.objects.filter(username=username).first()
        if user is None:
            raise CommandError(f"No user {username}")
        group, _ = Group.objects.get_or_create(name=role)
        (user.groups.remove if remove else user.groups.add)(group)
        self.stdout.write(f"{username}: {', '.join(sorted(roles_of(user)))}")
