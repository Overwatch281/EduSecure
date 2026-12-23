from decimal import Decimal

from django.conf import settings
from django.db import transaction
from django.db.models import DecimalField, Max, Q, Sum, Value
from django.db.models.functions import Coalesce
from django.utils import timezone

from accounts.models import Role
from notifications.services import notify
from school.models import Student

from .models import Fee, Invoice, Payment

CENT = Decimal("0.01")


def amount_str(value) -> str:
    """Montant pour l'API, toujours avec deux décimales (SQLite les perd dans les sommes)."""
    return str(Decimal(value or 0).quantize(CENT))


def money_label(value) -> str:
    """Montant lisible pour un message : « 75 000 F CFA »."""
    value = Decimal(value or 0)
    currency = settings.PAYMENT_CURRENCY
    if currency == "XOF" or value == value.to_integral_value():
        text = f"{value:,.0f}"
    else:
        text = f"{value:,.2f}".replace(".", "#")
    text = text.replace(",", "\u202f").replace("#", ",")
    return f"{text} {'F CFA' if currency == 'XOF' else currency}"


ZERO = Value(Decimal("0"), output_field=DecimalField(max_digits=12, decimal_places=2))


def with_totals(qs):
    """Ajoute à chaque facture le montant payé (paiements réussis) et le reste à payer."""
    return qs.annotate(
        paid_sum=Coalesce(Sum("payments__amount", filter=Q(payments__status=Payment.Status.SUCCEEDED)), ZERO)
    )


def generate_invoices(fee: Fee) -> int:
    """Crée la facture des élèves actifs concernés qui n'en ont pas encore (nouveaux inscrits compris)."""
    students = Student.objects.filter(is_active=True, school_class__school_year=fee.school_year)
    if fee.school_class_id:
        students = students.filter(school_class=fee.school_class)
    existing = set(fee.invoices.values_list("student_id", flat=True))
    new = [Invoice(fee=fee, student=s, amount=fee.amount) for s in students if s.id not in existing]
    Invoice.objects.bulk_create(new)
    return len(new)


def mark_succeeded(payment: Payment) -> Payment:
    """Valide un paiement et lui attribue le numéro de reçu suivant. Sans effet s'il est déjà validé."""
    with transaction.atomic():
        payment = Payment.objects.select_for_update().get(pk=payment.pk)
        if payment.status == Payment.Status.SUCCEEDED:
            return payment
        last = (
            Payment.objects.select_for_update()
            .filter(receipt_number__isnull=False)
            .aggregate(m=Max("receipt_number"))["m"]
        )
        payment.status = Payment.Status.SUCCEEDED
        payment.paid_at = timezone.now()
        payment.receipt_number = (last or 0) + 1
        # Le reçu garde le reste à payer du jour de l'émission, même si un autre paiement est annulé ensuite.
        invoice = Invoice.objects.select_for_update().get(pk=payment.invoice_id)
        payment.balance_after = max(invoice.amount - invoice.paid - payment.amount, Decimal("0"))
        payment.save(update_fields=["status", "paid_at", "receipt_number", "balance_after"])
    invoice = payment.invoice
    student = invoice.student
    families = list(student.parents.all()) + ([student.user] if student.user_id else [])
    notify(
        [u for u in families if u.role in (Role.PARENT, Role.STUDENT)],
        "Paiement reçu",
        f"{invoice.fee.label} – {student.first_name} : {money_label(payment.amount)} enregistré.",
        f"/paiements/recu/{payment.id}",
    )
    return payment


def mark_failed(payment: Payment) -> Payment:
    if payment.status == Payment.Status.PENDING:
        payment.status = Payment.Status.FAILED
        payment.save(update_fields=["status"])
    return payment
