import uuid
from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q, Sum

from school.models import SchoolClass, SchoolYear, Student


class Fee(models.Model):
    """Un frais à payer (inscription, scolarité, cantine…), pour une classe ou pour toute l'année."""

    label = models.CharField("libellé", max_length=120)
    amount = models.DecimalField(
        "montant", max_digits=12, decimal_places=2, validators=[MinValueValidator(Decimal("1"))]
    )
    school_year = models.ForeignKey(SchoolYear, on_delete=models.PROTECT, related_name="fees")
    school_class = models.ForeignKey(
        SchoolClass, null=True, blank=True, on_delete=models.PROTECT, related_name="fees", verbose_name="classe"
    )
    due_date = models.DateField("échéance")
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        verbose_name = "frais"
        verbose_name_plural = "frais"
        ordering = ["due_date", "label"]

    def __str__(self) -> str:
        return f"{self.label} ({self.school_class or self.school_year})"


class Invoice(models.Model):
    """Ce que doit un élève pour un frais. Le solde se calcule à partir des paiements réussis."""

    fee = models.ForeignKey(Fee, on_delete=models.CASCADE, related_name="invoices")
    student = models.ForeignKey(Student, on_delete=models.PROTECT, related_name="invoices")
    amount = models.DecimalField("montant", max_digits=12, decimal_places=2)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "facture"
        ordering = ["fee__due_date", "id"]
        constraints = [models.UniqueConstraint(fields=["fee", "student"], name="une_facture_par_frais_et_eleve")]

    def __str__(self) -> str:
        return f"{self.fee.label} – {self.student}"

    @property
    def paid(self) -> Decimal:
        total = self.payments.filter(status=Payment.Status.SUCCEEDED).aggregate(s=Sum("amount"))["s"]
        return total or Decimal("0")

    @property
    def balance(self) -> Decimal:
        return max(self.amount - self.paid, Decimal("0"))


class Payment(models.Model):
    class Method(models.TextChoices):
        CASH = "CASH", "Espèces"
        BANK = "BANK", "Virement ou chèque"
        MOBILE_MONEY = "MOBILE_MONEY", "Mobile Money (au guichet)"
        ONLINE = "ONLINE", "Paiement en ligne"

    class Status(models.TextChoices):
        PENDING = "PENDING", "En attente"
        SUCCEEDED = "SUCCEEDED", "Payé"
        FAILED = "FAILED", "Échoué"
        CANCELLED = "CANCELLED", "Annulé"

    invoice = models.ForeignKey(Invoice, on_delete=models.PROTECT, related_name="payments")
    amount = models.DecimalField(
        "montant", max_digits=12, decimal_places=2, validators=[MinValueValidator(Decimal("1"))]
    )
    method = models.CharField("moyen", max_length=20, choices=Method.choices)
    status = models.CharField("état", max_length=12, choices=Status.choices, default=Status.PENDING)
    # Paiement en ligne : prestataire et identifiants de la transaction chez lui.
    provider = models.CharField(max_length=30, blank=True)
    provider_reference = models.CharField(max_length=120, blank=True)
    reference = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    note = models.CharField("remarque", max_length=200, blank=True)
    receipt_number = models.PositiveIntegerField("numéro de reçu", null=True, blank=True, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)
    paid_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    balance_after = models.DecimalField("reste après paiement", max_digits=12, decimal_places=2, null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)
    cancelled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        verbose_name = "paiement"
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["provider", "provider_reference"],
                condition=~Q(provider_reference=""),
                name="transaction_unique_par_prestataire",
            )
        ]

    def __str__(self) -> str:
        return f"{self.amount} – {self.invoice}"
