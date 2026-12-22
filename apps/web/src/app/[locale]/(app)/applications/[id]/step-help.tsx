import { Button } from "@resana/ui/button";
import { ExternalLink, MessagesSquare, Scale } from "lucide-react";
import { getTranslations } from "next-intl/server";
import { ActionButton } from "@/components/action-form";
import { Section } from "@/components/parts";
import { api } from "@/lib/api/client";
import { compareOffer } from "@/lib/mutations";

/** What another Resana product can do about this step. Nothing is shown for a product that is not there. */
export async function StepHelp({ id, opening, offer, interview }: { id: string; opening: string; offer: boolean; interview: boolean }) {
  if (!offer && !interview) return null;
  const { data } = await (await api()).GET("/v1/opportunities/{opp_id}/surroundings", { params: { path: { opp_id: opening } } });
  const t = await getTranslations("applications");
  if (offer && data?.separ) {
    return (
      <Section icon={<Scale aria-hidden />} title={t("compare")} description={t("compareBody")}>
        <ActionButton action={compareOffer} fields={{ id }} variant="outline">
          {t("compareLabel")} <ExternalLink aria-hidden />
        </ActionButton>
      </Section>
    );
  }
  if (interview && data?.practice_url) {
    return (
      <Section icon={<MessagesSquare aria-hidden />} title={t("practise")} description={t("practiseBody")}>
        <Button asChild variant="outline">
          <a href={data.practice_url} target="_blank" rel="noopener noreferrer">
            {t("practiseLabel")} <ExternalLink aria-hidden />
          </a>
        </Button>
      </Section>
    );
  }
  return null;
}
