import {
  ArrowLeftRight,
  Eye,
  EyeOff,
  Award,
  BookOpenCheck,
  ClipboardCheck,
  ExternalLink,
  FileText,
  FolderOpen,
  Link2,
  ListChecks,
  Mail,
  MessagesSquare,
  MoreHorizontal,
  Trash2,
  NotebookText,
  Video,
} from "lucide-react";
import Link from "next/link";
import { notFound } from "next/navigation";

import { ActionForm } from "@/components/ActionForm";
import { Menu } from "@/components/Menu";
import { ProgressBar } from "@/components/ProgressBar";
import { AssignmentForm } from "@/components/AssignmentForm";
import { QuizForm } from "@/components/QuizForm";
import { ResourceForm } from "@/components/ResourceForm";
import { ApiError, apiGet, getMe } from "@/lib/api";
import {
  fileSize,
  fmtDateTime,
  submissionStatus,
  quizStatus,
  type CourseDetail,
  type Resource,
  gradesLabel,
} from "@/lib/courses";

import {
  completeResource,
  createAssignment,
  createQuiz,
  createResource,
  deleteAssignment,
  createSection,
  deleteResource,
  deleteSection,
  moveResource,
  moveSection,
  setCoursePublished,
  setAssignmentVisible,
  setResourceVisible,
  setSectionVisible,
  updateCourse,
} from "../actions";

const ICONS = { FILE: FileText, LINK: Link2, PAGE: NotebookText };

function ResourceLink({ courseId, r }: { courseId: number; r: Resource }) {
  if (r.kind === "LINK") {
    return (
      <a href={r.url} target="_blank" rel="noopener noreferrer">
        {r.title}
        <ExternalLink size={14} aria-label="(nouvel onglet)" className="inline-icon" />
      </a>
    );
  }
  if (r.kind === "FILE") {
    return (
      <a href={`/api/course-resources/${r.id}/download`} target="_blank" rel="noopener">
        {r.title}
      </a>
    );
  }
  return <Link href={`/cours/${courseId}/page/${r.id}`}>{r.title}</Link>;
}

function Move({
  id,
  action,
  label,
  first,
  last,
}: {
  id: number;
  action: typeof moveSection;
  label: string;
  first: boolean;
  last: boolean;
}) {
  return (
    <>
      <ActionForm
        action={action}
        disabled={first}
        submitLabel="↑"
        submitAriaLabel={`Monter « ${label} »`}
        className="inline-form icon-form"
      >
        <input type="hidden" name="id" value={id} />
        <input type="hidden" name="direction" value="up" />
      </ActionForm>
      <ActionForm
        action={action}
        disabled={last}
        submitLabel="↓"
        submitAriaLabel={`Descendre « ${label} »`}
        className="inline-form icon-form"
      >
        <input type="hidden" name="id" value={id} />
        <input type="hidden" name="direction" value="down" />
      </ActionForm>
    </>
  );
}

