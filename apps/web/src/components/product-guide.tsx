import { ArrowLeft, ClipboardCheck, Plus, Search, Send, Target } from "lucide-react";
import { AppLink } from "./app-link";

export function ProductGuide({ fa }: { fa: boolean }) {
  const steps = [
    {
      Icon: Target,
      title: fa ? "بگویید چه می‌خواهید" : "Set your search criteria",
      description: fa
        ? "عنوان شغلی، شهر، حقوق و مهارت‌هایتان را بنویسید. کارفرمایی را که نباید خبردار شود هم همین‌جا مسدود کنید."
        : "Enter a role, location, salary and skills. Add employers you want to exclude.",
    },
    {
      Icon: Search,
      title: fa ? "فرصت‌ها را ببینید" : "See the openings",
      description: fa
        ? "جویا طبق برنامهٔ شما فرصت‌های رسانا را بررسی می‌کند و مهارت‌های مشترک و مواردی را که هنوز نیاز دارید نشان می‌دهد."
        : "Jooya searches Resana on your schedule and shows which requirements you meet and which you still need.",
    },
    {
      Icon: ClipboardCheck,
      title: fa ? "نامه را تأیید کنید" : "Approve the letter",
      description: fa
        ? "نامه فقط با حرف‌های خودتان نوشته می‌شود. می‌توانید تغییرش دهید، تأییدش کنید یا ردش کنید."
        : "The letter uses only what you have said about yourself. Change it, approve it or reject it.",
    },
    {
      Icon: Send,
      title: fa ? "ارسال را پیگیری کنید" : "Track your applications",
      description: fa
        ? "تا پایان مهلتی که گذاشته‌اید می‌توانید درخواست را لغو کنید. وضعیتش را در همان صفحه می‌بینید."
        : "Follow the status of each application. You can cancel a scheduled application until it is sent.",
    },
  ];
  return (
    <section className="product-guide" aria-labelledby="guide-title">
      <div>
        <h2 id="guide-title">{fa ? "جویا چطور کار می‌کند؟" : "How Jooya works"}</h2>
        <p>{fa ? "با حساب رسانا وارد شوید و چند سؤال کوتاه را پاسخ دهید." : "Sign in with Resana and answer a few short questions."}</p>
        <AppLink href="/docs">
          {fa ? "راهنمای کامل" : "Full guide"}
          <ArrowLeft aria-hidden className="size-5 ltr:rotate-180" />
        </AppLink>
      </div>
      <div>
        {steps.map(({ Icon, title, description }, index) => (
          <details key={title} open={index === 0}>
            <summary>
              <Icon aria-hidden />
              {title}
              <Plus aria-hidden />
            </summary>
            <p>{description}</p>
          </details>
        ))}
      </div>
    </section>
  );
}
