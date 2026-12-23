"use client";

import { Bot, SendHorizontal, Sparkles, Trash2, X } from "lucide-react";
import Link from "next/link";
import { Fragment, useEffect, useRef, useState, useTransition, type FormEvent, type KeyboardEvent } from "react";

import type { Role } from "@/lib/session";

import { askAssistant, type ChatMessage } from "./assistant-actions";

const STORAGE = "edusecure_assistant";
const MAX_HISTORY = 19; // le serveur accepte 20 messages ; on garde la place de la nouvelle question

const SUGGESTIONS: Record<Role, string[]> = {
  PARENT: [
    "Comment obtenir un certificat de scolarité ?",
    "Combien me reste-t-il à payer ?",
    "Comment justifier une absence ?",
  ],
  STUDENT: [
    "Quel est mon prochain cours ?",
    "Où trouver mes devoirs ?",
    "Comment obtenir un certificat de scolarité ?",
  ],
  TEACHER: ["Quelles évaluations me reste-t-il à noter ?", "Comment saisir une absence ?", "Comment créer un quiz ?"],
  DIRECTION: [
    "Comment créer des frais de scolarité ?",
    "Comment importer des élèves ?",
    "Comment délivrer un certificat ?",
  ],
  ADMIN: ["Comment créer un compte ?", "Comment faire une sauvegarde ?", "Comment créer des frais de scolarité ?"],
};

/** Transforme « (/paiements) » en lien vers la page, le reste en texte simple. */
function Reply({ text, onNavigate }: { text: string; onNavigate: () => void }) {
  const parts = text.split(/\((\/[\w\-/]*)\)/g);
  return (
    <>
      {parts.map((part, i) =>
        i % 2 === 1 ? (
          <Fragment key={i}>
            (
            <Link href={part} onClick={onNavigate}>
              {part}
            </Link>
            )
          </Fragment>
        ) : (
          <Fragment key={i}>{part}</Fragment>
        ),
      )}
    </>
  );
}

export function Assistant({ role, firstName, username }: { role: Role; firstName: string; username: string }) {
  // Une conversation par compte : un autre utilisateur du même navigateur ne la voit pas.
  const key = `${STORAGE}:${username}`;
  const [open, setOpen] = useState(false);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [draft, setDraft] = useState("");
  const [error, setError] = useState("");
  const [pending, startTransition] = useTransition();
  const input = useRef<HTMLTextAreaElement>(null);
  const list = useRef<HTMLDivElement>(null);
  const toggle = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    try {
      const saved = JSON.parse(sessionStorage.getItem(key) ?? "[]");
      if (Array.isArray(saved)) setMessages(saved);
    } catch {
      /* conversation illisible : on repart de zéro */
    }
  }, [key]);
  useEffect(() => {
    sessionStorage.setItem(key, JSON.stringify(messages));
    list.current?.scrollTo({ top: list.current.scrollHeight, behavior: "smooth" });
  }, [key, messages, pending]);
  useEffect(() => {
    if (open) input.current?.focus();
  }, [open]);

  function close() {
    setOpen(false);
    requestAnimationFrame(() => toggle.current?.focus());
  }

  function send(question: string) {
    const text = question.trim();
    if (!text || pending) return;
    let history = [...messages, { role: "user" as const, content: text }];
    if (history.length > MAX_HISTORY) {
      history = history.slice(-MAX_HISTORY);
      if (history[0].role !== "user") history = history.slice(1);
    }
    setMessages(history);
    setDraft("");
    setError("");
    startTransition(async () => {
      const result = await askAssistant(history).catch(() => ({ error: "Le serveur est injoignable." }));
      if ("reply" in result) setMessages([...history, { role: "assistant", content: result.reply }]);
      else {
        // La question non traitée est retirée, et remise dans le champ pour réessayer.
        setMessages(history.slice(0, -1));
        setDraft(text);
        setError(result.error);
      }
    });
  }

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    send(draft);
  }

  function onKeyDown(e: KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault();
      send(draft);
    }
  }

  return (
    <>
      <button
        ref={toggle}
        type="button"
        className="assistant-toggle"
        aria-expanded={open}
        aria-controls="assistant-panel"
        onClick={() => (open ? close() : setOpen(true))}
      >
        {open ? <X size={22} aria-hidden="true" /> : <Sparkles size={22} aria-hidden="true" />}
        <span>{open ? "Fermer" : "Assistant"}</span>
      </button>
      {open && (
        <section
          id="assistant-panel"
          className="assistant-panel"
          role="dialog"
          aria-labelledby="assistant-title"
          onKeyDown={(e) => e.key === "Escape" && close()}
        >
          <header>
            <span className="assistant-avatar" aria-hidden="true">
              <Bot size={20} />
            </span>
            <div>
              <h2 id="assistant-title">Assistant EduSecure</h2>
              <p>Réponses générées par une IA, à vérifier.</p>
            </div>
            {messages.length > 0 && (
              <button
                type="button"
                className="assistant-icon"
                onClick={() => {
                  setMessages([]);
                  setError("");
                  input.current?.focus();
                }}
                aria-label="Effacer la conversation"
                title="Effacer la conversation"
              >
                <Trash2 size={17} aria-hidden="true" />
              </button>
            )}
            <button type="button" className="assistant-icon" onClick={close} aria-label="Fermer l'assistant">
              <X size={18} aria-hidden="true" />
            </button>
          </header>
          <div className="assistant-messages" ref={list} aria-live="polite">
            {messages.length === 0 ? (
              <div className="assistant-welcome">
                <p>
                  Bonjour {firstName} ! Je réponds à vos questions sur EduSecure : où trouver une information, comment
                  faire une démarche…
                </p>
                <ul>
                  {SUGGESTIONS[role].map((s) => (
                    <li key={s}>
                      <button type="button" onClick={() => send(s)}>
                        {s}
                      </button>
                    </li>
                  ))}
                </ul>
              </div>
            ) : (
              messages.map((m, i) => (
                <p key={i} className={`assistant-msg is-${m.role}`}>
                  <span className="sr-only">{m.role === "user" ? "Vous : " : "Assistant : "}</span>
                  {m.role === "assistant" ? (
                    <Reply
                      text={m.content}
                      onNavigate={() => {
                        // Sur téléphone, le panneau couvre la page : on le ferme pour la montrer.
                        if (window.matchMedia("(max-width: 640px)").matches) setOpen(false);
                      }}
                    />
                  ) : (
                    m.content
                  )}
                </p>
              ))
            )}
            {pending && (
              <p className="assistant-msg is-assistant is-typing">
                <span className="sr-only">L&apos;assistant écrit…</span>
                <span aria-hidden="true" />
                <span aria-hidden="true" />
                <span aria-hidden="true" />
              </p>
            )}
          </div>
          {error && (
            <p className="assistant-error" role="alert">
              {error}
            </p>
          )}
          <form onSubmit={onSubmit}>
            <label htmlFor="assistant-input" className="sr-only">
              Votre question
            </label>
            <textarea
              id="assistant-input"
              ref={input}
              rows={1}
              maxLength={2000}
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              onKeyDown={onKeyDown}
              placeholder="Posez votre question…"
            />
            <button type="submit" disabled={pending || !draft.trim()} aria-label="Envoyer">
              <SendHorizontal size={18} aria-hidden="true" />
            </button>
          </form>
        </section>
      )}
    </>
  );
}
