import { notFound } from "next/navigation";

import { apiGet, ApiError, type Page } from "@/lib/api";

type AuditEntry = {
  id: number;
  timestamp: string;
  username: string;
  action_label: string;
  target_repr: string;
  ip_address: string | null;
};

export default async function AuditPage() {
  let data: Page<AuditEntry>;
  try {
    data = await apiGet<Page<AuditEntry>>("audit-logs/");
  } catch (error) {
    if (error instanceof ApiError && error.status === 403) notFound();
    throw error;
  }

  return (
    <>
      <h1>Journal d&apos;audit</h1>
      <p className="muted">Les 50 dernières actions enregistrées. Ce journal ne peut pas être modifié.</p>
      <table>
        <thead>
          <tr>
            <th>Date</th>
            <th>Utilisateur</th>
            <th>Action</th>
            <th>Élément</th>
            <th>Adresse IP</th>
          </tr>
        </thead>
        <tbody>
          {data.results.map((e) => (
            <tr key={e.id}>
              <td>{new Date(e.timestamp).toLocaleString("fr-FR")}</td>
              <td>{e.username || "—"}</td>
              <td>{e.action_label}</td>
              <td>{e.target_repr || "—"}</td>
              <td>{e.ip_address ?? "—"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </>
  );
}
