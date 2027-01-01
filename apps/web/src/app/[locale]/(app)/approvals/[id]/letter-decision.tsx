"use client";

import { Alert } from "@resana/ui/alert";
import { Button } from "@resana/ui/button";
import { Field } from "@resana/ui/field";
import { Textarea } from "@resana/ui/input";
import { RefineText } from "@resana/ui/refine";
import { NativeSelect } from "@resana/ui/select";
import { toast } from "@resana/ui/toast";
import { Send, Sparkles, Undo2, X } from "lucide-react";
import { unstable_rethrow } from "next/navigation";
import { useLocale, useTranslations } from "next-intl";
import { useEffect, useRef, useState, useTransition } from "react";
import { ActionButton } from "@/components/action-form";
import { Working } from "@/components/working";
import type { components } from "@/lib/api/schema";
import { CANCEL_HOURS } from "@/lib/approval-decision";
import { formatter } from "@/lib/format";
import { decide, draftLetter } from "@/lib/mutations";
import { kitText } from "@/lib/view";
import { Answers } from "./answers";
import { FactComposer } from "./fact-composer";

const LIMIT = 2000;

type Source = "rewritten" | "factSource" | "polishedOpening" | "editedSource" | "refinedSource" | null;
export type Answer = components["schemas"]["Answer"];

export interface LetterDecisionProps {
  id: string;
  /** Names this recipient and text; the API refuses a yes to another one. */
  confirm: string;
  letter: string;
  employer: string;
  role?: string;
  modelEnabled?: boolean;
  kind: "application" | "followup";
  direct: boolean;
  resume?: { id: string; filename: string; created_at: string } | null;
  resumeUrl?: string;
  paused: boolean;
  answers?: Answer[];
  /** Owned statements used in this package. Available even when Copilot is disabled. */
  evidence?: string[];
  /** What the person has said about themselves; with it Resana's refiner is offered. */
  facts?: string[] | null;
}

