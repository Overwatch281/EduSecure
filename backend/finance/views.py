import logging

from django.conf import settings
from django.db.models import Count, DecimalField, F, Sum
from django.db.models.functions import Coalesce
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import mixins, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle
from rest_framework.views import APIView

from accounts.models import Role
from accounts.permissions import StaffWriteOthersRead, has_role
from audit.models import AuditAction
from audit.services import AuditedModelViewSetMixin, log_action
from school.views import visible_students

from .models import Fee, Invoice, Payment
from .providers import PROVIDERS, current_provider
from .serializers import FeeSerializer, InvoiceSerializer, PaymentSerializer
from .services import ZERO, amount_str, generate_invoices, mark_failed, mark_succeeded, with_totals

logger = logging.getLogger(__name__)


class PaymentThrottle(UserRateThrottle):
    rate = "20/min"


def is_staff(user):
    return has_role(user, Role.ADMIN, Role.DIRECTION)


class FeeViewSet(AuditedModelViewSetMixin, viewsets.ModelViewSet):
    """Frais de scolarité : gérés par l'administration. Créer un frais crée les factures des élèves concernés."""

    serializer_class = FeeSerializer
    permission_classes = [StaffWriteOthersRead]

    def get_queryset(self):
        if not is_staff(self.request.user):
            return Fee.objects.none()
        money = DecimalField(max_digits=14, decimal_places=2)
        return (
            Fee.objects.select_related("school_year", "school_class")
            .annotate(
                invoice_count=Count("invoices", distinct=True),
                expected=Coalesce(Sum("invoices__amount"), ZERO, output_field=money),
            )
            .order_by("due_date", "label")
        )

    def list(self, request, *args, **kwargs):
        response = super().list(request, *args, **kwargs)
        # Montant encaissé par frais (requête à part pour ne pas multiplier les sommes).
        collected = dict(
            Payment.objects.filter(status=Payment.Status.SUCCEEDED)
            .values_list("invoice__fee")
            .annotate(s=Sum("amount"))
            .values_list("invoice__fee", "s")
        )
        for item in response.data["results"]:
            item["collected"] = str(collected.get(item["id"], 0))
        return response

    def perform_create(self, serializer):
        fee = serializer.save(created_by=self.request.user)
        count = generate_invoices(fee)
        log_action(self.request, AuditAction.CREATE, target=fee, details={"factures": count})

    def perform_update(self, serializer):
        super().perform_update(serializer)
        fee = serializer.instance
        # Le montant change avant tout paiement : on met les factures à jour.
        fee.invoices.exclude(amount=fee.amount).update(amount=fee.amount)

    def perform_destroy(self, instance):
        if Payment.objects.filter(invoice__fee=instance).exclude(status=Payment.Status.FAILED).exists():
            raise ValidationError({"detail": "Des paiements existent pour ce frais : il ne peut plus être supprimé."})
        super().perform_destroy(instance)

    @action(detail=True, methods=["post"])
    def generate(self, request, pk=None):
        fee = self.get_object()
        count = generate_invoices(fee)
        log_action(request, AuditAction.CREATE, target=fee, details={"factures": count})
        return Response({"created": count})


