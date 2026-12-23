from datetime import date, timedelta
from decimal import Decimal

from django.test import override_settings
from rest_framework.test import APITestCase

from accounts.models import Role, User
from finance.models import Payment
from school.models import SchoolClass, SchoolYear, Student


class FinanceTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.year = SchoolYear.objects.create(
            label="2026-2027", start_date=date(2026, 9, 1), end_date=date(2027, 7, 1), is_current=True
        )
        cls.a = SchoolClass.objects.create(name="6e A", level="6e", school_year=cls.year)
        cls.b = SchoolClass.objects.create(name="6e B", level="6e", school_year=cls.year)
        cls.direction = User.objects.create_user("d", password="x", role=Role.DIRECTION)
        cls.parent = User.objects.create_user("p", password="x", role=Role.PARENT)
        cls.other = User.objects.create_user("o", password="x", role=Role.PARENT)
        cls.teacher = User.objects.create_user("t", password="x", role=Role.TEACHER)

        def student(n, cls_):
            return Student.objects.create(
                registration_number=n,
                first_name=n,
                last_name="X",
                birth_date=date(2014, 1, 1),
                sex="F",
                school_class=cls_,
            )

        cls.s1, cls.s2, cls.s3 = student("S1", cls.a), student("S2", cls.a), student("S3", cls.b)
        cls.s1.parents.add(cls.parent)

    def create_fee(self, **extra):
        self.client.force_authenticate(self.direction)
        data = {"label": "Scolarité T1", "amount": "50000", "school_year": self.year.id, "due_date": "2027-01-15"}
        r = self.client.post("/api/fees/", {**data, **extra})
        self.assertEqual(r.status_code, 201, r.content)
        return r.data

    def test_fee_creates_invoices_and_counter_payment(self):
        fee = self.create_fee(school_class=self.a.id)
        invoices = self.client.get("/api/invoices/", {"fee": fee["id"]}).data["results"]
        self.assertEqual(len(invoices), 2)
        inv = next(i for i in invoices if i["student"] == self.s1.id)
        r = self.client.post("/api/payments/", {"invoice": inv["id"], "amount": "20000", "method": "CASH"})
        self.assertEqual((r.status_code, r.data["status"], r.data["receipt_number"]), (201, "SUCCEEDED", 1))
        too_much = self.client.post("/api/payments/", {"invoice": inv["id"], "amount": "40000", "method": "CASH"})
        self.assertEqual(too_much.status_code, 400)
        self.assertEqual(self.client.get(f"/api/invoices/{inv['id']}/").data["balance"], "30000.00")
        r2 = self.client.post("/api/payments/", {"invoice": inv["id"], "amount": "30000", "method": "BANK"})
        self.assertEqual(r2.data["receipt_number"], 2)
        self.assertEqual(self.client.get(f"/api/invoices/{inv['id']}/").data["status"], "PAID")
        unpaid = self.client.get("/api/invoices/", {"unpaid": "true"}).data["results"]
        self.assertEqual([i["student"] for i in unpaid], [self.s2.id])
        summary = self.client.get("/api/invoices/summary/").data
        self.assertEqual((summary["expected"], summary["collected"]), ("100000.00", "50000.00"))
        # Le parent reçoit une notification et voit son reçu.
        self.client.force_authenticate(self.parent)
        self.assertEqual(self.client.get(f"/api/payments/{r.data['id']}/receipt/").status_code, 200)
        # Annulation d'une saisie par erreur.
        self.client.force_authenticate(self.direction)
        self.assertEqual(self.client.post(f"/api/payments/{r2.data['id']}/cancel/").status_code, 200)
        self.assertEqual(self.client.get(f"/api/invoices/{inv['id']}/").data["status"], "PARTIAL")
        self.assertEqual(self.client.delete(f"/api/fees/{fee['id']}/").status_code, 400)

    @override_settings(PAYMENT_PROVIDER="test", PAYMENT_ALLOW_TEST=True)
    def test_family_sees_only_own_and_pays_online_in_test_mode(self):
        self.create_fee()  # toute l'année : 3 factures
        self.client.force_authenticate(self.parent)
        mine = self.client.get("/api/invoices/").data["results"]
        self.assertEqual([i["student"] for i in mine], [self.s1.id])
        self.assertEqual(
            self.client.post("/api/payments/", {"invoice": mine[0]["id"], "amount": "1", "method": "CASH"}).status_code,
            403,
        )
        r = self.client.post(f"/api/invoices/{mine[0]['id']}/pay-online/", {"amount": "10000"})
        self.assertEqual(r.status_code, 200, r.content)
        self.assertIn("/paiements/test/", r.data["redirect_url"])
        ref = r.data["reference"]
        self.client.force_authenticate(self.other)
        self.assertEqual(self.client.post(f"/api/payment-test/{ref}/", {"outcome": "success"}).status_code, 404)
        self.client.force_authenticate(self.parent)
        done = self.client.post(f"/api/payment-test/{ref}/", {"outcome": "success"})
        self.assertEqual((done.data["status"], done.data["amount"]), ("SUCCEEDED", "10000.00"))
        self.assertEqual(self.client.post(f"/api/payment-test/{ref}/", {"outcome": "success"}).status_code, 400)
        self.assertEqual(self.client.get(f"/api/payment-status/{ref}/").data["status"], "SUCCEEDED")
        self.assertEqual(self.client.get(f"/api/invoices/{mine[0]['id']}/").data["balance"], "40000.00")
        # Échec simulé : aucun montant encaissé.
        r = self.client.post(f"/api/invoices/{mine[0]['id']}/pay-online/")
        self.client.post(f"/api/payment-test/{r.data['reference']}/", {"outcome": "failure"})
        self.assertEqual(Payment.objects.filter(status=Payment.Status.FAILED).count(), 1)
        self.client.force_authenticate(self.teacher)
        self.assertEqual(self.client.get("/api/invoices/").data["results"], [])
        self.assertEqual(self.client.get("/api/fees/").data["results"], [])

    def test_online_disabled_without_provider(self):
        fee = self.create_fee(school_class=self.a.id)
        inv = self.client.get("/api/invoices/", {"fee": fee["id"]}).data["results"][0]
        with self.settings(PAYMENT_PROVIDER=""):
            self.assertEqual(self.client.post(f"/api/invoices/{inv['id']}/pay-online/").status_code, 400)
            self.assertFalse(self.client.get("/api/invoices/summary/").data["online"]["enabled"])
        with self.settings(PAYMENT_PROVIDER="test", DEBUG=False, PAYMENT_ALLOW_TEST=False):
            self.assertEqual(self.client.post(f"/api/invoices/{inv['id']}/pay-online/").status_code, 400)

    def test_new_students_and_validation(self):
        fee = self.create_fee(school_class=self.a.id)
        Student.objects.create(
            registration_number="S4",
            first_name="S4",
            last_name="X",
            birth_date=date(2014, 1, 1),
            sex="M",
            school_class=self.a,
        )
        self.assertEqual(self.client.post(f"/api/fees/{fee['id']}/generate/").data["created"], 1)
        other_year = SchoolYear.objects.create(
            label="2027-2028", start_date=date(2027, 9, 1), end_date=date(2028, 7, 1)
        )
        bad = self.client.post(
            "/api/fees/",
            {
                "label": "X",
                "amount": "10",
                "school_year": other_year.id,
                "school_class": self.a.id,
                "due_date": str(date.today() + timedelta(days=3)),
            },
        )
        self.assertEqual(bad.status_code, 400)
        self.assertEqual(Decimal(self.client.get("/api/fees/").data["results"][0]["expected"]), Decimal("150000"))

    def test_receipt_frozen_and_hidden_from_teachers(self):
        fee = self.create_fee(school_class=self.a.id)
        inv = next(
            i
            for i in self.client.get("/api/invoices/", {"fee": fee["id"]}).data["results"]
            if i["student"] == self.s1.id
        )
        p1 = self.client.post("/api/payments/", {"invoice": inv["id"], "amount": "20000", "method": "CASH"}).data
        p2 = self.client.post("/api/payments/", {"invoice": inv["id"], "amount": "10000", "method": "CASH"}).data
        self.assertEqual(self.client.post(f"/api/payments/{p1['id']}/cancel/").status_code, 200)
        r1 = self.client.get(f"/api/payments/{p1['id']}/receipt/").data
        self.assertEqual((r1["balance"], r1["status"], r1["cancelled_by"]), ("30000.00", "CANCELLED", "d"))
        self.assertEqual(r1["received_by"], "d")
        self.assertEqual(self.client.get(f"/api/payments/{p2['id']}/receipt/").data["balance"], "20000.00")
        self.client.force_authenticate(self.teacher)
        self.assertEqual(self.client.get(f"/api/payments/{p2['id']}/").status_code, 404)
        self.assertEqual(self.client.get(f"/api/payments/{p2['id']}/receipt/").status_code, 404)
        self.client.force_authenticate(self.parent)
        msg = self.parent.notifications.order_by("-id").first().body
        self.assertIn("10\u202f000 F CFA", msg)
