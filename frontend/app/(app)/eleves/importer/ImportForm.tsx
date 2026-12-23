"use client";

import { CheckCircle2, FileSpreadsheet, TriangleAlert } from "lucide-react";
import Link from "next/link";
import { startTransition, useActionState, useState, type FormEvent } from "react";

import { importStudents, type ImportState } from "./actions";

const dateFr = (iso: string) => iso.split("-").reverse().join("/");

export function ImportForm() {
  const [state, action, pending] = useActionState(importStudents, {} as ImportState);
  const [checkedKey, setCheckedKey] = useState("");
  const [key, setKey] = useState("");

  function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const submitter = (event.nativeEvent as SubmitEvent).submitter as HTMLButtonElement | null;
    const data = new FormData(event.currentTarget);
    data.set("mode", submitter?.value ?? "check");
    if (data.get("mode") === "check") setCheckedKey(key);
    startTransition(() => action(data));
  }

  // Le fichier ou l'option ont changé depuis la vérification : il faut vérifier à nouveau.
  const result = state.result;
  const fresh = checkedKey === key;
  const canImport = fresh && result && !result.saved && result.errors.length === 0 && result.rows.length > 0;
  const total = result ? result.created + result.updated : 0;

  return (
    <>
      <form className="form import-form" onSubmit={onSubmit}>
        <label>
          Fichier CSV ou Excel (.xlsx)
          <input
            type="file"
            name="file"
            accept=".csv,.xlsx,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            required
            onChange={(e) => setKey(`${e.target.files?.[0]?.name}-${e.target.files?.[0]?.lastModified}-${Date.now()}`)}
          />
        </label>
        <label className="check full">
          <input type="checkbox" name="update" onChange={(e) => setKey((k) => `${k}|${e.target.checked}`)} />
          Mettre à jour les élèves dont le matricule existe déjà
        </label>
        <div className="form-actions">
          <button type="submit" value="check" disabled={pending} className={canImport ? "secondary" : undefined}>
            {pending ? "Analyse…" : "Vérifier le fichier"}
          </button>
          {canImport && (
            <button type="submit" value="import" disabled={pending}>
              {result.created === 0
                ? `Mettre à jour ${total} élève${total > 1 ? "s" : ""}`
                : `Importer ${total} élève${total > 1 ? "s" : ""}`}
            </button>
          )}
          {state.error && (
            <span className="error" role="alert">
              {state.error}
            </span>
          )}
        </div>
      </form>

      <div aria-live="polite">
        {result?.saved && (
          <div className="import-banner is-ok">
            <CheckCircle2 size={20} aria-hidden="true" />
            <div>
              <strong>Import terminé.</strong> {result.created} élève(s) créé(s), {result.updated} mis à jour.{" "}
              <Link href="/eleves">Voir la liste des élèves</Link>
            </div>
          </div>
        )}
        {result && !result.saved && result.errors.length > 0 && (
          <div className="import-banner is-error">
            <TriangleAlert size={20} aria-hidden="true" />
            <div>
              <strong>
                {result.errors.length} ligne{result.errors.length > 1 ? "s" : ""} à corriger
              </strong>{" "}
              dans {state.fileName}. Rien n&apos;a été enregistré : corrigez le fichier puis vérifiez-le à nouveau.
              <ul className="import-errors">
                {result.errors.slice(0, 50).map((e) => (
                  <li key={e.row}>
                    <span className="kind-tag">Ligne {e.row}</span> {e.message}
                  </li>
                ))}
              </ul>
              {result.errors.length > 50 && <p className="muted">… et {result.errors.length - 50} autre(s).</p>}
            </div>
          </div>
        )}
        {canImport && (
          <div className="import-banner is-info">
            <FileSpreadsheet size={20} aria-hidden="true" />
            <div>
              <strong>Fichier valide.</strong> {result.created} élève(s) à créer
              {result.updated > 0 && `, ${result.updated} à mettre à jour`}. Vérifiez l&apos;aperçu puis cliquez sur «
              Importer ».
            </div>
          </div>
        )}
      </div>

      {result && result.rows.length > 0 && !(result.errors.length > 0) && (
        <div className="table-wrap">
          <table>
            <caption className="sr-only">Aperçu de l&apos;import</caption>
            <thead>
              <tr>
                <th>Ligne</th>
                <th>Matricule</th>
                <th>Élève</th>
                <th>Naissance</th>
                <th>Sexe</th>
                <th>Classe</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody>
              {result.rows.map((r) => (
                <tr key={r.row}>
                  <td>{r.row}</td>
                  <td className="nowrap">{r.registration_number}</td>
                  <td>{r.name}</td>
                  <td className="nowrap">{dateFr(r.birth_date)}</td>
                  <td>{r.sex}</td>
                  <td>{r.class_name || <span className="muted">—</span>}</td>
                  <td>
                    <span className={r.action === "create" ? "kind-tag is-new" : "kind-tag"}>
                      {r.action === "create"
                        ? result.saved
                          ? "Créé"
                          : "Nouveau"
                        : result.saved
                          ? "Mis à jour"
                          : "Mise à jour"}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {total > result.rows.length && (
            <p className="muted">Aperçu limité aux {result.rows.length} premières lignes.</p>
          )}
        </div>
      )}
    </>
  );
}