class InvoiceViewSet(viewsets.ReadOnlyModelViewSet):
    """Factures : l'administration voit tout, une famille seulement celles de ses enfants."""

    serializer_class = InvoiceSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        user = self.request.user
        qs = with_totals(Invoice.objects.select_related("fee", "student__school_class")).prefetch_related("payments")
        if not is_staff(user):
            if user.role not in (Role.PARENT, Role.STUDENT):
                return qs.none()
            qs = qs.filter(student__in=visible_students(user))
        params = self.request.query_params
        if (student := params.get("student", "")).isdigit():
            qs = qs.filter(student_id=student)
        if (fee := params.get("fee", "")).isdigit():
            qs = qs.filter(fee_id=fee)
        if (cls := params.get("school_class", "")).isdigit():
            qs = qs.filter(student__school_class_id=cls)
        if params.get("unpaid") == "true":
            qs = qs.filter(paid_sum__lt=F("amount"))
        return qs.order_by("fee__due_date", "student__last_name", "student__first_name")

    @action(detail=False, methods=["get"])
    def summary(self, request):
        qs = self.get_queryset()
        expected = qs.aggregate(s=Sum("amount"))["s"] or 0
        collected = (
            Payment.objects.filter(invoice__in=qs.values("id"), status=Payment.Status.SUCCEEDED).aggregate(
                s=Sum("amount")
            )["s"]
            or 0
        )
        provider = current_provider()
        return Response(
            {
                "expected": amount_str(expected),
                "collected": amount_str(collected),
                "outstanding": amount_str(max(expected - collected, 0)),
                "unpaid_count": qs.filter(paid_sum__lt=F("amount")).count(),
                "currency": settings.PAYMENT_CURRENCY,
                "online": {"enabled": provider is not None, "label": provider.label if provider else ""},
            }
        )

    @action(detail=True, methods=["post"], url_path="pay-online", throttle_classes=[PaymentThrottle])
    def pay_online(self, request, pk=None):
        """Démarre un paiement en ligne et renvoie l'adresse de la page de paiement du prestataire."""
        invoice = self.get_object()
        provider = current_provider()
        if provider is None:
            raise ValidationError({"detail": "Le paiement en ligne n'est pas encore disponible."})
        balance = invoice.amount - invoice.paid_sum
        if balance <= 0:
            raise ValidationError({"detail": "Cette facture est déjà réglée."})
        amount = balance
        if raw := request.data.get("amount"):
            try:
                amount = min(type(balance)(str(raw)), balance)
            except Exception as exc:
                raise ValidationError({"amount": "Montant invalide."}) from exc
            if amount < 1:
                raise ValidationError({"amount": "Montant invalide."})
        payment = Payment.objects.create(
            invoice=invoice,
            amount=amount,
            method=Payment.Method.ONLINE,
            provider=provider.name,
            created_by=request.user,
        )
        return_url = f"{settings.FRONTEND_URL}/paiements/retour/{payment.reference}"
        try:
            url = provider.start(payment, return_url)
        except Exception:
            logger.exception("Démarrage du paiement %s impossible", payment.reference)
            mark_failed(payment)
            raise ValidationError({"detail": "Le service de paiement ne répond pas. Réessayez plus tard."}) from None
        log_action(request, AuditAction.CREATE, target=payment, details={"paiement en ligne": str(amount)})
        return Response({"redirect_url": url, "reference": str(payment.reference)})


