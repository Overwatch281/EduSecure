import { apiGet, getMe, type Page } from "@/lib/api";
import { ROLE_LABELS } from "@/lib/session";

export default async function DashboardPage() {
  const [me, students, classes] = await Promise.all([
    getMe(),
    apiGet<Page<unknown>>("students/"),
    apiGet<Page<unknown>>("classes/"),
  ]);

  return (
    <>
      <h1>Bonjour {me.first_name || me.username}</h1>
      <p className="muted">Connecté en tant que {ROLE_LABELS[me.role]}.</p>
      <div className="cards">
        <div className="card">
          <div className="stat">{students.count}</div>
          <div className="muted">élèves visibles</div>
        </div>
        <div className="card">
          <div className="stat">{classes.count}</div>
          <div className="muted">classes visibles</div>
        </div>
      </div>
    </>
  );
}
