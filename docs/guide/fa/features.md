# جویا · امکانات

[معرفی](index.md) · **امکانات** · [دستیار و عامل‌ها](agents.md) · [رابط‌ها](interfaces.md) · [راه‌اندازی](deployment.md) · [English](../en/features.md)

یک آگهی ذخیره‌شده را باز کنید، شرح کار را با رزومهٔ منتخب بسنجید و متن کوتاهی آماده کنید. پیش از تصمیم نهایی، کارفرما، گیرنده، نسخهٔ رزومه و نامه را بررسی کنید.

<p align="center"><img src="../figures/features.svg" alt="آغاز کار و راهنماها" width="496"></p>

| راهنما | پیش از شروع |
| --- | --- |
| [بگویید دنبال چه کاری هستید](features.md#topic-start) | با حساب رسانا وارد شوید. حداقل یک عنوان شغلی و یک مهارت لازم است. |
| [جست‌وجوی فرصت‌ها](features.md#topic-hunt) | جویا نباید متوقف باشد. فرصت‌هایی را که در رسانا منتشر شده‌اند جست‌وجو می‌کند. |
| [بررسی آگهی از سایت‌های دیگر](features.md#topic-score-posting) | متن آگهی را لازم دارید، یا آدرس آن را در سایتی که جویا بتواند بخواند. |
| [آماده کردن و تغییر نامه](features.md#topic-letter) | مهارت‌ها و سابقهٔ کار را در «دربارهٔ من» بنویسید. نامه چیز دیگری دربارهٔ شما نمی‌گوید. |
| [تأیید یا رد نامه](features.md#topic-approve) | فقط خودتان می‌توانید نامه را تأیید کنید. کارفرما، پاسخ‌های انتخابی، دسترسی به پروفایل و اطلاعات تماس و نسخهٔ رزومه را بررسی کنید. |
| [لغو پیش از ارسال](features.md#topic-cancel) | هنگام تأیید مهلت لغو بگذارید. صفحهٔ «امروز» نزدیک‌ترین مهلت‌ها را اول نشان می‌دهد. |
| [خودتان درخواست را بفرستید](features.md#topic-send-yourself) | کارفرما در رسانا نیست یا از جویا درخواست نمی‌گیرد. |
| [توقف و راه‌اندازی دوباره](features.md#topic-stop) | دکمهٔ «توقف» پس از شروع، بالای همهٔ صفحه‌هاست. |
| [گفت‌وگو با جویا](features.md#topic-chat) | وارد شوید. برای ضبط صدا، در مرورگر اجازهٔ میکروفون بدهید. |
| [دریافت یا پاک کردن اطلاعات](features.md#topic-data) | وارد شوید و «حساب و اطلاعات من» را باز کنید. |
| [دیدن جزئیات یک جست‌وجو](features.md#topic-history) | باید حداقل یک جست‌وجو انجام شده باشد. |
| [بررسی دسترسی‌های دستیار](features.md#topic-copilot-permissions) | با حساب خود وارد شوید. فقط دستیار رسانا می‌تواند این دسترسی‌ها را برای جویا درخواست کند. |

![جویا](../../images/workspace.png)

جویا وضعیت پیش‌نویس، تأیید و ارسال را جدا ثبت می‌کند. پیش از تأیید، شرکت، رزومه و پیام را ببینید. درخواست تأییدشده ممکن است هنوز در صف ارسال باشد.

<a id="topic-start"></a>

## بگویید دنبال چه کاری هستید

<p align="center"><img src="../figures/guide-start.svg" alt="بگویید دنبال چه کاری هستید" width="496"></p>

با حساب رسانا وارد شوید. حداقل یک عنوان شغلی و یک مهارت لازم است.

### مراحل انجام

1. فرم را با عنوان شغلی، شهر، شیوهٔ کار و حداقل حقوق پر کنید، یا «در گفت‌وگو جواب می‌دهم» را بزنید و به سؤال‌ها یکی‌یکی جواب دهید.
2. کارفرمایانی را که نباید خبردار شوند هم بنویسید.

### نمونهٔ عملی

آرمان دنبال شغل دورکاری با پایتون است. برای اینکه جست‌وجو شامل کارفرمای فعلی‌اش نشود، «کتاب‌فروشی نارون» را به فهرست کارفرماهای مسدود اضافه می‌کند.

از صفحهٔ امروز، معیارهای جست‌وجو را باز کنید و انتخاب دورکاری را ببینید. پیش از جست‌وجو، املای نام شرکت را در فهرست مسدودها بررسی کنید.

### بررسی نتیجه

صفحهٔ «امروز» باز می‌شود. پاسخ‌ها را هر وقت خواستید در «کار دلخواه من» تغییر دهید.

> **نکتهٔ کاربردی**
>
> اگر راه‌اندازی کامل نمی‌شود، عنوان شغل و مهارت را در دو بخش جداگانه وارد کنید. نوشتن هر دو در عنوان شغل، فهرست مهارت‌ها را خالی می‌گذارد.

### رابط‌ها و ابزارهای این کار

- [`POST /v1/seekers/onboard`](../../../apps/web/public/reference/index.html?lang=fa&product=jooya&section=api&item=post+%2Fv1%2Fseekers%2Fonboard)
- [`GET /v1/seekers/me`](../../../apps/web/public/reference/index.html?lang=fa&product=jooya&section=api&item=get+%2Fv1%2Fseekers%2Fme)
- [`GET /v1/seekers/me/blocked-employers`](../../../apps/web/public/reference/index.html?lang=fa&product=jooya&section=api&item=get+%2Fv1%2Fseekers%2Fme%2Fblocked-employers)
- [`jooya.get_my_profile`](../../../apps/web/public/reference/index.html?lang=fa&product=jooya&section=tools&item=read+jooya.get_my_profile)
- [`jooya.list_blocked_employers`](../../../apps/web/public/reference/index.html?lang=fa&product=jooya&section=tools&item=read+jooya.list_blocked_employers)

[صفحهٔ تعاملی](../../explore.html?lang=fa#guide/start) · [همهٔ قابلیت‌ها](features.md)

<a id="topic-hunt"></a>

## جست‌وجوی فرصت‌ها

<p align="center"><img src="../figures/guide-hunt.svg" alt="جست‌وجوی فرصت‌ها" width="496"></p>

جویا نباید متوقف باشد. فرصت‌هایی را که در رسانا منتشر شده‌اند جست‌وجو می‌کند.

### مراحل انجام

1. در «امروز» یا «فرصت‌ها» دکمهٔ «جست‌وجوی جدید» را بزنید یا منتظر جست‌وجوی روزانه بمانید.
2. هر فرصت را باز کنید تا امتیاز، مهارت‌هایی که دارید و آن‌هایی را که نگفته‌اید ببینید.
3. برای ذخیره یا کنار گذاشتن چند فرصت، آن‌ها را در همین صفحه انتخاب کنید.
4. برای بازگردانی، همان لحظه یا از فعالیت‌های اخیر در «امروز» اقدام کنید.
5. تا هفت روز وضعیت و دلیل قبلی فرصت‌هایی که دوباره تغییر نکرده‌اند برمی‌گردد.

### نمونهٔ عملی

لیلا سه آگهی طراحی را با هم کنار می‌گذارد و بعد متوجه می‌شود یکی دورکاری بوده است. پیش از تغییر جداگانهٔ آگهی‌ها، کار گروهی را برمی‌گرداند.

آگهی دورکاری را در فهرست قبلی پیدا کنید و به‌تنهایی ذخیره کنید. حالا می‌توانید دو آگهی دیگر را با هم کنار بگذارید.

### بررسی نتیجه

اگر چیزی پیدا نشد، در «کار دلخواه من» شهری اضافه کنید یا حداقل حقوق و حداقل تطابق را پایین بیاورید و دوباره جست‌وجو کنید.

> **نکتهٔ کاربردی**
>
> اگر واگرد روی یک فرصت اثر نکرد، وضعیت فعلی آن را ببینید. تغییر جدیدتر آن فرصت بر ویرایش گروهی قبلی اولویت دارد.

### رابط‌ها و ابزارهای این کار

- [`POST /v1/opportunities/several`](../../../apps/web/public/reference/index.html?lang=fa&product=jooya&section=api&item=post+%2Fv1%2Fopportunities%2Fseveral)
- [`POST /v1/opportunities/several/{receipt_id}/undo`](../../../apps/web/public/reference/index.html?lang=fa&product=jooya&section=api&item=post+%2Fv1%2Fopportunities%2Fseveral%2F%7Breceipt_id%7D%2Fundo)
- [`POST /v1/opportunities/{opp_id}/save`](../../../apps/web/public/reference/index.html?lang=fa&product=jooya&section=api&item=post+%2Fv1%2Fopportunities%2F%7Bopp_id%7D%2Fsave)
- [`jooya.list_jooya_opportunities`](../../../apps/web/public/reference/index.html?lang=fa&product=jooya&section=tools&item=read+jooya.list_jooya_opportunities)
- [`jooya.save_opportunity`](../../../apps/web/public/reference/index.html?lang=fa&product=jooya&section=tools&item=write+jooya.save_opportunity)

[صفحهٔ تعاملی](../../explore.html?lang=fa#guide/hunt) · [همهٔ قابلیت‌ها](features.md)

<a id="topic-score-posting"></a>

## بررسی آگهی از سایت‌های دیگر

<p align="center"><img src="../figures/guide-score-posting.svg" alt="بررسی آگهی از سایت‌های دیگر" width="496"></p>

متن آگهی را لازم دارید، یا آدرس آن را در سایتی که جویا بتواند بخواند.

### مراحل انجام

1. در صفحهٔ «فرصت‌ها» بخش «بررسی آگهی از سایت‌های دیگر» را باز کنید، متن را بچسبانید و «بررسی کن» را بزنید.
2. نتیجه مثل یک فرصت باز می‌شود.

### نمونهٔ عملی

صفحهٔ آگهی تحلیلگر داده‌های حمل‌ونقل فقط بعد از ورود باز می‌شود. نیکا متن خود آگهی را همراه نام کارفرما و نیاز به SQL و پایتون وارد می‌کند.

نتیجه را باز کنید و نام کارفرما و هر دو مهارت را با آگهی بسنجید. اگر پایتون در مشخصات نیکا نیست، پیش از نوشتن نامه ببینید چه سابقه‌ای برای آن دارد.

### بررسی نتیجه

اگر آدرس خوانده نشد، متن کامل را بچسبانید. جویا این درخواست را خودش نمی‌فرستد؛ نامه را آماده می‌کند تا شما بفرستید.

> **نکتهٔ کاربردی**
>
> اگر در امتیازدهی مهارت‌های شغل‌های دیگر را می‌بینید، فقط متن یک آگهی را با شرح وظایف و شرایط آن وارد کنید.

### رابط‌ها و ابزارهای این کار

- [`POST /v1/opportunities/evaluate-external`](../../../apps/web/public/reference/index.html?lang=fa&product=jooya&section=api&item=post+%2Fv1%2Fopportunities%2Fevaluate-external)
- [`GET /v1/opportunities/{opp_id}`](../../../apps/web/public/reference/index.html?lang=fa&product=jooya&section=api&item=get+%2Fv1%2Fopportunities%2F%7Bopp_id%7D)
- [`jooya.check_job_posting`](../../../apps/web/public/reference/index.html?lang=fa&product=jooya&section=tools&item=write+jooya.check_job_posting)
- [`jooya.explain_match`](../../../apps/web/public/reference/index.html?lang=fa&product=jooya&section=tools&item=write+jooya.explain_match)

[صفحهٔ تعاملی](../../explore.html?lang=fa#guide/score-posting) · [همهٔ قابلیت‌ها](features.md)

<a id="topic-letter"></a>

## آماده کردن و تغییر نامه

<p align="center"><img src="../figures/guide-letter.svg" alt="آماده کردن و تغییر نامه" width="496"></p>

مهارت‌ها و سابقهٔ کار را در «دربارهٔ من» بنویسید. نامه چیز دیگری دربارهٔ شما نمی‌گوید.

### مراحل انجام

1. در صفحهٔ فرصت، «آماده کردن نامه» را بزنید.
2. با «نوشتن با اطلاعات من» سوابق، عنوان شغلی و جملهٔ معرفی را انتخاب کنید.
3. برای پرسش‌های کارفرما «خودم پاسخ می‌دهم» را بزنید تا کادر پاسخ‌ها خالی بماند، یا «پیشنهاد پاسخ» را انتخاب کنید.
4. فقط پاسخ‌هایی را علامت بزنید که می‌خواهید همراه نامه بفرستید.

### نمونهٔ عملی

کتابخانه از تجربهٔ کیان در ساخت ابزار جست‌وجو پرسیده است. کیان برای نوشتن از روی سوابق، پروژهٔ فهرست کتاب‌ها را انتخاب می‌کند و پاسخ به سؤال تاریخ شروع کار را به خودش می‌سپارد.

در پیش‌نویس دنبال مثال فهرست کتاب‌ها بگردید. تا وقتی کیان تاریخ شروع را نمی‌داند، پاسخش را خالی بگذارید. نامه باید همچنان منتظر تصمیم او باشد.

### بررسی نتیجه

با «برگرداندن متن قبلی» از پیش‌نویس تازه برگردید. «بازنویسی با هوش مصنوعی» نسخهٔ تازهٔ فارسی یا انگلیسی پیشنهاد می‌کند. اگر به نتیجه نرسید، خودتان ویرایش کنید. هیچ‌یک از این کارها نامه را تأیید یا ارسال نمی‌کند.

> **نکتهٔ کاربردی**
>
> اگر نمونهٔ مهمی در بازنویسی نیامده، بخش «دربارهٔ من» را ببینید و خودتان همان سابقه را انتخاب کنید. پیش از اعمال تغییر، جملهٔ آغازین را بخوانید.

### رابط‌ها و ابزارهای این کار

- [`POST /v1/opportunities/{opp_id}/prepare`](../../../apps/web/public/reference/index.html?lang=fa&product=jooya&section=api&item=post+%2Fv1%2Fopportunities%2F%7Bopp_id%7D%2Fprepare)
- [`GET /v1/approvals/pending`](../../../apps/web/public/reference/index.html?lang=fa&product=jooya&section=api&item=get+%2Fv1%2Fapprovals%2Fpending)
- [`PUT /v1/approvals/{card_id}/letter`](../../../apps/web/public/reference/index.html?lang=fa&product=jooya&section=api&item=put+%2Fv1%2Fapprovals%2F%7Bcard_id%7D%2Fletter)
- [`jooya.prepare_application`](../../../apps/web/public/reference/index.html?lang=fa&product=jooya&section=tools&item=write+jooya.prepare_application)
- [`jooya.get_waiting_approval`](../../../apps/web/public/reference/index.html?lang=fa&product=jooya&section=tools&item=read+jooya.get_waiting_approval)

[صفحهٔ تعاملی](../../explore.html?lang=fa#guide/letter) · [همهٔ قابلیت‌ها](features.md)

<a id="topic-approve"></a>

## تأیید یا رد نامه

<p align="center"><img src="../figures/guide-approve.svg" alt="تأیید یا رد نامه" width="496"></p>

فقط خودتان می‌توانید نامه را تأیید کنید. کارفرما، پاسخ‌های انتخابی، دسترسی به پروفایل و اطلاعات تماس و نسخهٔ رزومه را بررسی کنید.

### مراحل انجام

1. در صورت نیاز مهلت لغو را تعیین کنید.
2. متن کامل را بخوانید و «تأیید و ارسال» را بزنید.
3. تغییر رزومه نیاز به بررسی دوباره دارد.

### نمونهٔ عملی

تارا برای موقعیت طراحی در رسانا رزومهٔ نمونه‌کارها را انتخاب می‌کند. همان نسخه‌ای را که دیده تأیید می‌کند و درست همان لحظه اینترنتش قطع می‌شود.

«بررسی وضعیت درخواست» را بزنید. اگر برای همان موقعیت طراحی رسیدی ثبت شده، پیش از هر اقدام دیگری نام کارفرما و زمان ارسال را در رسید ببینید.

### بررسی نتیجه

اگر پاسخ نرسید، «بررسی وضعیت درخواست» را بزنید تا بدون ارسال دوباره رسید را ببینید. پاسخ‌ها و قدم بعدی در صفحهٔ درخواست می‌آید.

> **نکتهٔ کاربردی**
>
> اگر نسخهٔ رزومه با آنچه تأیید کرده‌اید فرق دارد، درخواست در انتظار را دوباره باز کنید و پیش از تأیید فایل و پاسخ‌ها را مقایسه کنید.

### رابط‌ها و ابزارهای این کار

- [`POST /v1/approvals/{card_id}/decision`](../../../apps/web/public/reference/index.html?lang=fa&product=jooya&section=api&item=post+%2Fv1%2Fapprovals%2F%7Bcard_id%7D%2Fdecision)
- [`GET /v1/approvals/{card_id}/summary`](../../../apps/web/public/reference/index.html?lang=fa&product=jooya&section=api&item=get+%2Fv1%2Fapprovals%2F%7Bcard_id%7D%2Fsummary)
- [`GET /v1/submissions`](../../../apps/web/public/reference/index.html?lang=fa&product=jooya&section=api&item=get+%2Fv1%2Fsubmissions)
- [`jooya.get_application`](../../../apps/web/public/reference/index.html?lang=fa&product=jooya&section=tools&item=read+jooya.get_application)

[صفحهٔ تعاملی](../../explore.html?lang=fa#guide/approve) · [همهٔ قابلیت‌ها](features.md)

<a id="topic-cancel"></a>

## لغو پیش از ارسال

<p align="center"><img src="../figures/guide-cancel.svg" alt="لغو پیش از ارسال" width="496"></p>

هنگام تأیید مهلت لغو بگذارید. صفحهٔ «امروز» نزدیک‌ترین مهلت‌ها را اول نشان می‌دهد.

### مراحل انجام

1. درخواست را باز کنید و پیش از پایان مهلت «لغو درخواست» را بزنید.
2. پس از پایان مهلت تا مشخص شدن نتیجهٔ ارسال، این درخواست‌ها در بخش جداگانه‌ای از «امروز» دیده می‌شوند.

### نمونهٔ عملی

سام در مهلت لغو متوجه می‌شود محل کار به شهر دیگری منتقل شده است. همان درخواست را باز و پیش از پایان مهلت لغو می‌کند.

وضعیت درخواست را ببینید تا از لغو آن مطمئن شوید. اگر رسید نشان می‌دهد درخواست ارسال شده، در رسانا انصراف دهید و وضعیت اشتراک اطلاعات را جداگانه بررسی کنید.

### بررسی نتیجه

پس از ارسال، از روی رسید «مدیریت درخواست‌ها در رسانا» را باز و پس گرفتن درخواست را تأیید کنید. توقف اشتراک‌گذاری و پس گرفتن درخواست دو کار جدا هستند. در هر دو حالت رسید را نگه می‌دارید.

> **نکتهٔ کاربردی**
>
> اگر دکمهٔ لغو را نمی‌بینید، ابتدا وضعیت ارسال را بررسی کنید. برای درخواست تحویل‌شده، در رسانا گزینهٔ پس گرفتن درخواست را انتخاب کنید.

### رابط‌ها و ابزارهای این کار

- [`GET /v1/submissions`](../../../apps/web/public/reference/index.html?lang=fa&product=jooya&section=api&item=get+%2Fv1%2Fsubmissions)
- [`POST /v1/submissions/{submission_id}/veto-cancel`](../../../apps/web/public/reference/index.html?lang=fa&product=jooya&section=api&item=post+%2Fv1%2Fsubmissions%2F%7Bsubmission_id%7D%2Fveto-cancel)
- [`jooya.get_application`](../../../apps/web/public/reference/index.html?lang=fa&product=jooya&section=tools&item=read+jooya.get_application)
- [`jooya.cancel_application`](../../../apps/web/public/reference/index.html?lang=fa&product=jooya&section=tools&item=write+jooya.cancel_application)

[صفحهٔ تعاملی](../../explore.html?lang=fa#guide/cancel) · [همهٔ قابلیت‌ها](features.md)

<a id="topic-send-yourself"></a>

## خودتان درخواست را بفرستید

<p align="center"><img src="../figures/guide-send-yourself.svg" alt="خودتان درخواست را بفرستید" width="496"></p>

کارفرما در رسانا نیست یا از جویا درخواست نمی‌گیرد.

### مراحل انجام

1. نامه را تأیید کنید، سپس نامه و راه تماس را از صفحهٔ درخواست کپی کنید و با ایمیل خودتان بفرستید.
2. بعد «فرستادم» را بزنید.

### نمونهٔ عملی

یک کتاب‌فروشی درخواست‌ها را با ایمیل می‌پذیرد. مینا نامه را تأیید می‌کند، نشانی کتاب‌فروشی را می‌سنجد و از ایمیل خودش می‌فرستد.

بعد از دیدن پیام در پوشهٔ ارسالی، در جویا ثبت کنید که مینا خودش آن را فرستاده است. برای پاسخ کتاب‌فروشی، صندوق ایمیلش را ببینید.

### بررسی نتیجه

جویا ثبت می‌کند که خودتان فرستاده‌اید و آن را در سقف شما حساب می‌کند. جواب کارفرما را نمی‌بیند.

> **نکتهٔ کاربردی**
>
> اگر نامه را کپی کرده‌اید و آن را در ایمیل‌های ارسال‌شده نمی‌بینید، پیش از ثبت ارسال در جویا، پوشهٔ پیش‌نویس‌ها را بررسی کنید.

### رابط‌ها و ابزارهای این کار

- [`GET /v1/submissions/{submission_id}/package`](../../../apps/web/public/reference/index.html?lang=fa&product=jooya&section=api&item=get+%2Fv1%2Fsubmissions%2F%7Bsubmission_id%7D%2Fpackage)
- [`POST /v1/submissions/{submission_id}/mark-sent`](../../../apps/web/public/reference/index.html?lang=fa&product=jooya&section=api&item=post+%2Fv1%2Fsubmissions%2F%7Bsubmission_id%7D%2Fmark-sent)
- [`jooya.get_application`](../../../apps/web/public/reference/index.html?lang=fa&product=jooya&section=tools&item=read+jooya.get_application)
- [`jooya.mark_application_sent`](../../../apps/web/public/reference/index.html?lang=fa&product=jooya&section=tools&item=read+jooya.mark_application_sent)

[صفحهٔ تعاملی](../../explore.html?lang=fa#guide/send-yourself) · [همهٔ قابلیت‌ها](features.md)

<a id="topic-stop"></a>

## توقف و راه‌اندازی دوباره

<p align="center"><img src="../figures/guide-stop.svg" alt="توقف و راه‌اندازی دوباره" width="496"></p>

دکمهٔ «توقف» پس از شروع، بالای همهٔ صفحه‌هاست.

### مراحل انجام

1. «توقف» را بزنید، بگویید چه چیزی و تا کی متوقف شود و تأیید کنید.
2. برای ادامه، در پیام بالای صفحه «راه‌اندازی دوباره» را بزنید.

### نمونهٔ عملی

رضا یک درخواست در انتظار و یکی ارسال‌شده دارد. تصمیم می‌گیرد جست‌وجو را یک هفته متوقف کند. «توقف همه» را انتخاب می‌کند و مواردی را که لغو خواهند شد می‌خواند.

بعد از تأیید، پیام توقف و وضعیت هر دو درخواست را ببینید. هنگام ازسرگیری، آگهی‌های مورد علاقهٔ رضا را دوباره باز کنید چون درخواست‌های لغوشده برنمی‌گردند.

### بررسی نتیجه

درخواست‌های فرستاده‌نشده لغو می‌شوند و برنمی‌گردند. درخواست‌های فرستاده‌شده نزد کارفرما می‌ماند.

> **نکتهٔ کاربردی**
>
> اگر پس از شروع دوباره درخواستی را پیدا نمی‌کنید، سابقهٔ لغو آن را ببینید. پیش از آماده‌کردن درخواست تازه، آگهی را دوباره مرور کنید.

### رابط‌ها و ابزارهای این کار

- [`POST /v1/emergency/stop`](../../../apps/web/public/reference/index.html?lang=fa&product=jooya&section=api&item=post+%2Fv1%2Femergency%2Fstop)
- [`GET /v1/emergency/status`](../../../apps/web/public/reference/index.html?lang=fa&product=jooya&section=api&item=get+%2Fv1%2Femergency%2Fstatus)
- [`POST /v1/emergency/resume`](../../../apps/web/public/reference/index.html?lang=fa&product=jooya&section=api&item=post+%2Fv1%2Femergency%2Fresume)
- [`jooya.pause_jooya`](../../../apps/web/public/reference/index.html?lang=fa&product=jooya&section=tools&item=write+jooya.pause_jooya)
- [`jooya.get_jooya_status`](../../../apps/web/public/reference/index.html?lang=fa&product=jooya&section=tools&item=read+jooya.get_jooya_status)

[صفحهٔ تعاملی](../../explore.html?lang=fa#guide/stop) · [همهٔ قابلیت‌ها](features.md)

<a id="topic-chat"></a>

## گفت‌وگو با جویا

<p align="center"><img src="../figures/guide-chat.svg" alt="گفت‌وگو با جویا" width="496"></p>

وارد شوید. برای ضبط صدا، در مرورگر اجازهٔ میکروفون بدهید.

### مراحل انجام

1. بپرسید، آگهی بچسبانید یا «جست‌وجوی جدید» و «توقف همه‌چیز» را انتخاب کنید.
2. میکروفون را بزنید، حرف بزنید و دوباره بزنید تا تمام شود.

### نمونهٔ عملی

لیلا موقع تنظیم مشخصات در گفت‌وگو می‌گوید دنبال شغل طراحی دورکاری در شیراز است. متن تشخیص‌داده‌شده شهر دیگری را نشان می‌دهد، پس نام درست را تایپ می‌کند.

خلاصهٔ پایانی را پیش از تأیید مشخصات بخوانید. اگر شهر هنوز اشتباه است، پرسش‌ها را از ابتدا شروع و مشخصات درست را وارد کنید.

### بررسی نتیجه

پاسخ‌هایی که کنارشان «هوش مصنوعی نوشته است» آمده ممکن است اشتباه باشند؛ خود فرصت را هم ببینید. اگر صدایتان به متن تبدیل نشد، پیام را بنویسید.

> **نکتهٔ کاربردی**
>
> اگر گفتار به متن مبلغ حقوق یا نام شرکت را اشتباه نوشت، همان جزئیات را تایپ کنید و پیش از ادامه با آگهی تطبیق دهید.

### رابط‌ها و ابزارهای این کار

- [`POST /v1/chat/voice`](../../../apps/web/public/reference/index.html?lang=fa&product=jooya&section=api&item=post+%2Fv1%2Fchat%2Fvoice)
- [`POST /v1/chat/turns`](../../../apps/web/public/reference/index.html?lang=fa&product=jooya&section=api&item=post+%2Fv1%2Fchat%2Fturns)
- [`POST /v1/chat/confirm`](../../../apps/web/public/reference/index.html?lang=fa&product=jooya&section=api&item=post+%2Fv1%2Fchat%2Fconfirm)

[صفحهٔ تعاملی](../../explore.html?lang=fa#guide/chat) · [همهٔ قابلیت‌ها](features.md)

<a id="topic-data"></a>

## دریافت یا پاک کردن اطلاعات

<p align="center"><img src="../figures/guide-data.svg" alt="دریافت یا پاک کردن اطلاعات" width="496"></p>

وارد شوید و «حساب و اطلاعات من» را باز کنید.

### مراحل انجام

1. «دریافت اطلاعات من» را بزنید تا فایل را بگیرید.
2. برای پاک کردن، «پاک کردن اطلاعات من» را بزنید و تأیید کنید.

### نمونهٔ عملی

آرمان پیش از حذف داده‌های جویا می‌خواهد سابقهٔ جست‌وجوی بهارش را نگه دارد. فایلش را می‌گیرد و تا هنوز فهرست درخواست‌ها در دسترس است، آن را باز می‌کند.

در فایل دنبال درخواست بهاری موردنیازش بگردید. اگر آن را پیدا نکردید، حذف را به بعد موکول کنید. با حذف داده‌های جویا نمی‌شود درخواست ارسال‌شده را از کارفرما پس گرفت.

### بررسی نتیجه

اطلاعات پاک‌شده را نمی‌شود برگرداند. درخواست‌های فرستاده‌شده پیش کارفرما می‌ماند و حساب رسانای شما پاک نمی‌شود.

> **نکتهٔ کاربردی**
>
> برای وقفه در جست‌وجوهای روزانه و حفظ سابقه، از «توقف» استفاده کنید. فقط وقتی دیگر به سوابق جویا نیاز ندارید، اطلاعات را پاک کنید.

### رابط‌ها و ابزارهای این کار

- [`GET /v1/me/export`](../../../apps/web/public/reference/index.html?lang=fa&product=jooya&section=api&item=get+%2Fv1%2Fme%2Fexport)
- [`GET /v1/submissions`](../../../apps/web/public/reference/index.html?lang=fa&product=jooya&section=api&item=get+%2Fv1%2Fsubmissions)
- [`DELETE /v1/me`](../../../apps/web/public/reference/index.html?lang=fa&product=jooya&section=api&item=delete+%2Fv1%2Fme)
- [`jooya.export_my_data`](../../../apps/web/public/reference/index.html?lang=fa&product=jooya&section=tools&item=read+jooya.export_my_data)

[صفحهٔ تعاملی](../../explore.html?lang=fa#guide/data) · [همهٔ قابلیت‌ها](features.md)

<a id="topic-history"></a>

## دیدن جزئیات یک جست‌وجو

<p align="center"><img src="../figures/guide-history.svg" alt="دیدن جزئیات یک جست‌وجو" width="496"></p>

باید حداقل یک جست‌وجو انجام شده باشد.

### مراحل انجام

1. در «امروز» کنار جست‌وجوها «همه» را بزنید.
2. برای هر جست‌وجو می‌بینید جویا دنبال چه عنوان‌هایی گشته، هر شرط شما چند آگهی را کنار گذاشته و چند فرصت مانده است.

### نمونهٔ عملی

دو جست‌وجوی برنامه‌نویس موبایل برای سام نتیجه‌های خیلی متفاوتی داشته‌اند. در جست‌وجوهای اخیر، تعداد آگهی‌های حذف‌شده به دلیل حقوق را مقایسه می‌کند.

اگر علت تفاوت حداقل حقوق است، فقط با موافقت سام همان معیار را تغییر دهید. نتیجهٔ جست‌وجوی بعدی را برای همان عنوان شغلی با قبلی بسنجید.

### بررسی نتیجه

اگر شرطی زیادی سخت‌گیرانه است، آن را در «کار دلخواه من» یا «کارفرمایان مسدود» تغییر دهید و دوباره جست‌وجو کنید.

> **نکتهٔ کاربردی**
>
> اگر با تغییر چند شرط، نتیجه‌ها کمتر شد، دو گزارش جست‌وجو را مقایسه کنید. اول شرطی را اصلاح کنید که بیشترین آگهی‌های مناسب را حذف کرده است.

### رابط‌ها و ابزارهای این کار

- [`GET /v1/opportunities/hunts`](../../../apps/web/public/reference/index.html?lang=fa&product=jooya&section=api&item=get+%2Fv1%2Fopportunities%2Fhunts)
- [`GET /v1/opportunities/hunts/{run_id}`](../../../apps/web/public/reference/index.html?lang=fa&product=jooya&section=api&item=get+%2Fv1%2Fopportunities%2Fhunts%2F%7Brun_id%7D)
- [`PUT /v1/seekers/me/criteria`](../../../apps/web/public/reference/index.html?lang=fa&product=jooya&section=api&item=put+%2Fv1%2Fseekers%2Fme%2Fcriteria)
- [`jooya.list_job_searches`](../../../apps/web/public/reference/index.html?lang=fa&product=jooya&section=tools&item=read+jooya.list_job_searches)
- [`jooya.get_job_search`](../../../apps/web/public/reference/index.html?lang=fa&product=jooya&section=tools&item=read+jooya.get_job_search)

[صفحهٔ تعاملی](../../explore.html?lang=fa#guide/history) · [همهٔ قابلیت‌ها](features.md)

<a id="topic-copilot-permissions"></a>

## بررسی دسترسی‌های دستیار

<p align="center"><img src="../figures/guide-copilot-permissions.svg" alt="بررسی دسترسی‌های دستیار" width="496"></p>

با حساب خود وارد شوید. فقط دستیار رسانا می‌تواند این دسترسی‌ها را برای جویا درخواست کند.

### مراحل انجام

1. دربارهٔ آماده‌کردن پیش‌نویس، خواندن ترجیحات و تغییر تنظیمات جست‌وجو جداگانه تصمیم بگیرید.
2. پیش از تغییر، جست‌وجوهای ذخیره‌شده، شرط‌ها و کارفرمایان مسدود را بررسی کنید.

### نمونهٔ عملی

نیکا می‌خواهد بداند چرا جست‌وجوی ذخیره‌شده یک آگهی دورکاری را پیدا نکرده است. به دستیار اجازهٔ خواندن تنظیمات می‌دهد و اجازهٔ تغییرشان را خاموش می‌گذارد.

شهر گفته‌شده در پاسخ را با جست‌وجوی ذخیره‌شده بسنجید. اگر اصلاح لازم است، نیکا می‌تواند خودش در جویا آن را تغییر دهد و اجازهٔ تغییر بقیهٔ تنظیمات را ندهد.

### بررسی نتیجه

پیش‌نویس ارسال نمی‌شود. برای ارسال، خودتان آن را در جویا یا گفت‌وگوی تأییدشده تأیید کنید. اختیار کارهای خودکار با شماست و می‌توانید دسترسی را در حساب رسانا لغو کنید.

> **نکتهٔ کاربردی**
>
> اگر دستیار شرط را می‌خواند ولی نمی‌تواند آن را تغییر دهد، دسترسی تغییر تنظیمات جست‌وجو را بررسی کنید یا همان مورد را خودتان در جویا اصلاح کنید.

### رابط‌ها و ابزارهای این کار

- [`GET /v1/searches`](../../../apps/web/public/reference/index.html?lang=fa&product=jooya&section=api&item=get+%2Fv1%2Fsearches)
- [`GET /v1/rules`](../../../apps/web/public/reference/index.html?lang=fa&product=jooya&section=api&item=get+%2Fv1%2Frules)
- [`jooya.list_saved_searches`](../../../apps/web/public/reference/index.html?lang=fa&product=jooya&section=tools&item=read+jooya.list_saved_searches)
- [`jooya.list_rules`](../../../apps/web/public/reference/index.html?lang=fa&product=jooya&section=tools&item=read+jooya.list_rules)

[صفحهٔ تعاملی](../../explore.html?lang=fa#guide/copilot-permissions) · [همهٔ قابلیت‌ها](features.md)

[معرفی](index.md) · **امکانات** · [دستیار و عامل‌ها](agents.md) · [رابط‌ها](interfaces.md) · [راه‌اندازی](deployment.md)