/** The text as it would be sent, and the decision about it. Nothing leaves before the confirmation. */
export function LetterDecision({ id, confirm, letter, employer, role, modelEnabled = true, kind, direct, resume, resumeUrl, paused, answers: given = [], facts = null, evidence = [] }: LetterDecisionProps) {
  const t = useTranslations("approvals");
  const f = formatter(useLocale());
  const [text, setText] = useState(letter);
  const [answers, setAnswers] = useState<Answer[]>(given);
  const [source, setSource] = useState<Source>(null);
  const [previous, setPrevious] = useState<{ text: string; source: Source } | null>(null);
  const [incomplete, setIncomplete] = useState(false);
  const applyDraft = (value: string, from: Source) => {
    setPrevious({ text, source });
    setText(value);
    setSource(from);
    setIncomplete(false);
  };
  const undo = () => {
    if (previous === null) return;
    setText(previous.text);
    setSource(previous.source);
    setIncomplete(false);
    setPrevious(null);
  };
  const acceptAI = (next: string, origin: "rewritten" | "refinedSource"): void | false => {
    // The refiner calls write a second time when undoing an accepted proposal.
    if (origin === "refinedSource" && source === origin && previous?.text === next) {
      undo();
      return;
    }
    if (next.length > LIMIT || !next.trim()) {
      toast({ title: t(next.length > LIMIT ? "draftTooLong" : "rewriteIncomplete"), tone: "warning" });
      return false;
    }
    if (next !== text) applyDraft(next, origin);
  };
  const [language, setLanguage] = useState<"fa" | "en">(/[؀-ۿ]/.test(letter) ? "fa" : "en");
  const [hours, setHours] = useState("");
  const [outcome, setOutcome] = useState<"unknown" | "conflict" | "stale" | "removalUnknown" | null>(null);
  const check = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    if (outcome) check.current?.focus();
  }, [outcome]);
  const version = resume ? t("resumeVersion", { name: resume.filename, at: f.dateTime(resume.created_at) }) : t(resume === null ? "noResume" : "resumeOffline");
  const submit = async (form: FormData) => {
    try {
      const result = await decide(form);
      if (!result.ok && (result.error.status === 409 || result.error.status >= 500)) {
        setOutcome(result.error.status === 409 ? "conflict" : "unknown");
        return { ...result, error: { ...result.error, handledInline: true } };
      }
      return result;
    } catch (error) {
      unstable_rethrow(error);
      setOutcome("unknown");
      return { ok: false as const, error: { title: t("checkStatus"), status: 504, handledInline: true } };
    }
  };
  const [writing, start] = useTransition();
  const [updatingAnswers, startAnswers] = useTransition();
  const changed = text.trim() !== letter.trim();
  const chosen = answers.filter((answer) => answer.send && answer.answer?.trim());
  const size = kitText(text, answers.map((a) => ({ question: a.question, answer: a.answer ?? "", send: a.send ?? false }))).length;
  const long = direct && size > LIMIT;
  const rewrite = () =>
    start(async () => {
      const form = new FormData();
      form.set("id", id);
      form.set("language", language);
      setIncomplete(false);
      try {
        const result = await draftLetter(form);
        if (result.ok && result.data) acceptAI(result.data.letter, "rewritten");
        else if (!result.ok && result.error.status === 409) setOutcome("stale");
        else if (!result.ok && result.error.status < 500) {
          toast({ title: result.error.title, description: result.error.detail ?? undefined, tone: "danger" });
        } else setIncomplete(true);
      } catch (error) {
        unstable_rethrow(error);
        setIncomplete(true);
      }
    });
  const sends = direct ? (hours ? t("confirmLater", { employer, hours: f.number(Number(hours)) }) : t("confirmNow", { employer })) : t(kind === "followup" ? "confirmFollowup" : "confirmAssisted");
  const with_ = kind === "application" && answers.length ? ` ${t("confirmAnswers", { n: chosen.length })}` : "";
  const label = t(kind === "followup" ? "followup" : "letter");
  return (
    <div className="grid gap-5">
      <section className="grid gap-4 rounded-card border border-line bg-surface p-5 sm:p-6" aria-label={label}>
        <Field label={label} hint={t("count", { n: f.number(text.length), max: f.number(LIMIT) })}>
          <Textarea name="letter" dir="auto" rows={14} maxLength={LIMIT} value={text} onChange={(event) => {
            setText(event.target.value);
            setSource("editedSource");
            setIncomplete(false);
          }} readOnly={!!outcome} disabled={writing} className="leading-8" />
        </Field>
        {modelEnabled && facts && !writing && !paused && !outcome ? (
          <RefineText
            product="jooya"
            surface="letter"
            locale={f.locale}
            read={() => text}
            write={(next) => acceptAI(next, "refinedSource")}
            field={kind === "followup" ? "Follow-up message to an employer" : "Cover letter of a job application"}
            facts={{ about_me: facts }}
            actions={["clearer", "shorten", "formal", "friendly", "fix"]}
          />
        ) : null}
        {kind === "application" && !outcome ? (
          <div className="flex flex-wrap items-center gap-2">
            <NativeSelect disabled={writing || paused || updatingAnswers} aria-label={t("language")} value={language} onChange={(event) => setLanguage(event.target.value === "en" ? "en" : "fa")} className="w-auto">
              <option value="fa">{t("fa")}</option>
              <option value="en">{t("en")}</option>
            </NativeSelect>
            {modelEnabled ? (
              <Button variant="outline" loading={writing} disabled={paused || updatingAnswers} onClick={rewrite}>
                <Sparkles aria-hidden /> {t("rewrite")}
              </Button>
            ) : null}
            <FactComposer
              key={id}
              facts={evidence}
              language={language}
              role={role}
              employer={employer}
              allowRefine={modelEnabled && facts !== null}
              limit={LIMIT}
              disabled={paused || writing || updatingAnswers}
              onUse={(next, assisted) => applyDraft(next, assisted ? "polishedOpening" : "factSource")}
            />
            {previous === null ? null : (
              <Button
                variant="ghost"
                disabled={writing}
                onClick={undo}
              >
                <Undo2 aria-hidden /> {t("undo")}
              </Button>
            )}
          </div>
        ) : null}
        <Working on={writing} />
        {incomplete ? <Alert tone="warning" role="alert">{t("rewriteIncomplete")}</Alert> : null}
        {source ? <p role="status" className="text-sm text-muted">{t(source)}</p> : null}
      </section>
      {kind === "application" ? <Answers id={id} answers={answers} onChange={setAnswers} onStale={() => setOutcome("stale")} onRemovalUnknown={() => setOutcome("removalUnknown")} modelEnabled={modelEnabled} start={startAnswers} busy={updatingAnswers} language={language} facts={facts} disabled={paused || writing || !!outcome} /> : null}
      <section className="grid gap-4 rounded-card border border-line bg-surface p-5 sm:p-6" aria-label={t("decision")}>
        {direct ? (
          <div className="grid gap-2 text-sm">
            <span className="font-medium">{t("shareResume")}</span>
            <bdi className="wrap-anywhere" role="status">{version}</bdi>
            {resumeUrl ? <a href={resumeUrl} target="_blank" rel="noopener noreferrer" className="justify-self-start underline underline-offset-4">{t("reviewResume")}</a> : null}
          </div>
        ) : null}
        {direct ? (
          <Field label={t("window")} hint={t("windowHint")}>
            <NativeSelect name="hours" disabled={!!outcome} value={hours} onChange={(event) => setHours(event.target.value)}>
              <option value="">{t("sendNow")}</option>
              {CANCEL_HOURS.map((n) => (
                <option key={n} value={n}>
                  {t("afterHours", { n: f.number(n) })}
                </option>
              ))}
            </NativeSelect>
          </Field>
        ) : null}
        {answers.length && kind === "application" ? <p className="text-sm text-muted">{t(long ? "tooLong" : "together", { n: f.number(size), max: f.number(LIMIT) })}</p> : null}
        {outcome ? (
          <Alert tone="warning" title={t(outcome === "unknown" ? "checkStatus" : "reviewChanged")}>
            <p>{t(outcome === "removalUnknown" ? "removalUnknownBody" : outcome === "stale" ? "draftChangedBody" : outcome === "conflict" ? "reviewChangedBody" : "checkBody")}</p>
            <Button className="mt-3" ref={check} variant="outline" onClick={() => window.location.reload()}>{t("checkButton")}</Button>
          </Alert>
        ) : <div className="flex flex-wrap gap-2">
          <ActionButton
            action={submit}
            fields={{
              id,
              confirm,
              decision: "approved",
              review: direct ? "direct" : kind === "application" ? "assisted" : "followup",
              hours: direct ? hours : "",
              ...(direct ? { resumeVersion: resume?.id ?? "" } : {}),
              letter: changed ? text : "",
              answers: kind === "application" ? JSON.stringify(Object.fromEntries(chosen.map((a) => [a.id, a.answer]))) : "",
            }}
            disabled={paused || writing || updatingAnswers || long || !text.trim() || (direct && resume === undefined)}
            confirm={{ title: t(kind === "followup" ? "confirmFollowupTitle" : "confirmTitle"), description: direct ? (
              <>
                {sends + with_}
                <span className="mt-2 block">{t("consentDetails")}</span>
                <bdi className="mt-2 block wrap-anywhere">{version}</bdi>
                <span dir="auto" tabIndex={0} className="mt-3 block max-h-[28dvh] overflow-y-auto rounded-control border border-line p-3 whitespace-pre-wrap wrap-anywhere">
                  {kitText(text, chosen.map(a => ({ question: a.question, answer: a.answer ?? "", send: true })))}
                </span>
              </>
            ) : sends + with_, label: t(direct ? "approveSend" : "approve") }}
          >
            <Send aria-hidden /> {t(direct ? "approveSend" : "approve")}
          </ActionButton>
          <ActionButton action={submit} fields={{ id, decision: "rejected" }} variant="outline" disabled={writing || updatingAnswers} confirm={{ title: t("reject"), description: t(kind === "followup" ? "rejectFollowup" : "rejectBody", { employer }), label: t("reject"), tone: "danger" }}>
            <X aria-hidden /> {t("reject")}
          </ActionButton>
        </div>}
        {paused ? <p className="text-sm text-muted">{t("paused")}</p> : null}
      </section>
    </div>
  );
}
