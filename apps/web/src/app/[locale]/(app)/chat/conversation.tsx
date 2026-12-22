"use client";

import { Button } from "@resana/ui/button";
import { Card } from "@resana/ui/card";
import { Textarea } from "@resana/ui/input";
import { toast } from "@resana/ui/toast";
import { Briefcase, Check, Mic, RotateCcw, SendHorizontal, Square } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useEffect, useRef, useState, useTransition } from "react";
import { AppLink } from "@/components/app-link";
import { useRouter } from "@/i18n/navigation";
import type { ActionResult } from "@/lib/action-result";
import { formatter } from "@/lib/format";
import { confirmProfile, say, type Turn } from "@/lib/mutations";

interface Line {
  id: number;
  role: "user" | "assistant";
  content: string;
  byModel?: boolean;
  weeklyReport?: boolean;
  card?: AnswerData | null;
}
type AnswerData = NonNullable<Turn["summary_card"]>;
interface Found {
  id: string;
  title: string;
  company_name: string;
  match_score: number;
}
interface SummarySection {
  id: string;
  label: string;
  fields?: Record<string, string | string[]>;
  companies?: string[];
  autonomy_label?: string;
  daily_cap?: number;
}

const LIMIT = 10 * 1024 * 1024;
interface Capture {
  media?: MediaRecorder;
  send: boolean;
}

/** What came with an answer: openings that were found, a scored posting, or the profile to confirm. */
export function AnswerCard({ card, busy, onConfirm, onRestart }: { card: AnswerData; busy: boolean; onConfirm: () => void; onRestart: () => void }) {
  const t = useTranslations("chat");
  const f = formatter(useLocale());
  if (card.card_type === "hunt_result") {
    const found = (card.opportunities ?? []) as Found[];
    if (!found.length) return null;
    return (
      <ul className="mt-3 divide-y divide-line rounded-control border border-line">
        {found.map((item) => (
          <li key={item.id} className="relative flex items-center gap-3 px-3 py-2.5 hover:bg-surface-2/60">
            <span className="min-w-0 flex-1">
              <AppLink href={`/opportunities/${item.id}`} className="font-medium after:absolute after:inset-0">
                <bdi>{item.title}</bdi>
              </AppLink>
              <bdi className="block text-sm text-muted">{item.company_name}</bdi>
            </span>
            <span className="tabular-nums">{f.percent(item.match_score / 100)}</span>
          </li>
        ))}
      </ul>
    );
  }
  if (card.card_type === "forwarded_opportunity_evaluation") {
    const actions = (card.actions ?? []) as { opportunity_id?: string | null }[];
    const id = actions.find((action) => action.opportunity_id)?.opportunity_id;
    return id ? (
      <Button asChild size="sm" variant="outline" className="mt-3">
        <AppLink href={`/opportunities/${id}`}><Briefcase aria-hidden /> {t("openOpening")}</AppLink>
      </Button>
    ) : null;
  }
  if (card.card_type !== "onboarding_summary") return null;
  const sections = (card.sections ?? []) as SummarySection[];
  const fields = sections.flatMap((section) => Object.entries(section.fields ?? {}));
  const shown = (value: string | string[] | undefined) => (Array.isArray(value) ? f.list(value) : value) || "—";
  const blocked = sections.find((section) => section.companies)?.companies ?? [];
  const limits = sections.find((section) => section.autonomy_label);
  const known = ["roles", "skills", "locations", "remote_mode", "minimum_salary"] as const;
  const rows: [string, string][] = [
    ...known.map((key): [string, string] => [t(`fields.${key}`), shown(fields.find(([name]) => name === key)?.[1])]),
    [t("fields.blocked"), shown(blocked)],
    [t("fields.autonomy"), limits?.autonomy_label ?? "—"],
    [t("fields.daily_cap"), limits?.daily_cap ? f.number(limits.daily_cap) : "—"],
  ];
  return (
    <div className="mt-3 rounded-control border border-line p-4">
      <dl className="grid gap-3 text-sm sm:grid-cols-2">
        {rows.map(([label, value]) => (
          <div key={label}>
            <dt className="text-muted">{label}</dt>
            <dd className="font-medium">{value}</dd>
          </div>
        ))}
      </dl>
      <div className="mt-4 flex flex-wrap gap-2">
        <Button size="sm" loading={busy} onClick={onConfirm}>
          <Check aria-hidden /> {t("confirm")}
        </Button>
        <Button size="sm" variant="outline" disabled={busy} onClick={onRestart}>
          <RotateCcw aria-hidden /> {t("restart")}
        </Button>
      </div>
    </div>
  );
}

