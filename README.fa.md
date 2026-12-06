# Time Tracker

[English](README.md) | **فارسی**

<div dir="rtl">

یک برنامهٔ ثبت زمان مبتنی بر Workspace. کاربران با تیم خودشان workspace می‌سازند، کارها را در client، project و tag سازمان می‌دهند، با تایمر یا ثبت دستی زمان را ثبت می‌کنند و در یک timesheet روزانه و هفتگی مرورش می‌کنند.

> **بخش من:** کل بک‌اند (REST API، طراحی دیتابیس، سطح دسترسی‌ها، کارهای پس‌زمینه، تست‌ها و راه‌اندازی Docker).
> **بخش من نیست:** فرانت. فرانت پروژهٔ متن‌باز Qlockify (React) است که من آن را به API خودم وصل کرده‌ام. بخش [Credits](#credits) را ببینید.

</div>

![Timesheet](docs/screenshots/08-timesheet.png)

<div dir="rtl">

## برنامه چطور کار می‌کند

یک مرور مرحله‌به‌مرحلهٔ برنامه. زیر هر عکس توضیح داده‌ام که بک‌اند پشت آن صفحه چه کاری انجام می‌دهد.

### ۱. ورود

</div>

![Landing page](docs/screenshots/01-landing.png)

<div dir="rtl">

صفحهٔ اول فرانت.

</div>

![Sign in](docs/screenshots/02-login.png)

<div dir="rtl">

کاربر با شماره موبایل و رمز عبور ثبت‌نام و وارد می‌شود. API یک access token کوتاه‌مدت و یک refresh token (JWT) برمی‌گرداند. با logout، refresh token در blacklist قرار می‌گیرد و endpoint ورود محدودیت تعداد درخواست (rate limit) دارد.

### ۲. ساخت workspace و دعوت اعضا

</div>

![Create workspace](docs/screenshots/03-workspace-create.png)

<div dir="rtl">

همه‌چیز در برنامه داخل یک workspace است. موقع ساخت، نام، توضیح و تصویر می‌دهید و بقیهٔ کاربران را با شماره موبایلشان پیدا می‌کنید. جستجوی کاربر rate limit دارد و فقط چند فیلد عمومی از کاربران فعال را برمی‌گرداند.

</div>

![Workspace roles](docs/screenshots/04-workspace-roles.png)

<div dir="rtl">

هر عضو یک نقش دارد: **Owner**، **Admin** یا **Member**. API نقش را در هر درخواست بررسی می‌کند. فقط Owner می‌تواند نقش Owner بدهد.

### ۳. تعریف client، tag و project

</div>

![Clients](docs/screenshots/05-clients.png)

<div dir="rtl">

**Clientها** نام، توضیح و تصویر اختیاری دارند. لیست جستجو، مرتب‌سازی و صفحه‌بندی دارد. ساخت client و project فقط برای Admin و Owner آزاد است.

</div>

![Tags](docs/screenshots/06-tags.png)

<div dir="rtl">

**Tagها** رنگ دارند و برای برچسب‌زدن ورودی‌های زمان استفاده می‌شوند. هر عضوی می‌تواند tag بسازد.

</div>

![Projects](docs/screenshots/07-projects.png)

<div dir="rtl">

**Projectها** به یک client تعلق دارند. می‌توانید بر اساس client فیلترشان کنید و پروژه‌های تمام‌شده را آرشیو کنید (پروژه‌های آرشیو‌شده تا وقتی کلید را روشن نکنید دیده نمی‌شوند).

هر بار که client، tag یا project ساخته شود، API از طریق یک task در Celery برای اعضای workspace نوتیفیکیشن می‌سازد (مرحلهٔ ۵).

### ۴. ثبت زمان

</div>

![Timesheet](docs/screenshots/08-timesheet.png)

<div dir="rtl">

تایمر را از نوار بالا (توضیح، project و tag) شروع کنید یا ورودی را دستی اضافه کنید. timesheet پایین آن قابل جستجو است و می‌شود بر اساس تاریخ، client، project و tag فیلترش کرد. API ورودی‌ها را بر اساس روز گروه‌بندی می‌کند و مجموع زمان هر روز و هفته را برمی‌گرداند.

</div>

![Timer stopped](docs/screenshots/09-timer-stopped.png)

<div dir="rtl">

با توقف تایمر، ورودی ذخیره می‌شود. هر کاربر هم‌زمان فقط یک تایمر در حال اجرا دارد. این قانون با constraint در دیتابیس تضمین شده، پس وقتی دو درخواست هم‌زمان برسند هم رعایت می‌شود.

### ۵. نوتیفیکیشن‌ها و پنل ادمین

</div>

![Admin: notifications](docs/screenshots/11-admin-notifications.png)

<div dir="rtl">

رویدادهایی مثل «New client added»، «New tag added» و «New project added» به‌صورت نوتیفیکیشن ذخیره می‌شوند و برای هر کاربر وضعیت خوانده یا نخوانده دارند. فرانت نوتیفیکیشن‌های جدید را به‌صورت زنده با Server-Sent Events (SSE) می‌گیرد. این عکس پنل ادمین Django است که داده‌های ساخته‌شده توسط API را نشان می‌دهد.

</div>

![Admin: time entries](docs/screenshots/10-admin-time-entries.png)

<div dir="rtl">

ورودی‌های زمانِ timesheet در PostgreSQL با workspace، کاربر، project، زمان شروع و زمان پایان ذخیره می‌شوند. پنل ادمین برای بررسی داده‌ها و پشتیبانی مفید است.

## امکانات

- **احراز هویت:** ثبت‌نام، ورود، refresh توکن و خروج (JWT). با خروج توکن‌ها blacklist می‌شوند. ورود و جستجوی کاربر rate limit دارند.
- **Workspace و نقش‌ها:** هر workspace یک Owner، تعدادی Admin و تعدادی Member دارد. سطح دسترسی در هر endpoint بررسی می‌شود.
- **Client، project و tag:** مخصوص هر workspace، با جستجو، مرتب‌سازی، صفحه‌بندی و soft delete. Projectها قابل آرشیو هستند.
- **ثبت زمان:** شروع و توقف تایمر یا افزودن دستی ورودی.
- **Timesheet:** ورودی‌ها به‌صورت روزانه و هفتگی گروه‌بندی می‌شوند، با جستجو و فیلتر بر اساس تاریخ، client، project و tag.
- **نوتیفیکیشن:** با Celery ساخته و با Server-Sent Events (SSE) زنده تحویل داده می‌شوند. یک job در Celery beat هر ساعت نوتیفیکیشن‌های خوانده‌شدهٔ قدیمی را پاک می‌کند.
- **تست:** ۱۷۸ تست خودکار (pytest) که روی SQLite و PostgreSQL پاس می‌شوند.

## معماری

</div>

```mermaid
flowchart LR
  Browser --> Frontend["React app (nginx)"]
  Frontend -->|REST + JWT| API["Django REST API"]
  API --> DB[("PostgreSQL")]
  API --> Redis[("Redis: cache + broker")]
  Redis --> Worker["Celery worker + beat"]
  Worker --> DB
  API -.->|SSE| Browser
```

<div dir="rtl">

ساختار کد:

</div>

```
backend/
  apps/      users, workspaces, clients, projects, tags, time_entries, notifications
  config/    settings (development / base / test) and Celery setup
  core/      shared helpers: pagination, cache keys, permissions
frontend/    Qlockify React client (not my code)
docker-compose.yml    db, redis, web, worker, beat, frontend
```

<div dir="rtl">

## تصمیم‌های طراحی

- **فقط یک تایمر در حال اجرا برای هر کاربر، با تضمین دیتابیس.** یک partial unique constraint (`end_time IS NULL` و حذف‌نشده) حتی با دو درخواست هم‌زمان این قانون را نگه می‌دارد. API خطای دیتابیس را به یک `400` تمیز تبدیل می‌کند، نه `500`.
- **ایندکس برای کوئری‌های پرتکرار.** ایندکس ترکیبی روی ورودی‌های زمان `(user, workspace, start_time)`، روی نوتیفیکیشن‌ها `(user, is_read)` و روی عضویت‌های فعال.
- **کش timesheet، ولی نه تایمر در حال اجرا.** timesheet گروه‌بندی‌شده با کلیدهای hash‌شده در Redis کش می‌شود. تایمر در حال اجرا کش نمی‌شود، چون فرانت ساعت زنده‌اش را از زمان سرور در همان پاسخ شروع می‌کند.
- **SSE به‌جای WebSocket.** نوتیفیکیشن‌ها فقط از سرور به مرورگر می‌روند، پس SSE ساده‌تر است. مرورگر با `EventSource` نمی‌تواند هدر `Authorization` بفرستد، برای همین API اول یک توکن کوتاه‌مدت مخصوص stream می‌دهد.
- **نقش‌ها با قوانین روشن.** Owner، Admin و Member. فقط Owner می‌تواند نقش Owner بدهد. Memberها می‌توانند tag بسازند ولی client یا project نه. هیچ آیتمی بعد از ساخته شدن به workspace دیگری منتقل نمی‌شود.
- **اعتبارسنجی واقعی آپلود.** عکس پروفایل با `ImageField` بررسی می‌شود، پس فایل متنی که پسوندش `.png` شده رد می‌شود. رمز عبور از validatorهای Django رد می‌شود، از جمله شباهت به اطلاعات خود کاربر.
- **Rate limiting.** محدودیت جداگانه برای احراز هویت و جستجوی کاربر (برای سخت‌تر کردن شناسایی کاربران). هدر `Retry-After` از طریق CORS در دسترس فرانت است.

## اجرا با Docker


</div>

```bash
git clone https://github.com/saba-sbe/Time-Tracker.git
cd Time-Tracker
cp .env.example .env     
docker compose up --build
```

<div dir="rtl">

بعد از اجرا، این آدرس‌ها را باز کنید:

</div>

| What | Address |
|------|---------|
| App | http://localhost:3000 |
| API | http://localhost:8000/api/ |
| Admin | http://localhost:8000/admin/ |

<div dir="rtl">

## محدودیت‌های شناخته‌شده

- استریم SSE هر ۲ ثانیه دیتابیس را چک می‌کند و حدود ۲۵ ثانیه باز می‌ماند، بعد مرورگر دوباره وصل می‌شود. Redis pub/sub رویدادها را فوری می‌فرستد و منابع کمتری مصرف می‌کند.
- در Docker، خود Django فایل‌های آپلودشده را سرو می‌کند. برای دمو مشکلی ندارد؛ در production باید از object storage (مثل S3) یا nginx استفاده شود.
- دموی آنلاین وجود ندارد. پروژه به‌صورت محلی با Docker اجرا می‌شود.

## تکنولوژی‌ها

Python 3.12، Django 5.2، Django REST Framework، SimpleJWT، PostgreSQL 16، Redis، Celery، gunicorn، pytest، Docker Compose.
فرانت: React، TypeScript، Vite، nginx.

## Credits

فرانت از پروژهٔ [Qlockify](https://git.amiirkhl.ir/Qlockify/qlockify-frontend-deployment) گرفته شده است. توضیح اصلی آن در [`frontend/README.md`](frontend/README.md) است. من فقط چند چیز کوچک (تنظیمات build و مقدار پیش‌فرض stage ویژگی‌ها) را تغییر داده‌ام تا با بک‌اند من کار کند.

</div>
