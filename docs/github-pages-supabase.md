# GitHub Pages + Supabase leaderboard

Статика остаётся в `dist/` после `python3 scripts/build_site.py`. GitHub Pages раздаёт
готовые HTML-файлы, а Supabase хранит только таблицу лидеров. Прогресс по-прежнему
лежит в localStorage браузера каждого ученика; на главной странице он агрегируется
по шести предметам и при заданном нике отправляется в Supabase.

## 1. Создать таблицу в Supabase

В Supabase Dashboard: New project → SQL Editor → выполнить SQL ниже.

```sql
create table if not exists public.leaderboard_entries (
  player_id uuid primary key,
  display_name text not null check (char_length(display_name) between 2 and 24),
  xp integer not null default 0 check (xp >= 0),
  level integer not null default 1 check (level between 1 and 10),
  best_streak integer not null default 0 check (best_streak >= 0),
  total_correct integer not null default 0 check (total_correct >= 0),
  total_answered integer not null default 0 check (total_answered >= 0),
  accuracy numeric(5,2) not null default 0 check (accuracy >= 0 and accuracy <= 100),
  achievements_count integer not null default 0 check (achievements_count >= 0),
  subjects_started integer not null default 0 check (subjects_started >= 0),
  updated_at timestamptz not null default now()
);

alter table public.leaderboard_entries enable row level security;

drop policy if exists "leaderboard public read" on public.leaderboard_entries;
create policy "leaderboard public read"
on public.leaderboard_entries
for select
using (true);

drop policy if exists "leaderboard public insert" on public.leaderboard_entries;
create policy "leaderboard public insert"
on public.leaderboard_entries
for insert
with check (char_length(display_name) between 2 and 24);

drop policy if exists "leaderboard public update" on public.leaderboard_entries;
create policy "leaderboard public update"
on public.leaderboard_entries
for update
using (true)
with check (char_length(display_name) between 2 and 24);

create index if not exists leaderboard_entries_xp_idx
on public.leaderboard_entries (xp desc, best_streak desc, updated_at asc);
```

## 2. Забрать ключи Supabase

Project Settings → API:

- Project URL, например `https://abcdefghijk.supabase.co`
- `anon` public key

Anon key в этом сайте публичный по дизайну: он вшивается в статические HTML.
Защита — RLS-политики выше и случайный `player_id` в браузере ученика. Это
подходит для классного лидерборда, но не защищает от подделки XP человеком,
который специально откроет DevTools.

## 3. Опубликовать на GitHub Pages

Репозиторий уже подготовлен локально. Дальше нужны твой GitHub-аккаунт и remote:

```bash
cd ~/study/exam-prep
git remote add origin https://github.com/ТВОЙ_ЛОГИН/exam-prep.git
git push -u origin main
```

В GitHub-репозитории:

1. Settings → Secrets and variables → Actions → Variables → New repository variable:
   - `SUPABASE_URL` = Project URL из Supabase
   - `SUPABASE_ANON_KEY` = anon public key
   - `SUPABASE_TABLE` = `leaderboard_entries` (можно пропустить, это значение по умолчанию)
2. Settings → Pages → Build and deployment → Source: **GitHub Actions**.
3. Actions → запустить workflow **Deploy exam-prep to GitHub Pages** или сделать push в `main`.

Ссылка будет вида `https://ТВОЙ_ЛОГИН.github.io/exam-prep/`.

Workflow `.github/workflows/deploy-pages.yml` сам запускает `scripts/build_site.py`
и деплоит папку `dist/`. Поэтому `dist/` в `.gitignore`.

## 4. Локальный вариант без GitHub Actions

Заполни `leaderboard.config.json`:

```json
{
  "supabaseUrl": "https://abcdefghijk.supabase.co",
  "anonKey": "eyJ...",
  "table": "leaderboard_entries"
}
```

Затем:

```bash
python3 scripts/build_site.py
cd dist && python3 -m http.server 8765 --bind 127.0.0.1
```

Переменные окружения имеют приоритет над файлом:

```bash
SUPABASE_URL=... SUPABASE_ANON_KEY=... python3 scripts/build_site.py
```

## 5. Как работает лидерборд

- На главной странице ученик один раз вводит ник. Он сохраняется в
  `localStorage` ключом `kzprep.leaderboard.player.v1` вместе со случайным UUID.
- XP, уровень, лучшая серия, правильные/всего ответы, точность, число
  достижений и число начатых предметов суммируются из шести локальных
  хранилищ предметов.
- Главная страница отправляет строку в Supabase при открытии и при сохранении ника.
- Страницы предметов вызывают синхронизацию после сохранения прогресса
  (`saveStore`), если ник уже задан.
- Без ника и без Supabase-конфига сайт продолжает работать офлайн как раньше:
  таблица покажет только локальную строку текущего браузера.

## 6. Сброс таблицы

В Supabase SQL Editor:

```sql
truncate public.leaderboard_entries;
```


## Лидерборды по предметам (добавить 6 колонок)

Сайт уже умеет отправлять XP по каждому предмету полями `xp_algebra`, `xp_physics`,
`xp_biology`, `xp_chemistry`, `xp_kazakh`, `xp_history`. Пока этих колонок нет в таблице,
сайт сам откатывается к общей таблице (ошибки не будет). Чтобы включить отдельные зачёты,
выполни в Supabase → SQL Editor (минута):

```sql
alter table public.leaderboard_entries
  add column if not exists xp_algebra   int not null default 0 check (xp_algebra >= 0),
  add column if not exists xp_physics   int not null default 0 check (xp_physics >= 0),
  add column if not exists xp_biology   int not null default 0 check (xp_biology >= 0),
  add column if not exists xp_chemistry int not null default 0 check (xp_chemistry >= 0),
  add column if not exists xp_kazakh    int not null default 0 check (xp_kazakh >= 0),
  add column if not exists xp_history   int not null default 0 check (xp_history >= 0);
```

После этого на главной появятся плашки-фильтры «Все предметы / Алгебра / Физика / …»,
и выбор предмета пересортирует таблицу по XP именно этого предмета. Участники подтянутся
при следующем сохранении результата со своих устройств.
