from types import SimpleNamespace
from unittest import mock

from django.test import override_settings
from rest_framework.test import APITestCase

from accounts.models import Role, User

URL = "/api/assistant/"


def fake_response(text, stop_reason="end_turn"):
    return SimpleNamespace(stop_reason=stop_reason, content=[SimpleNamespace(type="text", text=text)])


class AssistantTests(APITestCase):
    def setUp(self):
        self.parent = User.objects.create_user("p1", password="x-Very-Long-Pass-1", role=Role.PARENT)
        self.client.force_authenticate(self.parent)

    @override_settings(ANTHROPIC_API_KEY="")
    def test_hidden_without_key(self):
        self.assertEqual(self.client.get(URL).data, {"enabled": False})
        self.assertEqual(self.client.post(URL, {"messages": [{"role": "user", "content": "Bonjour"}]}).status_code, 404)

    @override_settings(ANTHROPIC_API_KEY="test-key")
    def test_reply_and_context(self):
        with mock.patch("assistant.views.get_client") as client:
            client.return_value.beta.messages.create.return_value = fake_response("Allez dans Paiements (/paiements).")
            r = self.client.post(URL, {"messages": [{"role": "user", "content": "Comment payer ?"}]}, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data["reply"], "Allez dans Paiements (/paiements).")
        kwargs = client.return_value.beta.messages.create.call_args.kwargs
        self.assertIn("<donnees_utilisateur>", kwargs["system"][1]["text"])
        self.assertIn("cache_control", kwargs["system"][0])
        self.assertEqual(kwargs["messages"], [{"role": "user", "content": "Comment payer ?"}])

    @override_settings(ANTHROPIC_API_KEY="test-key")
    def test_validation(self):
        bad = [
            {"messages": []},
            {"messages": [{"role": "assistant", "content": "x"}]},
            {"messages": [{"role": "user", "content": "a"}, {"role": "user", "content": "b"}]},
            {"messages": [{"role": "user", "content": "x" * 2001}]},
            {"messages": [{"role": "system", "content": "x"}]},
        ]
        for body in bad:
            self.assertEqual(self.client.post(URL, body, format="json").status_code, 400, body)

    @override_settings(ANTHROPIC_API_KEY="test-key")
    def test_refusal_and_errors(self):
        import anthropic

        with mock.patch("assistant.views.get_client") as client:
            client.return_value.beta.messages.create.return_value = fake_response("", "refusal")
            r = self.client.post(URL, {"messages": [{"role": "user", "content": "x"}]}, format="json")
            self.assertIn("Je ne peux pas", r.data["reply"])
            client.return_value.beta.messages.create.side_effect = anthropic.APIConnectionError(request=mock.Mock())
            r = self.client.post(URL, {"messages": [{"role": "user", "content": "x"}]}, format="json")
            self.assertEqual(r.status_code, 503)
