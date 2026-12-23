import { Download } from "lucide-react";
import Link from "next/link";
import { notFound } from "next/navigation";

import { getMe } from "@/lib/api";
import { isStaff } from "@/lib/session";

import { ImportForm } from "./ImportForm";

export default async function ImportStudentsPage() {
  const me = await getMe();
  if (!isStaff(me.role)) notFound();
  return (
    <>
      <p className="breadcrumb">
        <Link href="/eleves">Élèves</Link> / Importer
      </p>
      <h1>Importer des élèves</h1>
      <div className="card import-help">
        <p>
          Préparez un fichier Excel ou CSV avec une ligne par élève et ces colonnes : <strong>Matricule</strong>,{" "}
          <strong>Nom</strong>, <strong>Prénom</strong>, <strong>Date de naissance</strong> (JJ/MM/AAAA),{" "}
          <strong>Sexe</strong> (F ou M) et, si vous le souhaitez, <strong>Classe</strong> (nom exact, par exemple « 6e
          A »).
        </p>
        <p className="muted">
          Le fichier est d&apos;abord vérifié sans rien enregistrer. S&apos;il contient une erreur, aucun élève
          n&apos;est importé. 2 000 élèves et 2 Mo au plus.
        </p>
        <div className="toolbar-actions">
          <a className="button secondary" href="/modele-import-eleves.xlsx" download>
            <Download size={17} aria-hidden="true" /> Modèle Excel
          </a>
          <a className="button secondary" href="/modele-import-eleves.csv" download>
            <Download size={17} aria-hidden="true" /> Modèle CSV
          </a>
        </div>
      </div>
      <ImportForm />
    </>
  );
}
