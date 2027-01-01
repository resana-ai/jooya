"use client";

import { Button } from "@resana/ui/button";
import { Field } from "@resana/ui/field";
import { Textarea } from "@resana/ui/input";
import { RefineText } from "@resana/ui/refine";
import { SectionTitle } from "@resana/ui/section-title";
import { toast } from "@resana/ui/toast";
import { MessageCircleQuestion, Plus, Trash2 } from "lucide-react";
import { unstable_rethrow } from "next/navigation";
import { useLocale, useTranslations } from "next-intl";
import { type Dispatch, type SetStateAction, useRef, useState } from "react";
import { Working } from "@/components/working";
import { addQuestions, askQuestions, removeQuestion } from "@/lib/mutations";
import type { Answer } from "./letter-decision";

const MOST = 10;

/** The questions of the employer's form. Each answer is read, changed and approved on its own. */
export function Answers({ id, answers, onChange, onStale, onRemovalUnknown, modelEnabled, language, facts, disabled, busy, start }: {
  id: string;
  answers: Answer[];
  onChange: Dispatch<SetStateAction<Answer[]>>;
  language: "fa" | "en";
  facts: string[] | null;
  disabled: boolean;
  modelEnabled: boolean;
  onStale: () => void;
  onRemovalUnknown: () => void;
  busy: boolean;
  start: (action: () => Promise<void>) => void;
}) {
  const t = useTranslations("answers");
  const locale = useLocale() === "en" ? "en" : "fa";
  const [questions, setQuestions] = useState("");
  const [removing, setRemoving] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<"manual" | "silent" | null>(null);
  const accepted = useRef(new Map<string, { prior: Answer; text: string }>());
  const asked = [...new Set(questions.split("\n").map((q) => q.trim().replace(/\s+/g, " ")).filter(Boolean))];
  const total = new Set([...answers.map((a) => a.question), ...asked]).size;
  const invalid = total > MOST || asked.some((q) => q.length < 3 || q.length > 300);
  const set = (one: string, change: Partial<Answer>) => onChange((current) => current.map((a) => (a.id === one ? { ...a, ...change } : a)));
  const fail = (error: { title: string; detail?: string | null }) => toast({ title: error.title, description: error.detail ?? undefined, tone: "danger" });
  function remove(answerId: string) {
    // A successful removal drops this row. Keep it available to copy, but don't
    // accept edits which would disappear when the pending response arrives.
    setRemoving(answerId);
    start(async () => {
      try {
        const result = await removeQuestion(id, answerId);
        if (result.ok) {
          accepted.current.delete(answerId);
          onChange((current) => current.filter((other) => other.id !== answerId));
        } else if (result.error.status === 404 || result.error.status === 409) onStale();
        else if (result.error.status === 408 || result.error.status >= 500) onRemovalUnknown();
        else fail(result.error);
      } catch (error) {
        unstable_rethrow(error);
        onRemovalUnknown();
      } finally {
        setRemoving(null);
      }
    });
  }
  const request = (requested: string[], mode: "manual" | "suggest" | "retry") =>
    start(async () => {
      try {
        setFeedback(null);
        const result = mode === "manual"
          ? await addQuestions(id, requested)
          : await askQuestions(id, requested, language);
        if (!result.ok) {
          if (result.error.status === 409) onStale();
          else if (mode === "manual" && [404, 405].includes(result.error.status)) fail({ title: t("manualUnavailable") });
          else fail(result.error);
          return;
        }
        const proposed = result.data?.answers;
        if (!proposed) {
          fail({ title: t("noResult") });
          return;
        }
        // A removed or replaced question in another tab may still have local edits.
        // Leave the whole review available to copy and ask for the latest version.
        const fresh = new Map(proposed.map((a) => [a.id, a]));
        if (fresh.size !== proposed.length || answers.some((a) => fresh.get(a.id)?.question !== a.question)
          || requested.some((question) => !proposed.some((a) => a.question === question))) {
          onStale();
          return;
        }
        const atRequest = new Map(answers.map((a) => [a.id, a]));
        if (mode === "manual" && (result.data?.model_answered !== false ||
          proposed.some((a) => !atRequest.has(a.id) && (a.by !== "person" || a.answer?.trim() || a.send)))) {
          onStale();
          return;
        }
        onChange((current) => {
          const mine = new Map(current.map((a) => [a.id, a]));
          return proposed.map((a) => {
            const earlier = mine.get(a.id);
            if (!earlier) return { ...a, send: false };
            // Each edit or checkbox change creates a new row object. Even
            // typing and then clearing an answer counts as an edit.
            if (mode === "manual" || earlier !== atRequest.get(a.id) || earlier.answer?.trim() ||
                !requested.includes(a.question) || !a.answer?.trim()) return earlier;
            return { ...a, send: false };
          });
        });
        if (mode === "manual") setFeedback("manual");
        else if (result.data?.model_answered === false) setFeedback("silent");
        if (mode !== "retry") setQuestions("");
      } catch (error) {
        unstable_rethrow(error);
        fail({ title: t("noResult") });
      }
    });
  return (
    <section className="grid gap-4 rounded-card border border-line bg-surface p-5 sm:p-6" aria-labelledby="answers-title">
      <div>
        <SectionTitle id="answers-title" className="font-semibold">
          {t("title")}
        </SectionTitle>
        <p className="mt-1 text-sm text-muted">{t("body")}</p>
      </div>
      {answers.length ? (
        <ul className="grid gap-5">
          {answers.map((a) => (
            <li key={a.id} className="grid gap-2">
              <Field label={<bdi className="wrap-anywhere">{a.question}</bdi>} hint={t(a.answer?.trim() ? `by.${a.by ?? "person"}` : "yourself")}>
                <Textarea dir="auto" rows={3} maxLength={1000} value={a.answer ?? ""} readOnly={disabled || removing === a.id} onChange={(event) => set(a.id, { answer: event.target.value, by: "person", ...(event.target.value.trim() ? {} : { send: false }) })} />
              </Field>
              {modelEnabled && !disabled && !a.answer?.trim() ? (
                <Button
                  type="button"
                  variant="outline"
                  aria-label={t("retry") + " " + a.question}
                  className="h-auto min-h-[44px] max-w-full justify-self-start whitespace-normal"
                  disabled={busy}
                  onClick={(event) => {
                    event.currentTarget.closest("li")?.querySelector("textarea")?.focus();
                    request([a.question], "retry");
                  }}
                >
                  {t("retry")}
                </Button>
              ) : null}
              {modelEnabled && !disabled && removing !== a.id && facts && a.answer?.trim() ? (
                <RefineText product="jooya" surface="answer" locale={locale} read={() => a.answer ?? ""} write={(answer) => {
                  if (!answer.trim() || answer.length > 1000) {
                    fail({ title: t("invalidSuggestion") });
                    return false;
                  }
                  const previous = accepted.current.get(a.id);
                  if (previous?.text === a.answer && previous.prior.answer === answer) {
                    accepted.current.delete(a.id);
                    set(a.id, { answer, by: previous.prior.by, send: false });
                  } else if (answer !== a.answer) {
                    accepted.current.set(a.id, { prior: a, text: answer });
                    set(a.id, { answer, by: "model", send: false });
                  }
                }} field={`Answer to an employer's question: ${a.question}`} facts={{ about_me: facts }} actions={["clearer", "shorten", "formal", "fix"]} />
              ) : null}
              <div className="flex flex-wrap items-center justify-between gap-2">
                <label className="inline-flex min-h-[44px] items-center gap-2 text-sm">
                  <input type="checkbox" checked={a.send ?? false} disabled={disabled || removing === a.id || !a.answer?.trim()} onChange={(event) => set(a.id, { send: event.target.checked })} className="size-4 accent-[var(--fg)]" />
                  {t("send")}
                </label>
                <Button
                  variant="ghost"
                  size="sm"
                  className="min-h-[44px]"
                  disabled={disabled || busy}
                  onClick={() => remove(a.id)}
                >
                  <Trash2 aria-hidden /> {t("remove")}
                </Button>
              </div>
            </li>
          ))}
        </ul>
      ) : null}
      {answers.length < MOST ? (
        <div className="grid gap-3">
          <Field label={t("questions")} hint={t("questionsHint")}>
            <Textarea name="questions" dir="auto" rows={2} maxLength={3000} value={questions} onChange={(event) => setQuestions(event.target.value)} readOnly={disabled || busy} />
          </Field>
          {invalid ? <p role="status" className="text-sm text-muted">{t("invalidQuestions")}</p> : null}
          <div className="flex min-w-0 flex-wrap gap-2">
            <Button type="button" variant="outline" disabled={disabled || busy || !asked.length || invalid} onClick={() => request(asked, "manual")} className="h-auto min-h-[44px] max-w-full whitespace-normal">
              <Plus aria-hidden /> {t("addManually")}
            </Button>
            {modelEnabled ? (
              <Button type="button" variant="outline" disabled={disabled || busy || !asked.length || invalid} onClick={() => request(asked, "suggest")} className="h-auto min-h-[44px] max-w-full whitespace-normal">
                <MessageCircleQuestion aria-hidden /> {t("ask")}
              </Button>
            ) : null}
          </div>
        </div>
      ) : null}
      <Working on={busy} />
      <p role="status" className="text-sm text-muted">
        {feedback === "manual" ? t("manual") : modelEnabled && feedback === "silent" ? t("silent") : null}
      </p>
    </section>
  );
}
