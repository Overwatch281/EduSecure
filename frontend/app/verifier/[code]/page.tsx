import { ShieldCheck, ShieldX } from "lucide-react";

import { AuthLayout } from "@/components/AuthLayout";
import { BACKEND_URL } from "@/lib/session";

type Result =
  | {
      kind?: "badge";
      valid: true;
      student: string;
      badge: string;
      course: string;
      awarded_at: string;
      school_name: string;
    }
  | {
      kind: "scolarite";
      valid: boolean;
      student: string;
      school_year: string;
      class_name: string;
      issued_at: string;
      school_name: string;
    };

/** Page publique : vérification d'un certificat à partir du QR code imprimé. */
export default async function VerifyPage({ params }: { params: Promise<{ code: string }> }) {
  const { code } = await params;
  const ok = /^[0-9a-f-]{36}$/i.test(code);
  const response = ok
    ? await fetch(`${BACKEND_URL}/api/verify/${code}/`, { cache: "no-store" }).catch(() => null)
    : null;
  const data = response?.ok ? ((await response.json()) as Result) : null;

  return (
    <AuthLayout>
      <div className="card verify-card">
        {data?.kind === "scolarite" ? (
          data.valid ? (
            <>
              <ShieldCheck size={40} className="verify-ok" aria-hidden="true" />
              <h2>Certificat de scolarité authentique</h2>
              <p>
                Délivré par <strong>{data.school_name}</strong> le{" "}
                {new Date(data.issued_at).toLocaleDateString("fr-FR", { dateStyle: "long" })} :{" "}
                <strong>{data.student}</strong> est inscrit(e) en {data.class_name} pour l&apos;année scolaire{" "}
                {data.school_year}.
              </p>
            </>
          ) : (
            <>
              <ShieldX size={40} className="verify-ko" aria-hidden="true" />
              <h2>Certificat annulé</h2>
              <p>Ce certificat de scolarité a été annulé par l&apos;établissement et n&apos;est plus valable.</p>
            </>
          )
        ) : data ? (
          <>
            <ShieldCheck size={40} className="verify-ok" aria-hidden="true" />
            <h2>Certificat authentique</h2>
            <p>
              Délivré par <strong>{data.school_name}</strong> à <strong>{data.student}</strong> pour « {data.badge} »
              dans le cours {data.course}, le{" "}
              {new Date(data.awarded_at).toLocaleDateString("fr-FR", { dateStyle: "long" })}.
            </p>
          </>
        ) : (
          <>
            <ShieldX size={40} className="verify-ko" aria-hidden="true" />
            <h2>Certificat introuvable</h2>
            <p>Ce code ne correspond à aucun certificat délivré. Vérifiez l'adresse ou contactez l'établissement.</p>
          </>
        )}
      </div>
    </AuthLayout>
  );
}
