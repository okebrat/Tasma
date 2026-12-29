# Tasma — yuklash va statistika sinovlari

**2026-12-29 · `codex/tests` · 4 ta testdan 1 tasi o‘tdi, 3 tasi o‘tmadi.**

- Tekshirilgan commit — [`a7c742c2695a1520f7b3f29038b5903c38ce70af`](https://github.com/okebrat/Tasma/commit/a7c742c2695a1520f7b3f29038b5903c38ce70af)
- Ilova kodi — [`af35324`](https://github.com/okebrat/Tasma/commit/af35324c96a427688d62fef80f0134c6327ffba2), v1.19.8
- [GitHub Actions logi](https://github.com/okebrat/Tasma/actions/runs/52585849122/job/162714405649) · [Test kodi](https://github.com/okebrat/Tasma/blob/a7c742c2695a1520f7b3f29038b5903c38ce70af/tests/regressions.py)
- [Ubuntu va ikki node bilan alohida sinovlar](https://github.com/okebrat/Tasma/actions/runs/52585849259) yuqoridagi hisobga kirmaydi.

## Qayta ishga tushirish

Ubuntu 24.04 da repo ildizidan, tekshirilgan commitdagi fayllar bilan bajaring. Har bir test Flask test klienti va alohida vaqtinchalik SQLite bazasidan foydalanadi. Worker talab qilinmaydi.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install Flask==3.1.3
.venv/bin/python tests/regressions.py
```

Bitta sinovni bajarish uchun oxirgi buyruqqa `RegressionTests.test_last_chunk_atomic` kabi to‘liq test nomini qo‘shing.

## 1. Faqat oxirgi bo‘lak yozilganda navbatga o‘tish — FAIL

`test_last_chunk_atomic` · `app/app.py` → `upload_chunk`

1. 8 baytli faylning birinchi 4 baytini yuboring.
2. Test bazasida holatni `queued` ga o‘tkazuvchi UPDATE ni bekor qiladigan SQLite trigger yarating.
3. Qolgan 4 baytni yuboring. Triggerni olib tashlab, `received` va `status` ni o‘qing.

**Kutilgani.** Xatodan keyin `(4, uploading)` saqlanadi. Oxirgi bo‘lakni qayta yuborish `(8, queued)` holatini beradi.

**Chiqqani.** `(8, uploading)`. Hisoblagich 100% ga yetdi, video navbatga tushmadi. Test shu tekshiruvda to‘xtadi, qayta yuborish bosqichiga yetmadi. Xato SQL trigger bilan sun’iy hosil qilindi.

## 2. Teng hajmli boshqa fayldan davom ettirish — FAIL

`test_resume_without_content_proof` · `app/app.py` → `upload_start`, `upload_chunk`

1. `A.mp4` uchun 8 baytli yuklashni boshlab, `AAAA` yuboring.
2. O‘sha yuklash ID si bilan `B.mp4` nomi va 8 bayt hajmini ko‘rsatib, davom ettirishni so‘rang.
3. Server 4-pozitsiyani qaytargach, ikkinchi faylning qolgan `bbbb` baytlarini yuboring. Fayl va bazadagi holatni tekshiring.

**Kutilgani.** Aralash fayl tayyorlash navbatiga tushmasligi kerak. Asl fayl telefonda qayta nomlangan bo‘lsa, uni davom ettirish imkoniyati saqlanishi kerak.

**Chiqqani.** Diskda `AAAAbbbb`, bazada `(8, queued)`. Test API orqali klient harakatini takrorlaydi. Ikkinchi faylning bosh qismi serverga uzatilmaydi. Faqat nomlarni solishtirish mazmun bir xilligini tasdiqlamaydi.

## 3. Tarix tozalangach jami ko‘rishlar — FAIL

`test_total_views_survive_cleanup` · `app/stats.py` → `save`, `app/app.py` → `stats`

1. Bitta video uchun `stats.save` orqali 401 kun oldingi 17 ta ko‘rishni yozing.
2. Joriy vaqt uchun yana 3 ta ko‘rish yozing. Bu 400 kundan eski tarixni tozalaydi.
3. `GET /api/stats` javobidagi `views[vid]` ni o‘qing.

**Kutilgani.** “Jami” butun davrni anglatganda 17 + 3 = 20 saqlanadi.

**Chiqqani.** 3 qaytdi. Eski 17 ta ko‘rish tarix bilan birga hisobdan chiqdi. Agar mahsulot talabi faqat oxirgi 400 kunni ko‘rsatish bo‘lsa, paneldagi nom va test mezonini shunga moslashtirish kerak.

## 4. Asl faylni davom ettirish — PASS

`test_resume_original`

**Takrorlash.** 8 baytli `A.mp4` uchun `AAAA` yuboring. Shu nom va ID bilan davom ettiring. 4-pozitsiyadan `aaaa` yuboring.

**Kutilgani va chiqqani bir xil.** HTTP 200, diskda `AAAAaaaa`, bazada `(8, queued)`. Bu nazorat sinovi fayl nomi almashgan holatni qamramaydi.
