from rest_framework.test import APITestCase

from accounts.models import Role, User
from audit.models import AuditLog
from messaging.models import Conversation
from notifications.models import Notification

from . import test_assignments
from .models import Course, Discussion, Post


class Fixtures(APITestCase):
    setUpTestData = classmethod(test_assignments.AssignmentTests.setUpTestData.__func__)

    def as_(self, user):
        self.client.force_authenticate(user)
        return self.client


class ForumTests(Fixtures):
    def start(self, user=None, **extra):
        data = {"course": self.course.id, "title": "Question sur l'exercice 3", "body": "Je ne comprends pas.", **extra}
        return self.as_(user or self.eleve).post("/api/forum-discussions/", data, format="json")

    def test_student_starts_discussion_and_teacher_is_notified(self):
        r = self.start(is_pinned=True)
        self.assertEqual(r.status_code, 201, r.content)
        d = Discussion.objects.get()
        self.assertFalse(d.is_pinned)  # seuls les modérateurs épinglent
        self.assertEqual(d.posts.count(), 1)
        self.assertTrue(Notification.objects.filter(recipient=self.prof_user, title__startswith="Forum").exists())
        self.assertTrue(Notification.objects.filter(recipient=self.eleve2).exists())
        self.assertFalse(Notification.objects.filter(recipient=self.eleve).exists())
        self.assertFalse(Notification.objects.filter(recipient=self.eleve_b).exists())

    def test_empty_body_refused(self):
        self.assertEqual(self.start(body="  ").status_code, 400)

    def test_parent_reads_but_cannot_write(self):
        self.start()
        d = Discussion.objects.get()
        self.assertEqual(self.as_(self.parent).get(f"/api/forum-discussions/{d.id}/").status_code, 200)
        self.assertEqual(self.start(self.parent).status_code, 403)
        r = self.as_(self.parent).post("/api/forum-posts/", {"discussion": d.id, "body": "Bonjour"})
        self.assertEqual(r.status_code, 403)

    def test_other_class_cannot_see_or_post(self):
        self.start()
        d = Discussion.objects.get()
        self.assertEqual(self.as_(self.eleve_b).get(f"/api/forum-discussions/{d.id}/").status_code, 404)
        self.assertEqual(self.as_(self.eleve_b).get("/api/forum-discussions/").data["count"], 0)
        self.assertEqual(self.start(self.eleve_b).status_code, 403)
        r = self.as_(self.eleve_b).post("/api/forum-posts/", {"discussion": d.id, "body": "Coucou"})
        self.assertEqual(r.status_code, 403)

    def test_unpublished_course_hidden_from_students(self):
        Course.objects.filter(pk=self.course.pk).update(is_published=False)
        self.assertEqual(self.start().status_code, 403)

    def test_reply_notifies_participants_and_lock(self):
        self.start()
        d = Discussion.objects.get()
        Notification.objects.all().delete()
        r = self.as_(self.prof_user).post("/api/forum-posts/", {"discussion": d.id, "body": "Relis la leçon."})
        self.assertEqual(r.status_code, 201, r.content)
        self.assertTrue(
            Notification.objects.filter(recipient=self.eleve, title__startswith="Nouvelle réponse").exists()
        )
        self.assertFalse(Notification.objects.filter(recipient=self.prof_user).exists())
        # Fermeture par l'enseignant : les élèves ne répondent plus.
        r = self.as_(self.prof_user).patch(f"/api/forum-discussions/{d.id}/", {"is_locked": True}, format="json")
        self.assertEqual(r.status_code, 200)
        r = self.as_(self.eleve2).post("/api/forum-posts/", {"discussion": d.id, "body": "Moi aussi"})
        self.assertEqual(r.status_code, 400)
        # L'enseignant peut encore corriger sa réponse dans une discussion fermée.
        post_id = Post.objects.filter(author=self.prof_user).latest("id").id
        r = self.as_(self.prof_user).patch(f"/api/forum-posts/{post_id}/", {"body": "Relis la leçon 2."}, format="json")
        self.assertEqual(r.status_code, 200)
        detail = self.as_(self.eleve2).get(f"/api/forum-discussions/{d.id}/").data
        self.assertFalse(detail["can_reply"])
        self.assertEqual(detail["reply_count"], 1)

    def test_student_cannot_moderate(self):
        self.start()
        d = Discussion.objects.get()
        r = self.as_(self.eleve).patch(f"/api/forum-discussions/{d.id}/", {"is_pinned": True}, format="json")
        self.assertEqual(r.status_code, 403)
        self.assertEqual(self.as_(self.eleve).delete(f"/api/forum-discussions/{d.id}/").status_code, 403)

    def test_edit_and_delete_rules(self):
        self.start()
        d = Discussion.objects.get()
        first = d.posts.get()
        reply = self.as_(self.eleve2).post("/api/forum-posts/", {"discussion": d.id, "body": "Réponse"}).data
        # Seul l'auteur modifie son message.
        self.assertEqual(
            self.as_(self.eleve).patch(f"/api/forum-posts/{reply['id']}/", {"body": "X"}, format="json").status_code,
            403,
        )
        r = self.as_(self.eleve2).patch(f"/api/forum-posts/{reply['id']}/", {"body": "Corrigé"}, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertIsNotNone(Post.objects.get(pk=reply["id"]).edited_at)
        # Le premier message ne se supprime pas ; l'enseignant supprime une réponse.
        self.assertEqual(self.as_(self.prof_user).delete(f"/api/forum-posts/{first.id}/").status_code, 400)
        self.assertEqual(self.as_(self.prof_user).delete(f"/api/forum-posts/{reply['id']}/").status_code, 204)
        self.assertEqual(self.as_(self.prof_user).delete(f"/api/forum-discussions/{d.id}/").status_code, 204)
        self.assertFalse(Discussion.objects.exists())


class MessagingTests(Fixtures):
    def send(self, sender, recipients, body="Bonjour", subject="Rendez-vous"):
        data = {"subject": subject, "recipients": [u.id for u in recipients], "body": body}
        return self.as_(sender).post("/api/conversations/", data, format="json")

    def test_parent_writes_to_child_teacher_and_teacher_replies(self):
        r = self.send(self.parent, [self.prof_user], body="Pouvons-nous nous voir ?")
        self.assertEqual(r.status_code, 201, r.content)
        conv = Conversation.objects.get()
        self.assertEqual(self.as_(self.prof_user).get("/api/conversations/unread_count/").data["count"], 1)
        self.assertEqual(self.as_(self.parent).get("/api/conversations/unread_count/").data["count"], 0)
        detail = self.as_(self.prof_user).get(f"/api/conversations/{conv.id}/").data
        self.assertEqual(detail["messages"][0]["body"], "Pouvons-nous nous voir ?")
        self.assertEqual(self.as_(self.prof_user).get("/api/conversations/unread_count/").data["count"], 0)
        r = self.as_(self.prof_user).post(f"/api/conversations/{conv.id}/reply/", {"body": "Oui, jeudi."})
        self.assertEqual(r.status_code, 201)
        self.assertEqual(self.as_(self.parent).get("/api/conversations/unread_count/").data["count"], 1)
        inbox = self.as_(self.parent).get("/api/conversations/").data["results"]
        self.assertTrue(inbox[0]["unread"])
        self.assertEqual(inbox[0]["last_message"]["excerpt"], "Oui, jeudi.")

    def test_contact_rules(self):
        # Pas de messages entre élèves, ni vers l'enseignant d'une autre classe.
        self.assertEqual(self.send(self.eleve, [self.eleve2]).status_code, 400)
        other = User.objects.create_user("autreprof", password="x", role=Role.TEACHER)
        self.assertEqual(self.send(self.eleve, [other]).status_code, 400)
        self.assertEqual(self.send(self.eleve, [self.prof_user]).status_code, 201)
        # Un enseignant écrit aux élèves et aux parents de ses classes, pas aux autres.
        self.assertEqual(self.send(self.prof_user, [self.parent, self.eleve2]).status_code, 201)
        self.assertEqual(self.send(self.prof_user, [self.eleve_b]).status_code, 400)
        # La direction écrit à tout le monde.
        self.assertEqual(self.send(self.direction, [self.eleve_b, self.parent]).status_code, 201)

    def test_contacts_search(self):
        r = self.as_(self.parent).get("/api/conversations/contacts/", {"q": "prof"})
        self.assertEqual([c["id"] for c in r.data], [self.prof_user.id, self.prof2_user.id])
        r = self.as_(self.prof_user).get("/api/conversations/contacts/", {"q": "S1"})  # prénom de l'enfant
        self.assertIn(self.parent.id, [c["id"] for c in r.data])
        r = self.as_(self.prof_user).get("/api/conversations/contacts/", {"ids": f"{self.eleve_b.id},{self.eleve.id}"})
        self.assertEqual([c["id"] for c in r.data], [self.eleve.id])

    def test_privacy_and_archive(self):
        self.send(self.parent, [self.prof_user])
        conv = Conversation.objects.get()
        # Même la direction ne lit pas une conversation dont elle ne fait pas partie.
        self.assertEqual(self.as_(self.direction).get(f"/api/conversations/{conv.id}/").status_code, 404)
        r = self.as_(self.direction).post(f"/api/conversations/{conv.id}/reply/", {"body": "Intrus"})
        self.assertEqual(r.status_code, 404)
        log = AuditLog.objects.get(target_type="messaging.Conversation")
        self.assertNotIn("Bonjour", str(log.details))
        # Archivage, puis retour dans la boîte à la réponse suivante.
        self.as_(self.prof_user).post(f"/api/conversations/{conv.id}/archive/", {"archived": True})
        self.assertEqual(self.as_(self.prof_user).get("/api/conversations/").data["count"], 0)
        self.assertEqual(self.as_(self.prof_user).get("/api/conversations/", {"archived": "1"}).data["count"], 1)
        self.as_(self.parent).post(f"/api/conversations/{conv.id}/reply/", {"body": "Relance"})
        self.assertEqual(self.as_(self.prof_user).get("/api/conversations/").data["count"], 1)

    def test_empty_reply_refused(self):
        self.send(self.parent, [self.prof_user])
        conv = Conversation.objects.get()
        r = self.as_(self.parent).post(f"/api/conversations/{conv.id}/reply/", {"body": " "})
        self.assertEqual(r.status_code, 400)