export function Conversation({ onboarded, paused, voiceEnabled }: { onboarded: boolean; paused: boolean; voiceEnabled: boolean }) {
  const t = useTranslations("chat");
  const errors = useTranslations("errors");
  const locale = useLocale();
  const router = useRouter();
  const [lines, setLines] = useState<Line[]>([]);
  const [text, setText] = useState("");
  const [busy, start] = useTransition();
  const [voice, setVoice] = useState<"idle" | "asking" | "recording">("idle");
  const capture = useRef<Capture | null>(null);
  const end = useRef<HTMLDivElement>(null);
  const next = useRef(1);

  useEffect(() => () => {
    const media = capture.current?.media;
    capture.current = null;
    if (media) {
      media.onstop = null;
      media.ondataavailable = null;
      media.stream.getTracks().forEach((track) => track.stop());
    }
    setVoice("idle");
  }, [voiceEnabled]);
  useEffect(() => {
    if (lines.length) end.current?.scrollIntoView?.({ block: "nearest" });
  }, [lines, busy]);

  const add = (line: Omit<Line, "id">) => setLines((all) => [...all, { ...line, id: next.current++ }]);
  const receive = (result: ActionResult<Turn>) => {
    if (result.ok && result.data) {
      const turn = result.data;
      if (turn.transcript) add({ role: "user", content: turn.transcript });
      add({
        role: "assistant", content: turn.reply_text, byModel: turn.by_model, card: turn.summary_card,
        weeklyReport: turn.state?.source === "weekly_report",
      });
    } else if (!result.ok) toast({ title: result.error.title, description: result.error.detail ?? undefined, tone: "danger" });
  };
  const send = (message: string, options: { shown?: string; reset?: boolean } = {}) => {
    const words = message.trim();
    if (!words || busy || capture.current) return;
    // A private report and its request are for display only. Keep both out of later model prompts.
    const history = lines
      .filter((line, index) => !line.weeklyReport && !(line.role === "user" && lines[index + 1]?.weeklyReport))
      .map(({ role, content }) => ({ role, content }));
    add({ role: "user", content: options.shown ?? words });
    if (options.shown === undefined && !options.reset) setText("");
    start(async () => receive(await say(words, history, options.reset)));
  };
  const confirm = () => start(async () => receive(await confirmProfile()));

  const speak = async (file: File) => {
    if (file.size > LIMIT) return void toast({ title: errors("codes.audio-too-large"), tone: "danger" });
    const body = new FormData();
    body.set("file", file);
    body.set("locale", locale);
    const response = await fetch("/api/voice", { method: "POST", body }).catch(() => null);
    const answer: unknown = await response?.json().catch(() => null);
    if (response?.ok) {
      receive({ ok: true, data: answer as Turn });
      router.refresh();
      return;
    }
    const code = (answer as { code?: string } | null)?.code;
    toast({ title: code && errors.has(`codes.${code}`) ? errors(`codes.${code}` as "codes.no-speech") : t("voiceFailed"), tone: "danger" });
  };
  const record = async () => {
    if (busy || !voiceEnabled || capture.current) return;
    const attempt: Capture = { send: false };
    capture.current = attempt;
    setVoice("asking");
    let stream: MediaStream | undefined;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      if (capture.current !== attempt) {
        stream.getTracks().forEach((track) => track.stop());
        return;
      }
      const media = new MediaRecorder(stream);
      attempt.media = media;
      const parts: Blob[] = [];
      media.ondataavailable = (event) => parts.push(event.data);
      media.onstop = () => {
        if (capture.current !== attempt) return;
        capture.current = null;
        media.stream.getTracks().forEach((track) => track.stop());
        setVoice("idle");
        // A disconnected device also fires stop. Only the user's Finish sends a clip.
        if (!attempt.send) return;
        const type = (media.mimeType || "audio/webm").split(";")[0]!;
        start(() => speak(new File(parts, `voice.${type.split("/")[1]}`, { type })));
      };
      media.start();
      setVoice("recording");
    } catch {
      stream?.getTracks().forEach((track) => track.stop());
      if (capture.current !== attempt) return;
      capture.current = null;
      setVoice("idle");
      toast({ title: t("noMicrophone"), tone: "danger" });
    }
  };
  const finish = () => {
    const attempt = capture.current;
    if (!attempt?.media || attempt.send || attempt.media.state === "inactive") return;
    attempt.send = true;
    attempt.media.stop();
  };

  const chips = onboarded
    ? [
        ...(paused ? [] : [{ label: t("chips.hunt"), message: "/hunt" }]),
        { label: t("chips.report"), message: "/report" },
        { label: t("chips.waiting"), message: t("chips.waiting") },
        { label: t("chips.best"), message: t("chips.best") },
        paused ? { label: t("chips.resume"), message: "/resume" } : { label: t("chips.stop"), message: "/stop" },
      ]
    : [{ label: t("chips.begin"), message: t("chips.begin") }];

  return (
    <Card className="grid gap-4 p-4 sm:p-6">
      <div role="log" aria-live="polite" aria-label={t("title")} className="grid max-h-[60dvh] min-h-40 content-start gap-4 overflow-y-auto" tabIndex={0}>
        {lines.length ? null : <p className="text-muted">{t(onboarded ? "hint" : "newHint")}</p>}
        {lines.map((line) => (
          <div key={line.id} className={line.role === "user" ? "max-w-[85%] justify-self-end rounded-card bg-surface-2 px-4 py-3" : "w-full max-w-[85%] justify-self-start rounded-card border border-line px-4 py-3"}>
            <span className="sr-only">{t(line.role === "user" ? "you" : "jooya")}</span>
            <p dir="auto" className="whitespace-pre-line leading-7">
              {line.content}
            </p>
            {line.byModel ? <p className="mt-2 text-xs text-muted">{t("byModel")}</p> : null}
            {line.card ? <AnswerCard card={line.card} busy={busy || voice !== "idle"} onConfirm={confirm} onRestart={() => send(t("restart"), { reset: true })} /> : null}
          </div>
        ))}
        {busy ? (
          <p role="status" className="text-sm text-muted">
            {t("thinking")}
          </p>
        ) : null}
        <div ref={end} />
      </div>
      <div className="flex flex-wrap gap-2">
        {chips.map((chip) => (
          <Button key={chip.message} size="sm" variant="outline" disabled={busy || voice !== "idle"} onClick={() => send(chip.message, { shown: chip.label })}>
            {chip.label}
          </Button>
        ))}
      </div>
      <form
        className="flex items-end gap-2"
        onSubmit={(event) => {
          event.preventDefault();
          send(text);
        }}
      >
        <Textarea
          name="message"
          dir="auto"
          rows={2}
          maxLength={20_000}
          aria-label={t("message")}
          placeholder={t("placeholder")}
          value={text}
          onChange={(event) => setText(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
              event.preventDefault();
              send(text);
            }
          }}
          className="min-w-0 flex-1"
        />
        {!voiceEnabled ? null : voice === "recording" ? (
          <Button type="button" size="icon" variant="danger" aria-label={t("stopRecording")} onClick={finish}>
            <Square aria-hidden />
          </Button>
        ) : (
          <Button type="button" size="icon" variant="outline" aria-label={t("record")} disabled={busy || voice !== "idle"} onClick={() => void record()}>
            <Mic aria-hidden />
          </Button>
        )}
        <Button type="submit" size="icon" aria-label={t("send")} loading={busy} disabled={!text.trim() || voice !== "idle"}>
          <SendHorizontal aria-hidden className="rtl:rotate-180" />
        </Button>
      </form>
    </Card>
  );
}
