import io
import shutil
import tempfile

from django.test import override_settings
from PIL import Image
from rest_framework.test import APITestCase

from audit.models import AuditLog

from .models import Role, User

MEDIA = tempfile.mkdtemp()


def image(fmt="PNG", size=(800, 600)):
    out = io.BytesIO()
    img = Image.new("RGB", size, (30, 90, 200))
    exif = Image.Exif()
    exif[0x010F] = "Appareil secret"  # Make
    img.save(out, fmt, **({"exif": exif} if fmt == "JPEG" else {}))
    out.seek(0)
    out.name = f"photo.{fmt.lower()}"
    return out


@override_settings(MEDIA_ROOT=MEDIA)
class ProfileTests(APITestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    def setUp(self):
        self.user = User.objects.create_user("alice", password="x", role=Role.STUDENT, email="a@ex.org")
        self.other = User.objects.create_user("bob", password="x", role=Role.PARENT, email="b@ex.org")
        self.client.force_authenticate(self.user)

    def test_edit_contact_but_not_name(self):
        r = self.client.patch("/api/auth/me/", {"phone": "+225 07 00 00 00", "first_name": "Pirate"}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        self.user.refresh_from_db()
        self.assertEqual(self.user.phone, "+225 07 00 00 00")
        self.assertEqual(self.user.first_name, "")
        self.assertEqual(self.client.patch("/api/auth/me/", {"phone": "<script>"}, format="json").status_code, 400)
        r = self.client.patch("/api/auth/me/", {"email": "B@EX.org"}, format="json")
        self.assertEqual(r.status_code, 400)  # déjà utilisée
        self.assertEqual(self.client.put("/api/auth/me/", {}, format="json").status_code, 405)
        self.assertTrue(AuditLog.objects.filter(details__profil=["téléphone"]).exists())

    def test_avatar_is_reencoded(self):
        self.assertFalse(self.client.get("/api/auth/me/").data["has_avatar"])
        self.assertEqual(self.client.get("/api/auth/me/avatar/").status_code, 404)
        r = self.client.put("/api/auth/me/avatar/", {"avatar": image("JPEG")}, format="multipart")
        self.assertEqual(r.status_code, 200, r.content)
        self.user.refresh_from_db()
        self.assertTrue(self.user.avatar.name.startswith("avatars/"))
        self.assertNotIn("alice", self.user.avatar.name)
        r = self.client.get("/api/auth/me/avatar/")
        self.assertEqual(r["Content-Type"], "image/jpeg")
        data = b"".join(r.streaming_content)
        with Image.open(io.BytesIO(data)) as img:
            self.assertEqual(img.size, (256, 256))
            self.assertNotIn(0x010F, img.getexif())
        first = self.user.avatar.name
        version = self.client.get("/api/auth/me/").data["avatar_version"]
        self.assertTrue(version)
        self.client.put("/api/auth/me/avatar/", {"avatar": image("PNG")}, format="multipart")
        self.user.refresh_from_db()
        self.assertNotEqual(self.client.get("/api/auth/me/").data["avatar_version"], version)
        self.assertFalse(self.user.avatar.storage.exists(first))  # l'ancienne photo est supprimée
        self.assertEqual(self.client.delete("/api/auth/me/avatar/").status_code, 204)
        self.user.refresh_from_db()
        self.assertFalse(self.user.avatar)

    def test_avatar_rejects_non_images(self):
        fake = io.BytesIO(b"MZ\x90\x00 programme")
        fake.name = "photo.png"
        r = self.client.put("/api/auth/me/avatar/", {"avatar": fake}, format="multipart")
        self.assertEqual(r.status_code, 400)
        gif = io.BytesIO()
        Image.new("RGB", (10, 10)).save(gif, "GIF")
        gif.seek(0)
        gif.name = "a.gif"
        self.assertEqual(self.client.put("/api/auth/me/avatar/", {"avatar": gif}, format="multipart").status_code, 400)