class PaymentViewSet(mixins.CreateModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """Paiement au guichet (administration) et reçus."""

    serializer_class = PaymentSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        qs = Payment.objects.select_related("invoice__fee", "invoice__student__school_class", "created_by")
        user = self.request.user
        if is_staff(user):
            return qs
        if user.role not in (Role.PARENT, Role.STUDENT):
            return qs.none()  # les enseignants ne voient pas les paiements, comme les factures
        return qs.filter(invoice__student__in=visible_students(user))

    def perform_create(self, serializer):
        if not is_staff(self.request.user):
            raise PermissionDenied("Réservé à l'administration et à la direction.")
        payment = serializer.save(created_by=self.request.user)
        payment = mark_succeeded(payment)
        log_action(self.request, AuditAction.CREATE, target=payment, details={"paiement": str(payment.amount)})
        serializer.instance = payment

    @action(detail=True, methods=["get"])
    def receipt(self, request, pk=None):
        payment = self.get_object()
        if payment.receipt_number is None:
            raise NotFound("Pas de reçu pour ce paiement.")
        invoice = payment.invoice
        student = invoice.student
        return Response(
            {
                **PaymentSerializer(payment).data,
                "label": invoice.fee.label,
                "student_name": f"{student.first_name} {student.last_name.upper()}",
                "registration_number": student.registration_number,
                "class_name": student.school_class.name if student.school_class_id else "",
                "invoice_amount": amount_str(invoice.amount),
                # Reçus émis avant l'enregistrement du reste à payer : on ne l'affiche pas plutôt que de le recalculer.
                "balance": amount_str(payment.balance_after) if payment.balance_after is not None else None,
                "received_by": _name(payment.created_by) if payment.method != Payment.Method.ONLINE else "",
                "provider_reference": payment.provider_reference,
                "reference": str(payment.reference),
                "cancelled_at": payment.cancelled_at,
                "cancelled_by": _name(payment.cancelled_by),
                "currency": settings.PAYMENT_CURRENCY,
                "school": {"name": settings.SCHOOL_NAME, "address": settings.SCHOOL_ADDRESS},
            }
        )

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        """Annule un paiement saisi par erreur au guichet (le reçu reste numéroté, marqué annulé)."""
        if not is_staff(request.user):
            raise PermissionDenied("Réservé à l'administration et à la direction.")
        payment = self.get_object()
        if payment.method == Payment.Method.ONLINE:
            raise ValidationError({"detail": "Un paiement en ligne se rembourse chez le prestataire."})
        if payment.status != Payment.Status.SUCCEEDED:
            raise ValidationError({"detail": "Ce paiement n'est pas validé."})
        payment.status = Payment.Status.CANCELLED
        payment.cancelled_at = timezone.now()
        payment.cancelled_by = request.user
        payment.save(update_fields=["status", "cancelled_at", "cancelled_by"])
        log_action(request, AuditAction.DEACTIVATE, target=payment, details={"paiement annulé": str(payment.amount)})
        return Response(PaymentSerializer(payment).data)


def _name(user):
    return (user.get_full_name() or user.username) if user else ""


class PaymentStatusView(APIView):
    """Page de retour après paiement : état du paiement, revérifié auprès du prestataire s'il est en attente."""

    permission_classes = [IsAuthenticated]

    def get(self, request, reference):
        payment = get_object_or_404(PaymentViewSet(request=request).get_queryset(), reference=reference)
        if payment.status == Payment.Status.PENDING and (provider := PROVIDERS.get(payment.provider)):
            result = provider.check(payment)
            if result == Payment.Status.SUCCEEDED:
                payment = mark_succeeded(payment)
            elif result == Payment.Status.FAILED:
                payment = mark_failed(payment)
        return Response({**PaymentSerializer(payment).data, "label": payment.invoice.fee.label})


class TestPaymentView(APIView):
    """Prestataire « test » : la famille choisit le résultat. Refusé dès qu'un vrai prestataire est configuré."""

    permission_classes = [IsAuthenticated]

    def post(self, request, reference):
        provider = current_provider()
        if provider is None or provider.name != "test":
            raise NotFound()
        payment = get_object_or_404(
            PaymentViewSet(request=request).get_queryset(), reference=reference, provider="test"
        )
        if payment.status != Payment.Status.PENDING:
            raise ValidationError({"detail": "Ce paiement est déjà terminé."})
        if request.data.get("outcome") == "success":
            payment = mark_succeeded(payment)
        else:
            payment = mark_failed(payment)
        log_action(request, AuditAction.UPDATE, target=payment, details={"paiement test": payment.status})
        return Response(PaymentSerializer(payment).data)


class WebhookView(APIView):
    """Notification serveur à serveur d'un prestataire. On ne la croit jamais sur parole : on revérifie."""

    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request, provider):
        handler = PROVIDERS.get(provider)
        if handler is None or handler.name == "test":
            raise NotFound()
        reference = handler.reference_from_webhook(request)
        payment = Payment.objects.filter(reference=reference, provider=handler.name).first() if reference else None
        if payment and payment.status == Payment.Status.PENDING:
            result = handler.check(payment)
            if result == Payment.Status.SUCCEEDED:
                mark_succeeded(payment)
            elif result == Payment.Status.FAILED:
                mark_failed(payment)
        return Response({"ok": True})