export default async function CoursePage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  if (!/^\d+$/.test(id)) notFound();
  const me = await getMe();
  const course = await apiGet<CourseDetail>(`courses/${id}/`).catch((e) => {
    if (e instanceof ApiError && e.status === 404) notFound();
    throw e;
  });
  const edit = course.can_edit;
  const team = me.role !== "STUDENT" && me.role !== "PARENT";
  const student = me.role === "STUDENT";

  return (
    <>
      <p className="breadcrumb">
        <Link href="/cours">Cours</Link> / {course.class_name}
      </p>
      <div className="course-header">
        <div>
          <h1>{course.title}</h1>
          <p className="muted">
            {course.class_name} · {course.subject_name} · {course.teacher_name ?? "Enseignant à définir"}
          </p>
        </div>
        <div className="course-actions">
          <Link className="button secondary" href={`/cours/${course.id}/forum`}>
            <MessagesSquare size={16} aria-hidden="true" /> Forum
            {course.discussion_count > 0 && ` (${course.discussion_count})`}
          </Link>
          <Link className="button secondary" href={`/cours/${course.id}/visio`}>
            <Video size={16} aria-hidden="true" /> Classes virtuelles
          </Link>
          {!team && course.teacher_user && (
            <Link
              className="button secondary"
              href={`/messages/nouveau?to=${course.teacher_user}&sujet=${encodeURIComponent(course.title)}`}
            >
              <Mail size={16} aria-hidden="true" /> Écrire à l'enseignant
            </Link>
          )}
          {team && (
            <Link className="button secondary" href={`/cours/${course.id}/carnet`}>
              <BookOpenCheck size={16} aria-hidden="true" /> Carnet de notes
            </Link>
          )}
          <Menu label="Plus" icon={<MoreHorizontal size={16} aria-hidden="true" />}>
            <li>
              <Link href={`/cours/${course.id}/badges`}>
                <Award size={16} aria-hidden="true" /> Badges
              </Link>
            </li>
            {team && (
              <li>
                <Link href={`/cours/${course.id}/suivi`}>
                  <ListChecks size={16} aria-hidden="true" /> Suivi des élèves
                </Link>
              </li>
            )}
            {edit && (
              <li>
                <Link href={`/cours/${course.id}/transfert`}>
                  <ArrowLeftRight size={16} aria-hidden="true" /> Importer / exporter
                </Link>
              </li>
            )}
          </Menu>
          {edit && (
            <ActionForm
              action={setCoursePublished}
              submitLabel={course.is_published ? "Masquer aux élèves" : "Publier le cours"}
              className={course.is_published ? "inline-form secondary-form" : "inline-form"}
            >
              <input type="hidden" name="id" value={course.id} />
              <input type="hidden" name="published" value={course.is_published ? "false" : "true"} />
            </ActionForm>
          )}
        </div>
      </div>
      {!course.is_published && (
        <p className="notice">Ce cours est un brouillon : les élèves et les parents ne le voient pas encore.</p>
      )}
      {course.progress && <ProgressBar progress={course.progress} label="Ma progression dans ce cours" />}
      {course.children_progress?.map((child) => (
        <div key={child.name} className="child-progress">
          <span>Progression de {child.name}</span>
          <ProgressBar progress={child} label={`Progression de ${child.name}`} />
        </div>
      ))}
      {course.summary && <p className="course-summary">{course.summary}</p>}

      {edit && (
        <details className="editor">
          <summary>Modifier le titre et la présentation</summary>
          <ActionForm action={updateCourse} submitLabel="Enregistrer" resetOnSuccess={false}>
            <input type="hidden" name="id" value={course.id} />
            <label>
              Titre
              <input name="title" required maxLength={150} defaultValue={course.title} />
            </label>
            <label>
              Présentation
              <textarea name="summary" rows={4} maxLength={5000} defaultValue={course.summary} />
            </label>
          </ActionForm>
        </details>
      )}

      {course.sections.length === 0 && (
        <p className="empty">
          {edit ? "Commencez par ajouter un chapitre." : "Ce cours ne contient encore aucun chapitre."}
        </p>
      )}

      {course.sections.map((s, index) => (
        <section
          key={s.id}
          className={`course-section${s.is_visible ? "" : " is-hidden"}`}
          aria-labelledby={`s-${s.id}`}
        >
          <header>
            <h2 id={`s-${s.id}`}>
              <span className="section-number" aria-hidden="true">
                <FolderOpen size={16} />
              </span>
              {s.title}
              {!s.is_visible && <span className="pill pill-warning">Masqué</span>}
            </h2>
            {edit && (
              <div className="row-actions">
                <Move
                  id={s.id}
                  action={moveSection}
                  label={s.title}
                  first={index === 0}
                  last={index === course.sections.length - 1}
                />
                <ActionForm
                  action={setSectionVisible}
                  submitLabel={
                    s.is_visible ? <EyeOff size={16} aria-hidden="true" /> : <Eye size={16} aria-hidden="true" />
                  }
                  submitAriaLabel={`${s.is_visible ? "Masquer" : "Afficher"} « ${s.title} »`}
                  className="inline-form icon-form discreet-plain"
                >
                  <input type="hidden" name="id" value={s.id} />
                  <input type="hidden" name="visible" value={s.is_visible ? "false" : "true"} />
                </ActionForm>
                <ActionForm
                  action={deleteSection}
                  submitLabel={<Trash2 size={16} aria-hidden="true" />}
                  submitAriaLabel={`Supprimer « ${s.title} »`}
                  confirmLabel="Supprimer le chapitre et son contenu"
                  className="inline-form icon-form discreet"
                >
                  <input type="hidden" name="id" value={s.id} />
                </ActionForm>
              </div>
            )}
          </header>
          {s.summary && <p className="muted">{s.summary}</p>}

          {s.resources.length === 0 && s.assignments.length === 0 && s.quizzes.length === 0 ? (
            <p className="muted">Aucune ressource dans ce chapitre.</p>
          ) : (
            <ul className="resources">
              {s.resources.map((r, rIndex) => {
                const Icon = ICONS[r.kind];
                return (
                  <li key={r.id} className={r.is_visible ? undefined : "is-hidden"}>
                    <span className={`resource-icon kind-${r.kind.toLowerCase()}`} aria-hidden="true">
                      <Icon size={18} />
                    </span>
                    <div className="resource-body">
                      <ResourceLink courseId={course.id} r={r} />
                      <span className="muted resource-info">
                        {r.kind_label}
                        {r.kind === "FILE" && ` · ${fileSize(r.size)}`}
                        {!r.is_visible && " · masqué"}
                      </span>
                      {r.description && <span className="muted">{r.description}</span>}
                    </div>
                    {student && (
                      <ActionForm
                        action={completeResource}
                        submitLabel={r.completed ? "✓ Terminé" : "Marquer comme terminé"}
                        className={`inline-form complete${r.completed ? " is-done" : ""}`}
                      >
                        <input type="hidden" name="id" value={r.id} />
                        <input type="hidden" name="done" value={r.completed ? "false" : "true"} />
                      </ActionForm>
                    )}
                    {edit && (
                      <div className="row-actions">
                        <Move
                          id={r.id}
                          action={moveResource}
                          label={r.title}
                          first={rIndex === 0}
                          last={rIndex === s.resources.length - 1}
                        />
                        <ActionForm
                          action={setResourceVisible}
                          submitLabel={
                            r.is_visible ? (
                              <EyeOff size={16} aria-hidden="true" />
                            ) : (
                              <Eye size={16} aria-hidden="true" />
                            )
                          }
                          submitAriaLabel={`${r.is_visible ? "Masquer" : "Afficher"} « ${r.title} »`}
                          className="inline-form icon-form discreet-plain"
                        >
                          <input type="hidden" name="id" value={r.id} />
                          <input type="hidden" name="visible" value={r.is_visible ? "false" : "true"} />
                        </ActionForm>
                        <ActionForm
                          action={deleteResource}
                          submitLabel={<Trash2 size={16} aria-hidden="true" />}
                          submitAriaLabel={`Supprimer « ${r.title} »`}
                          confirmLabel="Confirmer"
                          className="inline-form icon-form discreet"
                        >
                          <input type="hidden" name="id" value={r.id} />
                        </ActionForm>
                      </div>
                    )}
                  </li>
                );
              })}
            </ul>
          )}

          {s.assignments.length > 0 && (
            <ul className="resources">
              {s.assignments.map((a) => {
                const status = student ? submissionStatus(a) : null;
                return (
                  <li key={a.id} className={a.is_visible ? undefined : "is-hidden"}>
                    <span className="resource-icon kind-assignment" aria-hidden="true">
                      <ClipboardCheck size={18} />
                    </span>
                    <div className="resource-body">
                      <Link href={`/cours/${course.id}/devoir/${a.id}`}>{a.title}</Link>
                      <span className="muted resource-info">
                        Devoir · à rendre le {fmtDateTime(a.due_at)}
                        {gradesLabel(a.in_grades)}
                        {!a.is_visible && " · masqué"}
                      </span>
                      {a.stats && (
                        <span className="muted resource-info">
                          {a.stats.submitted}/{a.stats.students} rendus · {a.stats.graded} corrigé
                          {a.stats.graded > 1 ? "s" : ""}
                        </span>
                      )}
                    </div>
                    {status && <span className={`status status-${status.tone}`}>{status.label}</span>}
                    {edit && (
                      <div className="row-actions">
                        <ActionForm
                          action={setAssignmentVisible}
                          submitLabel={
                            a.is_visible ? (
                              <EyeOff size={16} aria-hidden="true" />
                            ) : (
                              <Eye size={16} aria-hidden="true" />
                            )
                          }
                          submitAriaLabel={`${a.is_visible ? "Masquer" : "Afficher"} « ${a.title} »`}
                          className="inline-form icon-form discreet-plain"
                        >
                          <input type="hidden" name="id" value={a.id} />
                          <input type="hidden" name="visible" value={a.is_visible ? "false" : "true"} />
                        </ActionForm>
                        <ActionForm
                          action={deleteAssignment}
                          submitLabel={<Trash2 size={16} aria-hidden="true" />}
                          submitAriaLabel={`Supprimer « ${a.title} »`}
                          confirmLabel="Supprimer le devoir et les rendus"
                          className="inline-form icon-form discreet"
                        >
                          <input type="hidden" name="id" value={a.id} />
                        </ActionForm>
                      </div>
                    )}
                  </li>
                );
              })}
            </ul>
          )}

          {s.quizzes.length > 0 && (
            <ul className="resources">
              {s.quizzes.map((q) => {
                const status = student ? quizStatus(q) : null;
                return (
                  <li key={q.id} className={q.is_visible ? undefined : "is-hidden"}>
                    <span className="resource-icon kind-quiz" aria-hidden="true">
                      <ListChecks size={18} />
                    </span>
                    <div className="resource-body">
                      <Link href={`/cours/${course.id}/quiz/${q.id}`}>{q.title}</Link>
                      <span className="muted resource-info">
                        Quiz · {q.question_count} question{q.question_count > 1 ? "s" : ""}
                        {q.time_limit_minutes ? ` · ${q.time_limit_minutes} min` : ""}
                        {q.closes_at && ` · jusqu'au ${fmtDateTime(q.closes_at)}`}
                        {gradesLabel(q.in_grades)}
                        {!q.is_visible && " · masqué"}
                      </span>
                      {q.stats && (
                        <span className="muted resource-info">
                          {q.stats.students_done} élève{q.stats.students_done > 1 ? "s ont" : " a"} terminé
                        </span>
                      )}
                    </div>
                    {status && <span className={`status status-${status.tone}`}>{status.label}</span>}
                  </li>
                );
              })}
            </ul>
          )}

          {edit && (
            <div className="editor-row">
              <details className="editor">
                <summary>Ajouter une ressource</summary>
                <ResourceForm section={s.id} action={createResource} />
              </details>
              <details className="editor">
                <summary>Ajouter un devoir</summary>
                <AssignmentForm section={s.id} action={createAssignment} />
              </details>
              <details className="editor">
                <summary>Ajouter un quiz</summary>
                <QuizForm course={course.id} section={s.id} action={createQuiz} />
              </details>
            </div>
          )}
        </section>
      ))}

      {edit && (
        <section className="admin-section">
          <h2>Ajouter un chapitre</h2>
          <ActionForm action={createSection} submitLabel="Ajouter le chapitre">
            <input type="hidden" name="course" value={course.id} />
            <label>
              Titre
              <input name="title" required maxLength={150} placeholder={`Chapitre ${course.sections.length + 1} : …`} />
            </label>
            <label>
              Résumé (facultatif)
              <input name="summary" maxLength={2000} />
            </label>
          </ActionForm>
        </section>
      )}
    </>
  );
}
