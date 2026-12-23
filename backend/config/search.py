"""Recherche globale (Ctrl+K) : chaque groupe ne contient que ce que l'utilisateur a déjà le droit de voir."""

from django.db.models import Q
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle
from rest_framework.views import APIView

from accounts.models import Role, User
from accounts.permissions import has_role
from courses.access import visible_courses
from courses.models import Resource
from courses.views import visible_assignments, visible_quizzes
from notifications.services import visible_announcements
from school.views import visible_classes, visible_students

LIMIT = 5


class SearchThrottle(UserRateThrottle):
    rate = "60/min"


def _words(q):
    return [w for w in q.split() if w][:5]


def _match(fields, words):
    """Chaque mot doit apparaître dans au moins un des champs (sans tenir compte des majuscules)."""
    cond = Q()
    for w in words:
        part = Q()
        for f in fields:
            part |= Q(**{f"{f}__icontains": w})
        cond &= part
    return cond


class SearchView(APIView):
    throttle_classes = [SearchThrottle]

    def get(self, request):
        q = " ".join(str(request.query_params.get("q", "")).split())[:80]
        if len(q) < 2:
            return Response({"q": q, "groups": []})
        user, words = request.user, _words(q)
        groups = []

        def add(key, label, items):
            if items:
                groups.append({"key": key, "label": label, "items": items})

        family = user.role in (Role.STUDENT, Role.PARENT)
        students = (
            visible_students(user)
            .select_related("school_class")
            .filter(_match(["first_name", "last_name", "registration_number"], words))[:LIMIT]
        )
        add(
            "students",
            "Mes enfants" if user.role == Role.PARENT else "Élèves",
            [
                {
                    "title": f"{s.last_name.upper()} {s.first_name}",
                    "detail": " · ".join(
                        x for x in [s.school_class.name if s.school_class_id else "", s.registration_number] if x
                    ),
                    "href": f"/eleves/{s.id}",
                }
                for s in students
            ],
        )
        if not family:
            classes = visible_classes(user).filter(_match(["name"], words))[:LIMIT]
            add(
                "classes",
                "Classes",
                [{"title": c.name, "detail": "Classe", "href": f"/eleves?classe={c.id}"} for c in classes],
            )

        courses = visible_courses(user).filter(_match(["title", "subject__name", "school_class__name"], words))[:LIMIT]
        add(
            "courses",
            "Cours",
            [
                {"title": c.title, "detail": f"{c.school_class.name} · {c.subject.name}", "href": f"/cours/{c.id}"}
                for c in courses
            ],
        )

        content = []
        resources = Resource.objects.filter(section__course__in=visible_courses(user)).select_related("section__course")
        if family:
            resources = resources.filter(is_visible=True, section__is_visible=True)
        for r in resources.filter(_match(["title"], words))[:LIMIT]:
            course = r.section.course
            href = f"/cours/{course.id}/page/{r.id}" if r.kind == Resource.Kind.PAGE else f"/cours/{course.id}"
            content.append({"title": r.title, "detail": f"{r.get_kind_display()} · {course.title}", "href": href})
        for a in visible_assignments(user).filter(_match(["title"], words))[:LIMIT]:
            course = a.section.course
            content.append(
                {"title": a.title, "detail": f"Devoir · {course.title}", "href": f"/cours/{course.id}/devoir/{a.id}"}
            )
        for qz in visible_quizzes(user).filter(_match(["title"], words))[:LIMIT]:
            course = qz.section.course
            content.append(
                {"title": qz.title, "detail": f"Quiz · {course.title}", "href": f"/cours/{course.id}/quiz/{qz.id}"}
            )
        add("content", "Contenus de cours", content[: LIMIT * 2])

        announcements = (
            visible_announcements(user).filter(_match(["title", "body"], words)).order_by("-created_at")[:LIMIT]
        )
        add(
            "announcements",
            "Annonces",
            [
                {"title": a.title, "detail": a.created_at.strftime("%d/%m/%Y"), "href": "/annonces"}
                for a in announcements
            ],
        )

        if has_role(user, Role.ADMIN, Role.DIRECTION):
            accounts = User.objects.filter(_match(["username", "first_name", "last_name", "email"], words))
            if not has_role(user, Role.ADMIN):
                accounts = accounts.exclude(role=Role.ADMIN).exclude(is_superuser=True)
            add(
                "accounts",
                "Comptes",
                [
                    {
                        "title": u.get_full_name() or u.username,
                        "detail": f"{u.get_role_display()} · {u.username}",
                        "href": f"/administration/comptes?q={u.username}",
                    }
                    for u in accounts[:LIMIT]
                ],
            )
        return Response({"q": q, "groups": groups})
