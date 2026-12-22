import { PageHeader } from "@resana/ui/page-header";
import { getTranslations } from "next-intl/server";
import { ProductFigure } from "@/components/product-figure";
import { aiEnabled } from "@/lib/copilot";
import { pageLocale, type PageProps, titled } from "@/lib/page";
import { getMe } from "@/lib/session";
import { Conversation } from "./conversation";

export const generateMetadata = titled("chat");

/** Works before the profile exists too: the questions of the chat then create it. */
export default async function ChatPage({ params }: PageProps) {
  await pageLocale(params);
  const t = await getTranslations("chat");
  const me = await getMe();
  return (
    <>
      <div className="workspace-intro">
        <PageHeader title={t("title")} description={t(me?.onboarded ? "description" : "newDescription")} />
        <ProductFigure panel scene="chat" />
      </div>
      <Conversation onboarded={Boolean(me?.onboarded)} paused={me?.status === "paused"} voiceEnabled={aiEnabled()} />
    </>
  );
}
