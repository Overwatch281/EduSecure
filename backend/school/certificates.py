"""Certificat de scolarité automatique.

Une famille (élève ou parent) ou l'administration l'obtient en un clic pour un élève inscrit dans une classe
de l'année en cours. Le même certificat est réutilisé tant qu'il reste valable (même année, même classe) ;
il porte un code unique et un QR code vérifiable publiquement, sans exposer de données personnelles.
"""

import segno
from django.conf import settings
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import Role
from accounts.permissions import has_role
from audit.models import AuditAction
from audit.services import log_action

from .models import SchoolCertificate
from .views import visible_students


def _payload(cert):
    url = f"{settings.FRONTEND_URL}/verifier/{cert.code}"
    return {
        "id": cert.id,
        "student_id": cert.student_id,
        "student_name": cert.student_name,
        "birth_date": cert.birth_date,
        "class_name": cert.class_name,
        "school_year": cert.school_year.label,
        "issued_at": cert.issued_at,
        "revoked": cert.revoked_at is not None,
        "code": str(cert.code),
        "verify_url": url,
        "qr_svg": segno.make(url, error="m").svg_data_uri(scale=3),
        "school": {
            "name": settings.SCHOOL_NAME,
            "address": settings.SCHOOL_ADDRESS,
            "city": settings.SCHOOL_CITY,
            "head_name": settings.SCHOOL_HEAD_NAME,
            "head_title": settings.SCHOOL_HEAD_TITLE,
        },
    }


class SchoolCertificateView(APIView):
    """GET : dernier certificat valable de l'élève (ou 404). POST : le délivre s'il n'existe pas encore."""

    permission_classes = [IsAuthenticated]

    def _student(self, request, student_id):
        # Les enseignants ne délivrent pas de certificat : réservé à l'administration et aux familles.
        if request.user.role == Role.TEACHER:
            raise PermissionDenied("Le certificat est délivré par l'administration ou la famille.")
        return get_object_or_404(visible_students(request.user), pk=student_id)

    def _current(self, student):
        cls = student.school_class
        if not student.is_active or not cls or not cls.school_year.is_current:
            return None, cls
        cert = (
            SchoolCertificate.objects.select_related("school_year")
            .filter(student=student, school_year=cls.school_year, class_name=cls.name, revoked_at__isnull=True)
            .first()
        )
        return cert, cls

    def get(self, request, student_id):
        student = self._student(request, student_id)
        cert, cls = self._current(student)
        if not cert:
            eligible = student.is_active and cls is not None and cls.school_year.is_current
            # Pas encore de certificat : on indique s'il peut être délivré, pour l'expliquer avant tout clic.
            return Response({"code": None, "eligible": eligible})
        return Response(_payload(cert))

    def post(self, request, student_id):
        student = self._student(request, student_id)
        cert, cls = self._current(student)
        if not student.is_active:
            raise ValidationError({"detail": "Cet élève n'est plus inscrit."})
        if not cls or not cls.school_year.is_current:
            raise ValidationError(
                {"detail": "L'élève n'est inscrit dans aucune classe de l'année en cours. Contactez l'administration."}
            )
        created = False
        if not cert:
            cert = SchoolCertificate.objects.create(
                student=student,
                school_year=cls.school_year,
                class_name=cls.name,
                student_name=f"{student.first_name} {student.last_name.upper()}",
                birth_date=student.birth_date,
                issued_by=request.user,
            )
            created = True
            log_action(request, AuditAction.CREATE, target=cert, details={"certificat": "scolarité"})
        return Response(_payload(cert), status=201 if created else 200)


class RevokeSchoolCertificateView(APIView):
    """L'administration annule un certificat (erreur, départ de l'élève) : il apparaît alors comme non valable."""

    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        if not has_role(request.user, Role.ADMIN, Role.DIRECTION):
            return Response({"detail": "Réservé à l'administration et à la direction."}, status=403)
        cert = get_object_or_404(SchoolCertificate, pk=pk, revoked_at__isnull=True)
        cert.revoked_at = timezone.now()
        cert.save(update_fields=["revoked_at"])
        log_action(request, AuditAction.DEACTIVATE, target=cert, details={"certificat": "scolarité annulé"})
        return Response({"ok": True})


def verify_school_certificate(code):
    """Informations minimales pour la page publique de vérification."""
    cert = SchoolCertificate.objects.select_related("school_year").filter(code=code).first()
    if not cert:
        return None
    first, _, last = cert.student_name.partition(" ")
    return {
        "valid": cert.revoked_at is None,
        "kind": "scolarite",
        "student": f"{first} {last[:1]}.",
        "school_year": cert.school_year.label,
        "class_name": cert.class_name,
        "issued_at": cert.issued_at.date(),
        "school_name": settings.SCHOOL_NAME,
    }
