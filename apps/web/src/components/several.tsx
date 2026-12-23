"use client";

import { Button } from "@resana/ui/button";
import { toast } from "@resana/ui/toast";
import { ListChecks } from "lucide-react";
import { useTranslations } from "next-intl";
import { createContext, type Dispatch, type ReactNode, type SetStateAction, useContext, useId, useMemo, useState, useTransition } from "react";
import type { FormAction } from "@/lib/action-result";
import type { components } from "@/lib/api/schema";
import { ActionForm, SubmitButton } from "./action-form";
import { SelectField } from "./form-field";

type Selection = {
  form: string;
  ids: string[];
  selected: string[];
  setSelected: Dispatch<SetStateAction<string[]>>;
};
const Group = createContext<Selection | null>(null);

function useSelection() {
  const selection = useContext(Group);
  if (!selection) throw new Error("Opening controls require a selection group");
  return selection;
}

/** The page supplies the IDs here, so a second mounted list cannot affect this form. */
export function SeveralGroup({ children, ids }: { children: ReactNode; ids: string[] }) {
  const form = useId();
  const [selected, setSelected] = useState<string[]>([]);
  const value = useMemo(() => ({ form, ids, selected, setSelected }), [form, ids, selected]);
  return <Group.Provider value={value}>{children}</Group.Provider>;
}

const REASONS = ["not_interested", "low_salary", "wrong_place", "wrong_role", "employer"] as const;
type Done = components["schemas"]["SeveralResponse"];

function useRestore(action: FormAction<Done>) {
  const t = useTranslations("opportunities");
  return async (receipt: string) => {
    const form = new FormData();
    form.set("undo_id", receipt);
    const result = await action(form);
    if (!result.ok) {
      toast({ title: result.error.title, tone: "danger" });
      return;
    }
    const left = result.data?.left ?? 0;
    const count = result.data?.changed.length ?? 0;
    toast({
      title: t("undone", { n: count }),
      description: left ? t("restoreSkipped", { n: left }) : undefined,
      tone: count ? "success" : "info",
    });
  };
}

/** A receipt stays accessible from recent activity after the toast disappears. */
export function RestoreSelection({ receipt, action }: { receipt: string; action: FormAction<Done> }) {
  const t = useTranslations("opportunities");
  const [pending, start] = useTransition();
  const restore = useRestore(action);
  return (
    <Button type="button" variant="outline" disabled={pending} className="mt-2 h-auto min-h-11 whitespace-normal" onClick={() => start(() => restore(receipt))}>
      {t("restoreSelection")}
    </Button>
  );
}

/** The tick of one row; it belongs to the bar above the list. */
export function Tick({ id, title }: { id: string; title: string }) {
  const t = useTranslations("opportunities");
  const { form, selected, setSelected } = useSelection();
  return (
    <label className="relative z-10 grid size-11 shrink-0 cursor-pointer place-items-center rounded-control hover:bg-surface-2">
      <input
        type="checkbox"
        name="opening"
        value={id}
        form={form}
        checked={selected.includes(id)}
        onChange={(event) => {
          const checked = event.currentTarget.checked;
          setSelected((current) => checked ? [...current, id] : current.filter((key) => key !== id));
        }}
        className="size-4 accent-[var(--fg)]"
      />
      <span className="sr-only">{t("choose", { title })}</span>
    </label>
  );
}

/** What to do with the ticked openings, and a way back right after it. */
export function SeveralBar({ view, action }: { view: "discovered" | "saved" | "dismissed"; action: FormAction<Done> }) {
  const t = useTranslations("opportunities");
  const { form, ids, selected, setSelected } = useSelection();
  const restore = useRestore(action);
  const options = [
    ...(view === "saved" ? [] : [{ value: "save", label: t("save") }]),
    ...(view === "discovered" ? [] : [{ value: "back", label: t("backToNew") }]),
    ...(view === "dismissed" ? [] : REASONS.map((reason) => ({ value: `dismiss:${reason}`, label: t("dismissWith", { reason: t(`reasons.${reason}`) }) }))),
  ];
  return (
    <ActionForm
      id={form}
      action={action}
      aria-label={t("several")}
      className="mb-3 flex flex-wrap items-end gap-3"
      onSuccess={(result) => {
        setSelected([]);
        const changed = result.data?.changed ?? [];
        const receipt = result.data?.undo_id;
        const left = result.data?.left ?? 0;
        toast({
          title: t("severalDone", { n: changed.length }),
          description: left ? t("severalLeft", { n: left }) : undefined,
          tone: "success",
          action: receipt && changed.length ? { label: t("undo"), onClick: () => void restore(receipt) } : undefined,
          durationMs: receipt ? 12_000 : undefined,
        });
      }}
    >
      <input type="hidden" name="expected_status" value={view} />
      <label className="inline-flex min-h-11 cursor-pointer items-center gap-2 text-sm">
        <input
          type="checkbox"
          className="size-4 accent-[var(--fg)]"
          checked={selected.length === ids.length}
          ref={(element) => {
            if (element) element.indeterminate = selected.length > 0 && selected.length < ids.length;
          }}
          onChange={(event) => setSelected(event.currentTarget.checked ? ids : [])}
        />
        {t("chooseAll")}
      </label>
      <span role="status" aria-atomic="true" className="inline-flex min-h-11 items-center text-sm text-muted">
        {t("selectedCount", { n: selected.length, total: ids.length })}
      </span>
      <SelectField name="decision" label={t("several")} options={options} className="w-full sm:w-auto sm:min-w-56" />
      <SubmitButton variant="outline" disabled={!selected.length} className="min-h-11 max-sm:w-full">
        <ListChecks aria-hidden /> {t("doIt")}
      </SubmitButton>
    </ActionForm>
  );
}
