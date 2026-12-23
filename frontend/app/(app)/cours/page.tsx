import { Plus, BookOpen } from "lucide-react";
import Link from "next/link";

import { ActionForm } from "@/components/ActionForm";
import { ProgressBar } from "@/components/ProgressBar";
import { apiGet, getMe, type Page } from "@/lib/api";
import type { Course } from "@/lib/courses";
import { isStaff } from "@/lib/session";

import { createCourse } from "./actions";

type Option = { id: number; name: string };

export default async function CoursesPage() {
  const me = await getMe();
  const canCreate = isStaff(me.role) || me.role === "TEACHER";
  const [courses, classes, subjects] = await Promise.all([
    apiGet<Page<Course>>("courses/?page_size=200"),
    canCreate ? apiGet<Page<Option>>("classes/?page_size=200") : Promise.resolve(null),
    canCreate ? apiGet<Page<Option>>("subjects/?page_size=200") : Promise.resolve(null),
  ]);
  const family = me.role === "STUDENT" || me.role === "PARENT";

  return (
    <>
      <h1>{family ? "Mes cours" : "Cours en ligne"}</h1>
      <p className="muted">
        {family
          ? "Les supports, exercices et liens déposés par vos enseignants, chapitre par chapitre."
          : "Un espace par classe et par matière : chapitres, supports à télécharger, liens et pages de cours."}
      </p>

      {canCreate && classes && subjects && (
        <details className="editor create-panel">
          <summary>
            <Plus size={16} aria-hidden="true" /> Créer un cours
          </summary>
          {me.role === "TEACHER" && (
            <p className="muted">
              Le cours est créé à votre nom, pour une de vos classes. Il reste invisible jusqu&apos;à sa publication.
            </p>
          )}
          <ActionForm action={createCourse} submitLabel="Créer le cours">
            <label>
              Classe
              <select name="school_class" required defaultValue="">
                <option value="" disabled>
                  Choisir
                </option>
                {classes.results.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Matière
              <select name="subject" required defaultValue="">
                <option value="" disabled>
                  Choisir
                </option>
                {subjects.results.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.name}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Titre
              <input name="title" required maxLength={150} placeholder="Mathématiques 6e" />
            </label>
            <label>
              Présentation
              <textarea name="summary" rows={3} maxLength={5000} placeholder="Objectifs, organisation, matériel…" />
            </label>
          </ActionForm>
        </details>
      )}

      {courses.results.length === 0 ? (
        <p className="empty">
          {family ? "Aucun cours n'est encore publié pour votre classe." : "Aucun cours pour le moment."}
        </p>
      ) : (
        <div className="course-grid">
          {courses.results.map((c) => (
            <Link key={c.id} href={`/cours/${c.id}`} className="card course-card">
              <span className="course-banner" aria-hidden="true">
                <BookOpen size={22} />
              </span>
              <span className="course-meta">
                {c.class_name} · {c.subject_name}
              </span>
              <strong className="course-title">{c.title}</strong>
              <span className="muted">{c.teacher_name ?? "Enseignant à définir"}</span>
              {!c.is_published && <span className="pill pill-warning">Brouillon, invisible pour les élèves</span>}
              {c.progress && <ProgressBar progress={c.progress} label={`Progression dans ${c.title}`} />}
              {c.children_progress?.map((child) => (
                <ProgressBar
                  key={child.name}
                  progress={child}
                  caption={child.name}
                  label={`Progression de ${child.name} dans ${c.title}`}
                />
              ))}
            </Link>
          ))}
        </div>
      )}
    </>
  );
}
