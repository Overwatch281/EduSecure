import Link from "next/link";

import { AuthLayout } from "@/components/AuthLayout";

import { ResetForm } from "./ResetForm";

export default async function ResetPasswordPage({
  searchParams,
}: {
  searchParams: Promise<{ uid?: string; token?: string }>;
}) {
  const { uid = "", token = "" } = await searchParams;
  const valid = /^[\w-]{1,40}$/.test(uid) && /^[\w-]{1,100}$/.test(token);
  return (
    <AuthLayout>
      {valid ? (
        <ResetForm uid={uid} token={token} />
      ) : (
        <div className="card">
          <p className="error">Ce lien est incomplet. Ouvrez le lien reçu par e-mail ou faites une nouvelle demande.</p>
          <Link href="/mot-de-passe-oublie">Mot de passe oublié</Link>
        </div>
      )}
    </AuthLayout>
  );
}
