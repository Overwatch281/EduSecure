"use client";

import { X } from "lucide-react";
import { useEffect, useId, useState } from "react";

import type { Contact } from "@/lib/messages";

/** Choix des destinataires : recherche par nom (ou nom de l'enfant, ou classe), puis ajout à la liste. */
export function RecipientPicker({
  initial,
  search,
  placeholder = "Nom, prénom, nom de l'élève ou classe",
}: {
  initial: Contact[];
  placeholder?: string;
  search: (query: string) => Promise<Contact[]>;
}) {
  const [selected, setSelected] = useState<Contact[]>(initial);
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<Contact[]>([]);
  const [searching, setSearching] = useState(false);
  const listId = useId();

  useEffect(() => {
    const q = query.trim();
    if (q.length < 2) {
      setResults([]);
      return;
    }
    let live = true;
    setSearching(true);
    const timer = setTimeout(async () => {
      const found = await search(q).catch(() => []);
      if (live) {
        setResults(found);
        setSearching(false);
      }
    }, 250);
    return () => {
      live = false;
      clearTimeout(timer);
    };
  }, [query, search]);

  const chosen = new Set(selected.map((c) => c.id));
  const options = results.filter((c) => !chosen.has(c.id));

  return (
    <fieldset className="recipient-picker">
      <legend>Destinataires</legend>
      {selected.length > 0 && (
        <ul className="chips" aria-label="Destinataires choisis">
          {selected.map((c) => (
            <li key={c.id} className="chip">
              <input type="hidden" name="recipients" value={c.id} />
              {c.label}
              <button
                type="button"
                className="link"
                aria-label={`Retirer ${c.label}`}
                onClick={() => setSelected(selected.filter((s) => s.id !== c.id))}
              >
                <X size={14} aria-hidden="true" />
              </button>
            </li>
          ))}
        </ul>
      )}
      <label>
        Rechercher un destinataire
        <input
          type="search"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder={placeholder}
          aria-controls={listId}
          autoComplete="off"
        />
      </label>
      <div id={listId} aria-live="polite">
        {query.trim().length >= 2 && !searching && options.length === 0 && (
          <p className="muted">Aucun destinataire trouvé parmi les personnes à qui vous pouvez écrire.</p>
        )}
        {options.length > 0 && (
          <ul className="contact-results">
            {options.map((c) => (
              <li key={c.id}>
                <button
                  type="button"
                  className="secondary"
                  onClick={() => {
                    setSelected([...selected, c]);
                    setQuery("");
                  }}
                >
                  + {c.label}
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>
    </fieldset>
  );
}
