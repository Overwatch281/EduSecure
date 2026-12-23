"""Import des élèves depuis un fichier CSV ou Excel (.xlsx).

Tout ou rien : si une seule ligne est invalide, aucune n'est enregistrée et chaque erreur est indiquée
avec son numéro de ligne. Le mode « vérification » renvoie l'aperçu sans rien enregistrer.
"""

import csv
import io
import re
import unicodedata
import zipfile
from datetime import date, datetime
from itertools import islice

from django.db import transaction
from rest_framework.exceptions import ValidationError
from rest_framework.parsers import MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import IsStaffRole
from audit.models import AuditAction
from audit.services import log_action

from .models import SchoolClass, Student

MAX_BYTES = 2 * 1024 * 1024
MAX_ROWS = 2000

COLUMNS = {
    "registration_number": {"matricule", "numero", "numeromatricule", "registrationnumber", "id"},
    "last_name": {"nom", "nomdefamille", "lastname"},
    "first_name": {"prenom", "prenoms", "firstname"},
    "birth_date": {"datedenaissance", "datenaissance", "naissance", "nele", "birthdate"},
    "sex": {"sexe", "genre", "sex"},
    "school_class": {"classe", "class", "schoolclass"},
}
REQUIRED = ["registration_number", "last_name", "first_name", "birth_date", "sex"]
LABELS = {
    "registration_number": "matricule",
    "last_name": "nom",
    "first_name": "prénom",
    "birth_date": "date de naissance",
    "sex": "sexe",
    "school_class": "classe",
}
SEX = {"f": "F", "feminin": "F", "fille": "F", "femme": "F", "m": "M", "masculin": "M", "garcon": "M", "homme": "M"}


def fold(value) -> str:
    text = unicodedata.normalize("NFD", str(value or "")).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]", "", text.lower())


def _read_rows(upload):
    name = (upload.name or "").lower()
    data = upload.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValidationError({"file": "Fichier trop volumineux (2 Mo au plus)."})
    if name.endswith(".xlsx"):
        if not zipfile.is_zipfile(io.BytesIO(data)):
            raise ValidationError({"file": "Ce fichier Excel est illisible."})
        from openpyxl import load_workbook

        try:
            wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
            rows = [list(r) for r in islice(wb.worksheets[0].iter_rows(values_only=True), MAX_ROWS + 2)]
            wb.close()
        except Exception as exc:  # fichier corrompu ou format inattendu
            raise ValidationError({"file": "Ce fichier Excel est illisible."}) from exc
        return rows
    if name.endswith(".csv") or name.endswith(".txt"):
        for encoding in ("utf-8-sig", "cp1252", "latin-1"):
            try:
                text = data.decode(encoding)
                break
            except UnicodeDecodeError:
                continue
        first = text.split("\n", 1)[0]
        delimiter = max([";", ",", "\t"], key=first.count)
        return list(islice(csv.reader(io.StringIO(text), delimiter=delimiter), MAX_ROWS + 2))
    raise ValidationError({"file": "Formats acceptés : CSV ou Excel (.xlsx)."})


def _parse_date(value):
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value or "").strip()
    for pattern in ("%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%Y-%m-%d", "%d/%m/%y"):
        try:
            return datetime.strptime(text, pattern).date()
        except ValueError:
            continue
    return None


def _classes():
    """Classes reconnues par leur nom : celles de l'année en cours d'abord."""
    found = {}
    for c in SchoolClass.objects.select_related("school_year").order_by(
        "school_year__is_current", "-school_year__start_date"
    ):
        found.setdefault(fold(c.name), []).append(c)
    # Le dernier ajouté est prioritaire (année en cours triée en dernier).
    return {
        key: (items[-1] if items[-1].school_year.is_current or len(items) == 1 else None)
        for key, items in found.items()
    }


