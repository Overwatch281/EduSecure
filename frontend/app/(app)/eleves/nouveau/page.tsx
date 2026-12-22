import { notFound } from "next/navigation";

import { ActionForm } from "@/components/ActionForm";
import { apiGet, getMe, type Page } from "@/lib/api";
import { isStaff } from "@/lib/session";

import { createStudent } from "../actions";

type SchoolClass = { id: number; name: string; school_year_label: string };

export default async function NewStudentPage() {
  const me = await getMe();
  if (!isStaff(me.role)) notFound();
  const classes = await apiGet<Page<SchoolClass>>("classes/?page_size=200");

  return (
    <>
      <h1>Ajouter un élève</h1>
      <ActionForm action={createStudent} submitLabel="Enregistrer l'élève">
        <label>
          Matricule
          <input name="registration_number" required maxLength={30} />
        </label>
        <label>
          Nom
          <input name="last_name" required maxLength={100} />
        </label>
        <label>
          Prénom
          <input name="first_name" required maxLength={100} />
        </label>
        <label>
          Date de naissance
          <input name="birth_date" type="date" required />
        </label>
        <label>
          Sexe
          <select name="sex" required defaultValue="">
            <option value="" disabled>
              Choisir
            </option>
            <option value="F">Féminin</option>
            <option value="M">Masculin</option>
          </select>
        </label>
        <label>
          Classe
          <select name="school_class" defaultValue="">
            <option value="">Aucune pour l&apos;instant</option>
            {classes.results.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name} ({c.school_year_label})
              </option>
            ))}
          </select>
        </label>
      </ActionForm>
    </>
  );
}
