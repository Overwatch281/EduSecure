from datetime import date
from decimal import Decimal

from rest_framework import serializers

from .models import Fee, Invoice, Payment
from .services import amount_str, money_label


class FeeSerializer(serializers.ModelSerializer):
    class_name = serializers.CharField(source="school_class.name", read_only=True, default=None)
    school_year_label = serializers.CharField(source="school_year.label", read_only=True)
    invoice_count = serializers.IntegerField(read_only=True, default=0)
    collected = serializers.DecimalField(max_digits=14, decimal_places=2, read_only=True, default=Decimal("0"))
    expected = serializers.DecimalField(max_digits=14, decimal_places=2, read_only=True, default=Decimal("0"))

    class Meta:
        model = Fee
        fields = [
            "id",
            "label",
            "amount",
            "school_year",
            "school_year_label",
            "school_class",
            "class_name",
            "due_date",
            "invoice_count",
            "collected",
            "expected",
        ]

    def validate(self, attrs):
        cls = attrs.get("school_class", getattr(self.instance, "school_class", None))
        year = attrs.get("school_year", getattr(self.instance, "school_year", None))
        if cls and year and cls.school_year_id != year.id:
            raise serializers.ValidationError({"school_class": "Cette classe n'appartient pas à l'année choisie."})
        if self.instance and "amount" in attrs and attrs["amount"] != self.instance.amount:
            if self.instance.invoices.filter(payments__status=Payment.Status.SUCCEEDED).exists():
                raise serializers.ValidationError({"amount": "Des paiements ont déjà été reçus pour ce frais."})
        return attrs


class PaymentSerializer(serializers.ModelSerializer):
    method_label = serializers.CharField(source="get_method_display", read_only=True)
    status_label = serializers.CharField(source="get_status_display", read_only=True)

    class Meta:
        model = Payment
        fields = [
            "id",
            "invoice",
            "amount",
            "method",
            "method_label",
            "status",
            "status_label",
            "provider",
            "note",
            "receipt_number",
            "created_at",
            "paid_at",
        ]
        read_only_fields = ["status", "provider", "receipt_number", "created_at", "paid_at"]

    def validate_method(self, value):
        if value == Payment.Method.ONLINE:
            raise serializers.ValidationError("Un paiement en ligne se fait depuis l'espace de la famille.")
        return value

    def validate(self, attrs):
        invoice = attrs["invoice"]
        if attrs["amount"] > invoice.balance:
            raise serializers.ValidationError({"amount": f"Le reste à payer est de {money_label(invoice.balance)}."})
        return attrs


class InvoiceSerializer(serializers.ModelSerializer):
    label = serializers.CharField(source="fee.label", read_only=True)
    due_date = serializers.DateField(source="fee.due_date", read_only=True)
    student_name = serializers.SerializerMethodField()
    class_name = serializers.CharField(source="student.school_class.name", read_only=True, default=None)
    registration_number = serializers.CharField(source="student.registration_number", read_only=True)
    paid = serializers.SerializerMethodField()
    balance = serializers.SerializerMethodField()
    status = serializers.SerializerMethodField()
    payments = serializers.SerializerMethodField()

    class Meta:
        model = Invoice
        fields = [
            "id",
            "fee",
            "label",
            "due_date",
            "student",
            "student_name",
            "registration_number",
            "class_name",
            "amount",
            "paid",
            "balance",
            "status",
            "payments",
        ]

    def get_student_name(self, obj):
        return f"{obj.student.last_name.upper()} {obj.student.first_name}"

    def _paid(self, obj):
        return getattr(obj, "paid_sum", None) if hasattr(obj, "paid_sum") else obj.paid

    def get_paid(self, obj):
        return amount_str(self._paid(obj))

    def get_balance(self, obj):
        return amount_str(max(obj.amount - self._paid(obj), Decimal("0")))

    def get_status(self, obj):
        paid = self._paid(obj)
        if paid >= obj.amount:
            return "PAID"
        if obj.fee.due_date < date.today():
            return "LATE"
        return "PARTIAL" if paid > 0 else "DUE"

    def get_payments(self, obj):
        items = [p for p in obj.payments.all() if p.status != Payment.Status.PENDING]
        return PaymentSerializer(items, many=True).data