def analyse(rows, update):
    rows = [r for r in rows if any(str(c or "").strip() for c in r)]
    if not rows:
        raise ValidationError({"file": "Le fichier est vide."})
    header = [fold(h) for h in rows[0]]
    index = {}
    for field, names in COLUMNS.items():
        for i, h in enumerate(header):
            if h in names and field not in index:
                index[field] = i
    missing = [LABELS[f] for f in REQUIRED if f not in index]
    if missing:
        raise ValidationError({"file": f"Colonnes manquantes : {', '.join(missing)}. Utilisez le modèle."})
    body = rows[1:]
    if len(body) > MAX_ROWS:
        raise ValidationError({"file": f"{MAX_ROWS} élèves au plus par fichier."})

    classes = _classes()
    existing = {
        s.registration_number: s
        for s in Student.objects.filter(
            registration_number__in=[
                str(r[index["registration_number"]] or "").strip()
                for r in body
                if len(r) > index["registration_number"]
            ]
        )
    }
    seen, items, errors = set(), [], []
    for n, row in enumerate(body, start=2):
        values = {f: (row[i] if i < len(row) else None) for f, i in index.items()}
        cell = values.get
        problems = []
        matricule = str(cell("registration_number") or "").strip()
        if isinstance(cell("registration_number"), float) and cell("registration_number").is_integer():
            matricule = str(int(cell("registration_number")))
        last, first = str(cell("last_name") or "").strip(), str(cell("first_name") or "").strip()
        birth = _parse_date(cell("birth_date"))
        sex = SEX.get(fold(cell("sex")))
        class_name = str(cell("school_class") or "").strip()
        school_class = None
        if not matricule:
            problems.append("matricule manquant")
        elif len(matricule) > 30:
            problems.append("matricule trop long")
        elif matricule in seen:
            problems.append("matricule en double dans le fichier")
        if not last or len(last) > 100:
            problems.append("nom manquant" if not last else "nom trop long")
        if not first or len(first) > 100:
            problems.append("prénom manquant" if not first else "prénom trop long")
        if not birth:
            problems.append("date de naissance invalide (JJ/MM/AAAA)")
        elif not date(1900, 1, 1) < birth < date.today():
            problems.append("date de naissance improbable")
        if not sex:
            problems.append("sexe à indiquer F ou M")
        if class_name:
            key = fold(class_name)
            if key not in classes:
                problems.append(f"classe « {class_name} » inconnue")
            elif classes[key] is None:
                problems.append(f"classe « {class_name} » ambiguë (plusieurs années)")
            else:
                school_class = classes[key]
        current = existing.get(matricule)
        if current and not update:
            problems.append("ce matricule existe déjà (cochez « mettre à jour »)")
        seen.add(matricule)
        if problems:
            errors.append({"row": n, "message": f"{matricule or 'ligne ' + str(n)} : " + ", ".join(problems)})
            continue
        items.append(
            {
                "row": n,
                "action": "update" if current else "create",
                "student": current,
                "values": {
                    "registration_number": matricule,
                    "last_name": last,
                    "first_name": first,
                    "birth_date": birth,
                    "sex": sex,
                    "school_class": school_class,
                },
            }
        )
    return items, errors


class StudentImportView(APIView):
    permission_classes = [IsStaffRole]
    parser_classes = [MultiPartParser]

    def post(self, request):
        upload = request.FILES.get("file")
        if not upload:
            raise ValidationError({"file": "Choisissez un fichier."})
        update = str(request.data.get("update", "")).lower() in ("1", "true", "on")
        commit = str(request.data.get("commit", "")).lower() in ("1", "true", "on")
        items, errors = analyse(_read_rows(upload), update)
        preview = [
            {
                "row": i["row"],
                "action": i["action"],
                "registration_number": i["values"]["registration_number"],
                "name": f"{i['values']['last_name'].upper()} {i['values']['first_name']}",
                "birth_date": i["values"]["birth_date"].isoformat(),
                "sex": i["values"]["sex"],
                "class_name": i["values"]["school_class"].name if i["values"]["school_class"] else "",
            }
            for i in items
        ]
        created = sum(1 for i in items if i["action"] == "create")
        result = {
            "created": created,
            "updated": len(items) - created,
            "errors": errors,
            "rows": preview[:200],
            "saved": False,
        }
        if commit and items and not errors:
            with transaction.atomic():
                for i in items:
                    if i["student"]:
                        for k, v in i["values"].items():
                            setattr(i["student"], k, v)
                        i["student"].save()
                    else:
                        Student.objects.create(**i["values"])
            log_action(
                request,
                AuditAction.CREATE if created else AuditAction.UPDATE,
                details={
                    "import_eleves": {
                        "fichier": upload.name[:100],
                        "crees": created,
                        "mis_a_jour": len(items) - created,
                    }
                },
            )
            result["saved"] = True
        return Response(result)
