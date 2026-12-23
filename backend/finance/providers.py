"""Prestataires de paiement en ligne.

Chaque prestataire crée une page de paiement chez lui (`start`) et confirme le résultat par un appel serveur
à serveur (`webhook`) que l'on revérifie toujours auprès de lui avant de valider un paiement. Le prestataire
« test » simule tout cela dans l'application, pour le développement et les démonstrations uniquement.
"""

from django.conf import settings


class PaymentProvider:
    name = ""
    label = ""

    def start(self, payment, return_url: str) -> str:
        """Prépare la transaction et renvoie l'adresse où envoyer la famille pour payer."""
        raise NotImplementedError

    def check(self, payment) -> str | None:
        """Demande au prestataire l'état réel de la transaction : SUCCEEDED, FAILED, ou None si inconnu."""
        raise NotImplementedError

    def reference_from_webhook(self, request) -> str | None:
        """Notre référence de paiement, lue dans la notification envoyée par le prestataire."""
        raise NotImplementedError


class TestProvider(PaymentProvider):
    name = "test"
    label = "Paiement simulé (test)"

    def start(self, payment, return_url: str) -> str:
        return f"{settings.FRONTEND_URL}/paiements/test/{payment.reference}"

    def check(self, payment) -> str | None:
        return None


PROVIDERS = {p.name: p for p in (TestProvider(),)}


def current_provider() -> PaymentProvider | None:
    """Le prestataire configuré (PAYMENT_PROVIDER), ou None si le paiement en ligne est désactivé."""
    name = settings.PAYMENT_PROVIDER
    if name == "test" and not settings.DEBUG and not settings.PAYMENT_ALLOW_TEST:
        return None
    return PROVIDERS.get(name)
