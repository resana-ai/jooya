"use client";

import { Button } from "@resana/ui/button";
import { Dialog, DialogClose, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle, DialogTrigger } from "@resana/ui/dialog";
import { Field } from "@resana/ui/field";
import { Input, Textarea } from "@resana/ui/input";
import { RefineText } from "@resana/ui/refine";
import { ListChecks } from "lucide-react";
import { useTranslations } from "next-intl";
import { useState } from "react";

const template = {
  en: {
    greeting: "Dear hiring team,",
    opening: "I would like to apply for this position. Here is the experience I would like to highlight.",
    ending: "I would welcome a chance to talk about the role.",
    closing: "Kind regards",
  },
  fa: {
    greeting: "با سلام و احترام،",
    opening: "برای این موقعیت شغلی درخواست می‌دهم. مایلم به این بخش از سوابقم اشاره کنم.",
    ending: "خوشحال می‌شوم فرصتی برای گفت‌وگو دربارهٔ این نقش داشته باشیم.",
    closing: "با سپاس",
  },
};

interface Props {
  facts: string[];
  language: keyof typeof template;
  role?: string;
  employer?: string;
  allowRefine: boolean;
  limit: number;
  disabled: boolean;
  onUse: (text: string, assisted: boolean) => void;
}

const MAX_LINE = 280;
type Line = { text: string; assisted: boolean; undo?: { text: string; assisted: boolean } };
const blank: Line = { text: "", assisted: false };

// Allow changes to spacing, punctuation and initial capitals. Keep names, terms,
// quantities and negations in their original order. The person can edit by hand.
function sameWords(before: string, after: string) {
  if (!after.trim() || after.length > MAX_LINE || /[\n\r\p{Cc}\p{Bidi_Control}]/u.test(after)) return false;
  const tokens = (line: string) =>
    line.normalize("NFC").replace(/[.,!?:;،؛؟…]+(?=\s|$)/gu, "").trim().split(/\s+/);
  const a = tokens(before);
  const b = tokens(after);
  return a.length === b.length && a.every((word, index) =>
    word === b[index] || ((index === 0 || word === "i") && /^[a-z]+$/.test(word) && b[index] === word.charAt(0).toUpperCase() + word.slice(1)),
  );
}

