import { ClipboardCheck, Filter, MessageCircle, OctagonX, Search, Send, SlidersHorizontal } from "lucide-react";

export function features(fa: boolean) {
  return [
    {
      href: "/opportunities",
      Icon: Search,
      device: "radar" as const,
      label: fa ? "پیدا کردن فرصت" : "Finding openings",
      instructions: fa
        ? "دکمهٔ «جست‌وجوی جدید» را بزنید یا منتظر جست‌وجوی روزانه بمانید. آگهی سایت‌های دیگر را هم می‌توانید بچسبانید تا جویا بررسی‌اش کند. در هر فرصت می‌بینید کدام مهارت‌های لازم را دارید و کدام را نه."
        : "Press Search now or wait for the daily search. You can also paste a posting from another site to have it checked. Each opening shows which required skills you have and which you do not.",
    },
    {
      href: "/approvals",
      Icon: ClipboardCheck,
      device: "approval" as const,
      label: fa ? "خواندن و تأیید نامه" : "Reading and approving a letter",
      instructions: fa
        ? "نامه را بخوانید و هر جا خواستید تغییر دهید. در کنار آن می‌بینید نامه به چه کسی می‌رسد و چه اطلاعاتی همراهش فرستاده می‌شود. پیش از تأیید می‌توانید تعیین کنید تا چند ساعت بشود لغوش کرد."
        : "Read the letter and change what you like. Beside it you see who receives it and what goes with it. Before you approve, you can set hours in which it can still be cancelled.",
    },
    {
      href: "/applications",
      Icon: Send,
      device: "cardfile" as const,
      label: fa ? "پیگیری درخواست‌ها" : "Following applications",
      instructions: fa
        ? "وضعیت هر درخواست، زمان باقی‌مانده برای لغو و دلیل ارسال نشدن اینجاست. اگر کارفرما در رسانا نباشد، متن و راه تماس را می‌گیرید و خودتان می‌فرستید."
        : "See the state of each application, the time left to cancel and why one was not sent. If the employer is not on Resana, you get the text and the contact and send it yourself.",
    },
    {
      href: "/settings/searches",
      Icon: Search,
      device: "calendar" as const,
      label: fa ? "چند جست‌وجو با زمان جدا" : "Several searches, each at its own time",
      instructions: fa
        ? "برای هر نوع کار یک جست‌وجو بسازید و ساعتش را تعیین کنید. پیش از ذخیره، آن را روی آگهی‌های هفتهٔ گذشته امتحان کنید؛ با امتحان کردن چیزی ذخیره یا فرستاده نمی‌شود."
        : "Make a search for each kind of job and set its hour. Before you save it, try it on last week's postings; trying it saves and sends nothing.",
    },
    {
      href: "/settings/rules",
      Icon: Filter,
      device: "journal" as const,
      label: fa ? "قانون‌های شما" : "Your rules",
      instructions: fa
        ? "وقتی چند فرصت را به یک دلیل نمی‌خواهید، جویا یک قانون پیشنهاد می‌کند. تا قبول نکنید اجرا نمی‌شود و هر وقت بخواهید می‌توانید تغییرش دهید یا پاکش کنید."
        : "When you say no to several openings for the same reason, Jooya suggests a rule. It does nothing until you accept it, and you can change or remove it at any time.",
    },
    {
      href: "/chat",
      Icon: MessageCircle,
      device: "agent" as const,
      label: fa ? "گفت‌وگو با جویا" : "Talking to Jooya",
      instructions: fa
        ? "بنویسید یا صدایتان را ضبط کنید. می‌توانید بپرسید چه پیدا کرده، آگهی بفرستید، جست‌وجو را شروع کنید یا همه‌چیز را متوقف کنید. از گفت‌وگو هیچ درخواستی فرستاده نمی‌شود."
        : "Write or record your voice. Ask what it found, send a posting, start a search or stop everything. Jooya never sends an application from the chat.",
    },
    {
      href: "/settings/permission",
      Icon: SlidersHorizontal,
      device: "controls" as const,
      label: fa ? "تعیین محدودیت‌ها" : "Setting limits",
      instructions: fa
        ? "مشخص کنید جویا خودش نامه بنویسد یا فقط وقتی شما بخواهید، و روزی چند درخواست فرستاده شود. کارفرمایی را که نباید خبردار شود مسدود کنید."
        : "Choose whether Jooya prepares letters by itself or only when asked, and how many may be sent a day. Block employers who must not hear from you.",
    },
    {
      href: "/today",
      Icon: OctagonX,
      device: "lock" as const,
      label: fa ? "توقف جویا" : "Stopping Jooya",
      instructions: fa
        ? "دکمهٔ «توقف» بالای همهٔ صفحه‌هاست. هر چه هنوز فرستاده نشده لغو می‌شود و جویا می‌ایستد. فقط خودتان می‌توانید دوباره راهش بیندازید."
        : "The Stop button is at the top of every page. Whatever has not been sent is cancelled and Jooya pauses. Only you can start it again.",
    },
  ] as const;
}
