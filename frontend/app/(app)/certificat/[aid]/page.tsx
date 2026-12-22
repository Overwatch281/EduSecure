import { notFound } from "next/navigation";

import { PrintButton } from "@/components/PrintButton";
import { ApiError, apiGet } from "@/lib/api";
import type { BadgeAwardItem } from "@/lib/badges";

type Certificate = BadgeAwardItem & { verify_url: string; qr_svg: string; school_name: string };

export default async function CertificatePage({ params }: { params: Promise<{ aid: string }> }) {
  const { aid } = await params;
  if (!/^\d+$/.test(aid)) notFound();
  const c = await apiGet<Certificate>(`badge-awards/${aid}/certificate/`).catch((e) => {
    if (e instanceof ApiError && (e.status === 404 || e.status === 400)) notFound();
    throw e;
  });
  const date = new Date(c.awarded_at).toLocaleDateString("fr-FR", { day: "numeric", month: "long", year: "numeric" });

  return (
    <>
      <div className="no-print certificate-tools">
        <PrintButton />
      </div>
      <article className="certificate">
        <p className="certificate-school">{c.school_name}</p>
        <h1>Certificat de réussite</h1>
        <p>Ce certificat est décerné à</p>
        <p className="certificate-name">{c.student_name}</p>
        <p>
          pour avoir obtenu « <strong>{c.badge.name}</strong> » dans le cours
        </p>
        <p className="certificate-course">
          {c.course_title} · {c.class_name}
        </p>
        <p>le {date}</p>
        <div className="certificate-footer">
          <div>
            {c.teacher_name && (
              <>
                <p className="muted">Enseignant</p>
                <p>{c.teacher_name}</p>
              </>
            )}
          </div>
          <div className="certificate-verify">
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src={c.qr_svg} alt="QR code de vérification du certificat" width={110} height={110} />
            <p className="muted">Vérification : {c.verify_url.replace(/^https?:\/\//, "")}</p>
          </div>
        </div>
      </article>
    </>
  );
}