function safeLabel(value = "") {
  const label = value.trim();
  return /^[\p{L}\p{N}][\p{L}\p{M}\p{N}\u200c ()&+#'-]{0,79}$/u.test(label) ? label : "";
}

/** The optional language check receives just the person's separate opening line. */
export function FactComposer({ facts, language, disabled, role, employer, allowRefine, onUse, limit }: Props) {
  const t = useTranslations("approvals");
  const [selected, setSelected] = useState<string[]>([]);
  const [words, setWords] = useState(template);
  const [named, setNamed] = useState("");
  const [lines, setLines] = useState({ en: blank, fa: blank });
  const [warning, setWarning] = useState<string | null>(null);
  const available = [...new Set(facts.map((f) => f.trim()).filter(Boolean))];
  if (!available.length) return null;
  // The application can refresh while the dialog is open. A removed or edited fact loses its checkmark.
  const picked = available.filter((fact) => selected.includes(fact));
  const { greeting, opening, ending, closing } = words[language];
  const company = safeLabel(employer);
  const job = safeLabel(role);
  const target = job ? [job, company].filter(Boolean).join(" — ") : "";
  const included = !!target && named === target;
  const namedOpening = language === "en"
    ? "I would like to apply for the " + job + " position" + (company ? " at " + company : "") + "."
    : "برای موقعیت شغلی «" + job + "»" + (company ? " در «" + company + "»" : "") + " درخواست می‌دهم.";
  const line = lines[language];
  const preview = [greeting.trim(), included ? namedOpening : opening, line.text.trim(), picked.join("\n"), ending, closing.trim()]
    .filter(Boolean).join("\n\n");
  const updateLine = (value: Line) => {
    setWarning(null);
    setLines((prev) => ({ ...prev, [language]: value }));
  };
  const polish = (text: string): void | false => {
    if (disabled || !allowRefine) return false;
    if (line.undo?.text === text) {
      updateLine(line.undo);
      return;
    }
    if (!sameWords(line.text, text)) {
      setWarning(language);
      return false;
    }
    updateLine({ text, assisted: true, undo: { text: line.text, assisted: line.assisted } });
  };
  const invalid = !greeting.trim() || !closing.trim();
  const tooLong = preview.length > limit;
  const update = (edge: "greeting" | "closing", value: string) =>
    setWords((current) => ({ ...current, [language]: { ...current[language], [edge]: value } }));
  return (
    <Dialog>
      <DialogTrigger asChild>
        <Button type="button" variant="outline" className="h-auto min-h-[44px] max-w-full py-2 whitespace-normal" disabled={disabled}>
          <ListChecks aria-hidden /> {t("fromFacts")}
        </Button>
      </DialogTrigger>
      <DialogContent size="lg" className="flex flex-col overflow-hidden overscroll-contain p-4 sm:p-6 [&>button]:end-2 [&>button]:top-2 [&>button]:size-[44px]">
        <DialogHeader className="mb-3 shrink-0">
          <DialogTitle>{t("fromFacts")}</DialogTitle>
        </DialogHeader>
        <div className="-mx-1 grid min-h-0 min-w-0 gap-4 overflow-y-auto overscroll-contain px-1 pb-1">
          <DialogDescription className="pe-8">{t("factsIntro")}</DialogDescription>
          <fieldset className="grid min-w-0 gap-1">
            <legend className="mb-2 text-sm font-medium">{t("factsChoice")}</legend>
            {available.map((fact) => (
              <label key={fact} className="flex min-h-[44px] cursor-pointer items-center gap-3 rounded-control border border-line px-3 py-2 text-sm has-checked:bg-surface-2">
                <input
                  type="checkbox"
                  checked={selected.includes(fact)}
                  className="size-4 shrink-0 accent-fg"
                  onChange={(event) => setSelected(event.target.checked ? [...picked, fact] : picked.filter((item) => item !== fact))}
                />
                <bdi className="min-w-0 wrap-anywhere">{fact}</bdi>
              </label>
            ))}
          </fieldset>
          {target ? (
            <Button
              type="button"
              variant="outline"
              className="h-auto min-h-[44px] w-full min-w-0 flex-wrap gap-1 whitespace-normal"
              aria-pressed={included}
              disabled={disabled}
              onClick={() => setNamed(included ? "" : target)}
            >
              {t(included ? "removeRole" : "includeRole")}
              <bdi className="min-w-0 max-w-full wrap-anywhere">{target}</bdi>
            </Button>
          ) : null}
          <Field label={t("openingLine")} hint={allowRefine ? t("openingHint") : undefined}>
            <Textarea dir="auto" rows={2} lang={language} value={line.text} maxLength={MAX_LINE}
              disabled={disabled} onChange={(event) => updateLine({ text: event.target.value,
                assisted: line.assisted && !!event.target.value.trim() })} />
          </Field>
          {allowRefine && !disabled && line.text.trim() ? (
            <RefineText key={language} product="jooya" surface="letter" locale={language}
              field={language === "fa" ? "جملهٔ معرفی در نامهٔ درخواست کار" : "Opening line of a job application"}
              actions={["fix"]} read={() => line.text} write={polish} maxLength={MAX_LINE}>
              {t("polishLine")}
            </RefineText>
          ) : null}
          {warning === language ? <p role="alert" className="text-sm text-danger-fg">{t("openingMismatch")}</p> : null}
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label={t("salutation")}>
              <Input dir="auto" value={greeting} maxLength={160} onChange={(event) => update("greeting", event.target.value)} />
            </Field>
            <Field label={t("closingLine")}>
              <Input dir="auto" value={closing} maxLength={160} onChange={(event) => update("closing", event.target.value)} />
            </Field>
          </div>
          {picked.length ? (
            <section aria-label={t("draftPreview")} className="grid min-w-0 gap-1">
              <h3 className="text-sm font-medium">{t("draftPreview")}</h3>
              <p dir={language === "fa" ? "rtl" : "ltr"} lang={language} className="rounded-control bg-surface-2 p-3 text-sm leading-7 whitespace-pre-wrap wrap-anywhere">{preview}</p>
              {tooLong || invalid ? <p role="alert" className="text-sm text-danger-fg">{t(tooLong ? "factTooLong" : "blankEdges")}</p> : null}
            </section>
          ) : <p className="text-sm text-muted">{t("noEvidenceYet")}</p>}
        </div>
        <DialogFooter className="mt-3 shrink-0 flex-row justify-end">
          <DialogClose asChild>
            <Button type="button" variant="outline" className="min-h-[44px] shrink-0">{t("composeCancel")}</Button>
          </DialogClose>
          <DialogClose asChild>
            <Button type="button" className="h-auto min-h-[44px] min-w-0 whitespace-normal" disabled={disabled || !picked.length || tooLong || invalid} onClick={() => onUse(preview, line.assisted)}>
              {t("factPreview")}
            </Button>
          </DialogClose>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
