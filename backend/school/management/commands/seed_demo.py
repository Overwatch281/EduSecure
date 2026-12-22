from datetime import date

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from accounts.models import Role, User
from school.models import SchoolClass, SchoolYear, Student, Teacher

DEMO_PASSWORD = "Demo-EduSecure-2026"


class Command(BaseCommand):
    help = "Crée des données de démonstration (développement uniquement)."

    def add_arguments(self, parser):
        parser.add_argument("--force", action="store_true", help="Autoriser hors mode DEBUG.")

    @transaction.atomic
    def handle(self, *args, force=False, **options):
        if not settings.DEBUG and not force:
            raise CommandError("Refusé hors mode DEBUG. Utilisez --force si vous êtes sûr.")

        def user(username, role, first, last):
            obj, created = User.objects.get_or_create(
                username=username, defaults={"role": role, "first_name": first, "last_name": last}
            )
            if created:
                obj.set_password(DEMO_PASSWORD)
                obj.save()
            return obj

        user("admin", Role.ADMIN, "Admin", "EduSecure")
        user("direction", Role.DIRECTION, "Mariam", "Ouattara")
        prof = user("prof", Role.TEACHER, "Awa", "Diallo")
        parent = user("parent", Role.PARENT, "Ibrahim", "Kone")
        eleve = user("eleve", Role.STUDENT, "Alice", "Kone")

        year, _ = SchoolYear.objects.get_or_create(
            label="2026-2027",
            defaults={"start_date": date(2026, 9, 1), "end_date": date(2027, 7, 1), "is_current": True},
        )
        teacher, _ = Teacher.objects.get_or_create(user=prof, defaults={"staff_number": "ENS-001", "subjects": "Maths"})
        class_a, _ = SchoolClass.objects.get_or_create(
            name="6e A", school_year=year, defaults={"level": "6e", "capacity": 40, "main_teacher": teacher}
        )
        class_a.teachers.add(teacher)
        SchoolClass.objects.get_or_create(name="6e B", school_year=year, defaults={"level": "6e", "capacity": 40})

        alice, _ = Student.objects.get_or_create(
            registration_number="ELV-0001",
            defaults={
                "first_name": "Alice",
                "last_name": "Kone",
                "birth_date": date(2014, 3, 2),
                "sex": "F",
                "school_class": class_a,
                "user": eleve,
            },
        )
        alice.parents.add(parent)
        Student.objects.get_or_create(
            registration_number="ELV-0002",
            defaults={
                "first_name": "Moussa",
                "last_name": "Traore",
                "birth_date": date(2014, 6, 11),
                "sex": "M",
                "school_class": class_a,
            },
        )

        self.stdout.write(
            self.style.SUCCESS(
                "Données de démonstration prêtes. Comptes : admin, direction, prof, parent, eleve "
                f"(mot de passe : {DEMO_PASSWORD})."
            )
        )
