"use client";

import { Button } from "@resana/ui/button";
import { Field } from "@resana/ui/field";
import { Textarea } from "@resana/ui/input";
import { Sparkles } from "lucide-react";
import { unstable_rethrow } from "next/navigation";
import { useTranslations } from "next-intl";
import { useEffect, useRef, useState, useTransition } from "react";
import type { ActionResult } from "@/lib/action-result";
import { Working } from "./working";

/** A draft remains the person's until they deliberately replace it or save it. */
export function useSentenceDraft() {
  const edited = useRef(false);
  const [version, setVersion] = useState(0);
  return {
    version,
    hasEdits: () => edited.current,
    onEdit: () => { edited.current = true; },
    onFill: () => { edited.current = false; },
    onSave: () => {
      edited.current = false;
      setVersion((n) => n + 1);
    },
  };
}

type Props<T> = {
  label: string;
  hint: string;
  read: (sentence: string) => Promise<ActionResult<T>>;
  onRead: (draft: T) => void;
  form: ReturnType<typeof useSentenceDraft>;
};

/** A model fills a draft. Only the form's own explicit Save action persists it. */
export function Sentence<T>({ label, hint, read, onRead, form }: Props<T>) {
  const t = useTranslations("sentence");
  const [text, setText] = useState("");
  const [busy, start] = useTransition();
  const [notice, setNotice] = useState<"filled" | "changed" | "failed" | "kept" | "unclear" | null>(null);
  const [proposal, setProposal] = useState<{ draft: T } | null>(null);
  const revision = useRef(0);
  const field = useRef<HTMLTextAreaElement>(null);
  const tooLong = Array.from(text).length > 500;
  const tooShort = Array.from(text.trim()).length < 5;

  useEffect(() => () => { revision.current += 1; }, []);

  function applyDraft(draft: T) {
    form.onFill();
    onRead(draft);
    setProposal(null);
    setNotice("filled");
  }

  function request() {
    if (tooShort || tooLong || busy) return;
    const current = ++revision.current;
    setNotice(null);
    setProposal(null);
    start(async () => {
      let answer: ActionResult<T>;
      try {
        answer = await read(text);
      } catch (error) {
        unstable_rethrow(error);
        if (revision.current === current) setNotice("failed");
        return;
      }
      if (revision.current !== current) return;
      if (answer.ok && answer.data != null) {
        if (form.hasEdits()) setProposal({ draft: answer.data });
        else applyDraft(answer.data);
      } else {
        setNotice(!answer.ok && answer.error.status === 422 ? "unclear" : "failed");
      }
    });
  }

  return (
    <div className="grid gap-3">
      <Field label={label} hint={hint} error={tooLong ? t("tooLong") : undefined}>
        <Textarea
          ref={field}
          rows={2}
          dir="auto"
          value={text}
          onChange={(event) => {
            revision.current += 1;
            setText(event.target.value);
            setProposal(null);
            setNotice(busy ? "changed" : null);
          }}
        />
      </Field>
      <div className="flex flex-wrap items-center gap-3">
        <Button
          type="button"
          variant="outline"
          loading={busy}
          disabled={tooShort || tooLong || Boolean(proposal)}
          onClick={request}
        >
          <Sparkles aria-hidden /> {t("fill")}
        </Button>
        <p role="status" className="text-sm text-muted">
          {proposal ? t("replacePrompt") : notice ? t(notice) : null}
        </p>
      </div>
      {proposal ? (
        <div className="flex flex-wrap gap-2">
          <Button
            type="button"
            variant="outline"
            onClick={() => {
              setProposal(null);
              setNotice("kept");
              field.current?.focus();
            }}
          >
            {t("keep")}
          </Button>
          <Button type="button" onClick={() => { applyDraft(proposal.draft); field.current?.focus(); }}>
            {t("replace")}
          </Button>
        </div>
      ) : null}
      <Working on={busy} />
    </div>
  );
}
