import { LoginForm } from "./LoginForm";

const NOTICES: Record<string, string> = {
  inactivite: "Vous avez été déconnecté après une période d'inactivité.",
  reinitialise: "Mot de passe modifié. Connectez-vous avec le nouveau.",
  appareils: "Tous vos appareils ont été déconnectés.",
};

export default async function LoginPage({ searchParams }: { searchParams: Promise<{ raison?: string }> }) {
  const { raison } = await searchParams;
  return (
    <div className="login">
      <LoginForm notice={raison ? NOTICES[raison] : undefined} />
    </div>
  );
}
