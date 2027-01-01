"use client";

import { toLatinDigits } from "@resana/ui/format";
import { Save } from "lucide-react";
import { useTranslations } from "next-intl";
import { useState } from "react";
import { readRule, saveRule, tryRule } from "@/lib/mutations";
import { RULE_KINDS, type RuleKind } from "@/lib/view";
import { ActionForm, SubmitButton } from "./action-form";
import { SelectField, TextField } from "./form-field";
import { Sentence, useSentenceDraft } from "./sentence";
import { Trial } from "./trial";

export interface Rule {
  id?: string;
  kind: RuleKind;
  value: string;
}

const EMPTY: Rule = { kind: "text_has", value: "" };
const MODES = ["remote", "hybrid", "on_site"] as const;

/** One rule: from a sentence or from the form, tried on last week's openings before it is saved. */
export function RuleEditor({ rule }: { rule?: Rule }) {
  const t = useTranslations("rules");
  const modes = useTranslations("opportunities");
  const common = useTranslations("common");
  const [proposal, setDraft] = useState<Rule>(EMPTY);
  const draft = rule ?? proposal;
  const sentence = useSentenceDraft();
  const [version, setVersion] = useState(0);
  const { kind } = draft;
  const load = (next: Rule) => {
    setDraft(next);
    setVersion((n) => n + 1);
  };
  return (
    <div className="grid gap-5">
      {rule ? null : <Sentence key={sentence.version} form={sentence} label={t("sentence")} hint={t("sentenceHint")} read={readRule} onRead={(read) => load({ kind: read.kind, value: read.value ?? "" })} />}
      <ActionForm
        key={rule?.value ?? version}
        action={saveRule}
        onEdit={sentence.onEdit}
        success={common("saved")}
        onClearDraft={() => {
          if (rule) return;
          sentence.onSave();
          load(EMPTY);
        }}
        className="grid items-start gap-4 sm:grid-cols-2"
      >
        {rule?.id ? <input type="hidden" name="id" value={rule.id} /> : null}
        {rule ? (
          <input type="hidden" name="kind" value={kind} />
        ) : (
          <SelectField name="kind" label={t("kind")} value={kind} onChange={(event) => setDraft({ kind: event.target.value as RuleKind, value: "" })} options={RULE_KINDS.map((value) => ({ value, label: t(`kinds.${value}`) }))} />
        )}
        {kind === "no_pay" ? null : kind === "mode" ? (
          <SelectField name="mode" field="value" label={t("values.mode")} defaultValue={draft.value || "on_site"} options={MODES.map((value) => ({ value, label: modes(`modes.${value}`) }))} />
        ) : (
          <TextField
            key={kind}
            name="value"
            label={t(`values.${kind}`)}
            defaultValue={kind === "pay_below" && draft.value ? String(Number(toLatinDigits(draft.value)) / 10) : draft.value}
            inputMode={kind === "pay_below" ? "decimal" : undefined}
            dir={kind === "pay_below" ? "ltr" : "auto"}
            maxLength={120}
            required
          />
        )}
        <Trial action={tryRule} rule />
        <SubmitButton className="justify-self-start sm:col-span-2"><Save aria-hidden /> {common("save")}</SubmitButton>
      </ActionForm>
    </div>
  );
}
