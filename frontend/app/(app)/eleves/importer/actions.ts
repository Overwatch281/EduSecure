"use server";

import { revalidatePath } from "next/cache";

import { apiUpload } from "@/lib/api";

export type ImportRow = {
  row: number;
  action: "create" | "update";
  registration_number: string;
  name: string;
  birth_date: string;
  sex: string;
  class_name: string;
};
export type ImportResult = {
  created: number;
  updated: number;
  errors: { row: number; message: string }[];
  rows: ImportRow[];
  saved: boolean;
};
export type ImportState = { error?: string; result?: ImportResult; fileName?: string };

/** Vérifie (mode « check ») ou importe (mode « import ») un fichier d'élèves. */
export async function importStudents(_state: ImportState, form: FormData): Promise<ImportState> {
  const file = form.get("file");
  if (!(file instanceof File) || file.size === 0) return { error: "Choisissez un fichier CSV ou Excel." };
  const body = new FormData();
  body.append("file", file);
  body.append("update", form.get("update") ? "1" : "0");
  body.append("commit", form.get("mode") === "import" ? "1" : "0");
  const result = await apiUpload("students/import/", body);
  if (!result.ok) return { error: result.error, fileName: file.name };
  const data = result.data as unknown as ImportResult;
  if (data.saved) revalidatePath("/eleves");
  return { result: data, fileName: file.name };
}
