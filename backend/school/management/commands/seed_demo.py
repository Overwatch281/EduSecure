from datetime import date, timedelta

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from academics.models import Absence, Evaluation, Grade, Subject
from accounts.models import Role, User
from courses.badges import evaluate_all
from courses.models import Assignment, Badge, Course, Discussion, Post, Resource, Section, VirtualSession
from messaging.models import Conversation, Member, Message
from school.models import Department, Enrollment, Program, SchoolClass, SchoolYear, Student, Teacher
from timetable.models import TimeSlot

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
            if not obj.email:
                # Adresse fictive, pour essayer « mot de passe oublié » (e-mail affiché dans la console).
                obj.email = f"{username}@demo.edusecure.test"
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
        department, _ = Department.objects.get_or_create(code="SEC", defaults={"name": "Enseignement secondaire"})
        program, _ = Program.objects.get_or_create(
            code="COL",
            defaults={"name": "Collège", "cycle": Program.Cycle.MIDDLE, "department": department, "duration_years": 4},
        )
        class_a, _ = SchoolClass.objects.get_or_create(
            name="6e A", school_year=year, defaults={"level": "6e", "capacity": 40, "main_teacher": teacher}
        )
        class_a.teachers.add(teacher)
        SchoolClass.objects.filter(school_year=year, program__isnull=True).update(program=program)
        SchoolClass.objects.get_or_create(
            name="6e B", school_year=year, defaults={"level": "6e", "capacity": 40, "program": program}
        )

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
        moussa, _ = Student.objects.get_or_create(
            registration_number="ELV-0002",
            defaults={
                "first_name": "Moussa",
                "last_name": "Traore",
                "birth_date": date(2014, 6, 11),
                "sex": "M",
                "school_class": class_a,
            },
        )

        for student in (alice, moussa):
            Enrollment.objects.get_or_create(
                student=student,
                school_year=year,
                defaults={"school_class": class_a, "status": Enrollment.Status.VALIDATED},
            )

        maths, _ = Subject.objects.get_or_create(code="MATH", defaults={"name": "Mathématiques"})
        french, _ = Subject.objects.get_or_create(code="FR", defaults={"name": "Français"})
        scores = {
            ("Devoir 1", maths): {alice: 14, moussa: 11},
            ("Interrogation", maths): {alice: 17, moussa: 9},
            ("Dictée", french): {alice: 12, moussa: 15},
        }
        for (title, subject), by_student in scores.items():
            evaluation, _ = Evaluation.objects.get_or_create(
                school_class=class_a,
                subject=subject,
                title=title,
                defaults={"teacher": teacher, "date": date(2026, 10, 15), "term": 1},
            )
            for student, score in by_student.items():
                Grade.objects.get_or_create(evaluation=evaluation, student=student, defaults={"score": score})

        Absence.objects.get_or_create(
            student=moussa,
            date=date(2026, 10, 20),
            defaults={"period": "8h-10h", "subject": maths, "recorded_by": prof},
        )
        Absence.objects.get_or_create(
            student=alice,
            date=date(2026, 11, 3),
            defaults={
                "kind": Absence.Kind.LATE,
                "period": "8h",
                "is_justified": True,
                "reason": "Transport",
                "recorded_by": prof,
            },
        )

        for weekday, start, end, subject, room in [
            (1, "08:00", "10:00", maths, "Salle 12"),
            (1, "10:15", "12:00", french, "Salle 12"),
            (2, "08:00", "09:00", french, "Salle 12"),
            (3, "10:15", "12:15", maths, "Salle 4"),
            (4, "14:00", "16:00", maths, "Salle 12"),
            (5, "08:00", "10:00", french, "Salle 12"),
        ]:
            TimeSlot.objects.get_or_create(
                school_class=class_a,
                weekday=weekday,
                start_time=start,
                defaults={"end_time": end, "subject": subject, "teacher": teacher, "room": room},
            )

        course, created = Course.objects.get_or_create(
            school_class=class_a,
            subject=maths,
            defaults={
                "teacher": teacher,
                "title": "Mathématiques 6e",
                "summary": "Nombres, géométrie et calcul mental. Chaque chapitre contient le cours, "
                "des exercices et des liens utiles.",
                "is_published": True,
            },
        )
        if created:
            chapters = [
                (
                    "Chapitre 1 : Nombres entiers et décimaux",
                    [
                        (
                            "PAGE",
                            "Le cours",
                            "Un nombre décimal s'écrit avec une virgule.\n\n"
                            "Exemple : 3,25 = 3 + 2/10 + 5/100.\n\n"
                            "À retenir : on compare d'abord les parties entières.",
                        ),
                        ("LINK", "Exercices interactifs", "https://fr.khanacademy.org/math"),
                    ],
                ),
                (
                    "Chapitre 2 : Fractions",
                    [
                        (
                            "PAGE",
                            "Le cours",
                            "Une fraction a/b représente a parts d'une unité partagée en b parts égales.",
                        )
                    ],
                ),
            ]
            for position, (title, items) in enumerate(chapters, start=1):
                section = Section.objects.create(course=course, title=title, position=position)
                for rank, (kind, rtitle, content) in enumerate(items, start=1):
                    Resource.objects.create(
                        section=section,
                        kind=kind,
                        title=rtitle,
                        body=content if kind == "PAGE" else "",
                        url=content if kind == "LINK" else "",
                        position=rank,
                        created_by=prof,
                    )

        first_section = course.sections.order_by("position").first()
        if first_section and not Assignment.objects.filter(section__course=course).exists():
            Assignment.objects.create(
                section=first_section,
                title="Exercices sur les nombres décimaux",
                instructions="Faites les exercices 1 à 5 de la page 12.\n"
                "Écrivez vos réponses ci-dessous ou joignez une photo de votre cahier.",
                due_at=timezone.now() + timedelta(days=7),
                created_by=prof,
            )

        if not course.discussions.exists():
            discussion = Discussion.objects.create(course=course, author=eleve, title="Comment comparer 2,5 et 2,45 ?")
            Post.objects.create(discussion=discussion, author=eleve, body="Je ne sais pas lequel est le plus grand.")
            Post.objects.create(
                discussion=discussion,
                author=prof,
                body="Écris-les avec le même nombre de chiffres après la virgule : 2,50 et 2,45.\n"
                "Lequel est le plus grand ?",
            )

        if not course.badges.exists():
            Badge.objects.create(
                course=course,
                name="Maths 6e terminé",
                description="Toutes les activités du cours sont faites.",
                icon=Badge.Icon.TROPHY,
                criterion=Badge.Criterion.COMPLETION,
                is_certificate=True,
            )
            demo = Badge.objects.create(
                course=course,
                name="As des décimaux",
                icon=Badge.Icon.STAR,
                criterion=Badge.Criterion.AVERAGE,
                threshold=16,
            )
            evaluate_all(demo)

        if not VirtualSession.objects.filter(course=course).exists():
            tomorrow = timezone.localtime() + timedelta(days=1)
            VirtualSession.objects.create(
                course=course,
                title="Révisions avant le contrôle",
                description="Questions sur les décimaux et correction de l'exercice 3.",
                starts_at=tomorrow.replace(hour=17, minute=0, second=0, microsecond=0),
                duration_minutes=45,
                url="https://meet.jit.si/EduSecure-demo-maths-6eA",
                created_by=prof,
            )

        if not Conversation.objects.filter(members__user=parent).exists():
            conversation = Conversation.objects.create(
                subject="Rendez-vous parents-professeur", created_by=parent, last_message_at=timezone.now()
            )
            Member.objects.create(conversation=conversation, user=parent, last_read_at=timezone.now())
            Member.objects.create(conversation=conversation, user=prof)
            Message.objects.create(
                conversation=conversation,
                sender=parent,
                body="Bonjour Madame Diallo,\nPourrions-nous nous rencontrer pour parler des progrès d'Alice ?",
            )

        self.stdout.write(
            self.style.SUCCESS(
                "Données de démonstration prêtes. Comptes : admin, direction, prof, parent, eleve "
                f"(mot de passe : {DEMO_PASSWORD})."
            )
        )
