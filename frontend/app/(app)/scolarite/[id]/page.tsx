import { FileBadge } from "lucide-react";
import Link from "next/link";
import { notFound } from "next/navigation";

import { ActionForm } from "@/components/ActionForm";
import { PrintButton } from "@/components/PrintButton";
import { ApiError, apiGet, getMe } from "@/lib/api";
import { isStaff } from "@/lib/session";

import { issueCertificate, revokeCertificate } from "./actions";

type Certificate = {
  id: number;
  student_id: number;
  student_name: string;
  birth_date: string;
  class_name: string;
  school_year: string;
  issued_at: string;
  code: string;
  verify_url: string;
  qr_svg: string;
  school: { name: string; address: string; city: string; head_name: string; head_title: string };
};
type Student = { id: number; first_name: string; last_name: string; class_name: string | null };

const MONTHS = [
  "janvier",
  "février",
  "mars",
  "avril",
  "mai",
  "juin",
  "juillet",
  "août",
  "septembre",
  "octobre",
  "novembre",
  "décembre",
];
/** Date sans heure (AAAA-MM-JJ) : formatée sans passer par un fuseau horaire, pour ne jamais décaler d'un jour. */
const dayDate = (d: string) => {
  const [y, m, day] = d.split("-").map(Number);
  return `${day === 1 ? "1er" : day} ${MONTHS[m - 1]} ${y}`;
};
const longDate = (d: string) =>
  new Date(d).toLocaleDateString("fr-FR", { day: "numeric", month: "long", year: "numeric" });

export default async function SchoolCertificatePage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  if (!/^\d+$/.test(id)) notFound();
  const me = await getMe();
  if (me.role === "TEACHER") notFound();
  const student = await apiGet<Student>(`students/${id}/`).catch((e) => {
    if (e instanceof ApiError && e.status === 404) notFound();
    throw e;
  });
  const data = await apiGet<Certificate | { code: null; eligible: boolean }>(`students/${id}/school-certificate/`);
  const cert = data.code ? (data as Certificate) : null;
  const eligible = !cert && "eligible" in data ? data.eligible : true;
  const staff = isStaff(me.role);
  const back = staff ? (
    <>
      <Link href="/eleves">Élèves</Link> / <Link href={`/eleves/${id}`}>{student.first_name}</Link>
    </>
  ) : (
    <Link href="/documents">Documents</Link>
  );
  const name = `${student.first_name} ${student.last_name.toUpperCase()}`;

  if (!cert) {
    return (
      <>
        <p className="breadcrumb">{back} / Certificat de scolarité</p>
        <h1>Certificat de scolarité</h1>
        <div className="card cert-empty">
          <span className="stat-icon tone-blue" aria-hidden="true">
            <FileBadge size={22} />
          </span>
          {!eligible ? (
            <div>
              <p>
                <strong>{name}</strong> n&apos;est inscrit(e) dans aucune classe de l&apos;année scolaire en cours : le
                certificat ne peut pas encore être délivré.
              </p>
              <p className="muted">
                {staff
                  ? "Placez l'élève dans une classe de l'année en cours (fiche de l'élève ou inscriptions)."
                  : "Contactez l'administration de l'établissement."}
              </p>
            </div>
          ) : (
            <div>
              <p>
                Obtenez immédiatement le certificat de scolarité de <strong>{name}</strong>
                {student.class_name ? ` (${student.class_name})` : ""} pour l&apos;année en cours. Il porte un QR code
                qui permet à n&apos;importe qui de vérifier qu&apos;il est authentique.
              </p>
              <ActionForm action={issueCertificate} submitLabel="Obtenir le certificat">
                <input type="hidden" name="student" value={id} />
              </ActionForm>
            </div>
          )}
        </div>
      </>
    );
  }

  const s = cert.school;
  return (
    <>
      <div className="no-print certificate-tools">
        <p className="breadcrumb">{back} / Certificat de scolarité</p>
        <div className="toolbar-actions">
          <PrintButton />
          {staff && (
            <ActionForm
              action={revokeCertificate}
              submitLabel="Annuler ce certificat"
              confirmLabel="Confirmer l'annulation"
              className="inline-form secondary-form"
            >
              <input type="hidden" name="id" value={cert.id} />
              <input type="hidden" name="student" value={id} />
            </ActionForm>
          )}
        </div>
      </div>
      <article className="certificate school-cert">
        <header className="school-cert-head">
          <p className="certificate-school">{s.name}</p>
          {s.address && <p className="muted">{s.address}</p>}
        </header>
        <h1>Certificat de scolarité</h1>
        <p className="school-cert-year">Année scolaire {cert.school_year}</p>
        <div className="school-cert-body">
          <p>
            {s.head_title || "Le chef d'établissement"}
            {s.head_name ? `, ${s.head_name},` : ""} certifie que l&apos;élève
          </p>
          <p className="certificate-name">{cert.student_name}</p>
          <p>
            né(e) le <strong>{dayDate(cert.birth_date)}</strong>, est régulièrement inscrit(e) dans l&apos;établissement
            en classe de <strong>{cert.class_name}</strong> pour l&apos;année scolaire{" "}
            <strong>{cert.school_year}</strong>.
          </p>
          <p>Ce certificat est délivré pour servir et valoir ce que de droit.</p>
        </div>
        <div className="certificate-footer">
          <div>
            <p>
              Fait {s.city ? `à ${s.city}, ` : ""}le {longDate(cert.issued_at)}
            </p>
            <p className="muted">{s.head_title || "Le chef d'établissement"}</p>
            {s.head_name && <p>{s.head_name}</p>}
            <div className="school-cert-sign" aria-hidden="true">
              Cachet et signature
            </div>
          </div>
          <div className="certificate-verify">
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src={cert.qr_svg} alt="QR code de vérification du certificat" width={110} height={110} />
            <p className="muted">Vérification : {cert.verify_url.replace(/^https?:\/\//, "")}</p>
          </div>
        </div>
      </article>
    </>
  );
}
