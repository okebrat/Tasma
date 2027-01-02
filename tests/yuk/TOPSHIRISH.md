# P2P chegarasi: topshirish (2027-01-02, 12:55 UTC)

Ish egasining so'zi bilan shu joyda to'xtatildi. Chiqarilmagan, main'ga tegilmagan (main = ea1be8c, 1.36.0).

**Kod:** `3f85de3` (1.36.0 ustida, bitta toza commit). Undan keyingi commitlar vaqtinchalik: `.github/workflows/yuk.yml` va `tests/yuk/`. Chiqarishda faqat `3f85de3` olinadi.

## Nima qilindi
- `app/peers.py` (yangi): tomoshabinlarni tanishtiruvchi alohida dastur, xotirada, har ikki yadroga bittadan. Uni `p2p.crew` yuritadi (panelda tasma-stats, node'da tasma-node ichida). nginx `/play/peers/` ni `/run/tasma-stats/peersK.sock` ga uzatadi.
- Chegara yozib qo'yilmagan: bitta so'rovga ketgan protsessor vaqti va bo'sh xotiradan hisoblanadi. Birdan kirgan to'lqinda yangilari bir daqiqacha keyin qayta so'raydi.
- `p2p.place`: avval panel, u 70% (300 dan ko'p odamli film) yoki 95% to'lgach node. Sig'maganlar serverdan ko'radi.
- Efir yig'indilari ro'yxatning o'zida (`#EXT-X-TASMA-SUMS`), har bo'lak uchun panelga so'rov ketmaydi.
- nginx: 768 o'rniga 16384 ulanish (egasi o'zgartirmagan bo'lsa). Panelda "Hozirgi joy" qatori, 6 tilda.

## O'lchangan (GitHub runner, server 2 yadroga cheklangan, haqiqiy o'rnatish va TLS, tomoshabinlar dastur bilan taqlid qilingan, hammasi bitta filmda)
| | natija |
|---|---|
| 1.35.0, 5 000 kishi | ~120-190 so'rov/s, javob ~10 s, panel 500 xato bera boshladi |
| yangi, 60 000 kishi | xato 0, javob 1 ms, panel 6 ms; tanishtiruvchi 19%, nginx 40% (bitta yadrodan) |
| yangi, 110 000 kishi (160 s da kirdi) | kirishda 11 031 ta 502, p99 5-7 s, keyin tiklandi; 85 010 kishi sig'di, panel p99 182 ms |
| yangi, 30 000 kishi 20 s da | xato 0, kirishda p99 638 ms |
| `/play` (film ochish) | ~775-940 ta/s: birdan kirish tezligini shu cheklaydi |

Bu o'lchovlar `73104e1` da, FULL = 0.5 bilan. Undan keyin FULL 0.25 ga tushirildi (chegara ikki barobar ehtiyotkor); **shu holat yuk ostida o'lchanmagan.**

## O'tgan va o'tmagan sinovlar
- `f9ae6c1` (1.35.1 ustida) to'liq CI: 11 tadan 10 tasi o'tdi, shu jumladan panel + 2 node: panel dasturi to'xtatilganda ikki brauzerni node tanishtirdi va bo'laklar tomoshabindan keldi.
- **Yiqilgan: "Jonli efir 22.04"**, "orqaga qaytgan tomoshabin bo'laklarni boshqasidan oldi": ikki tomoshabin 120 soniyada umuman topishmadi (known 0). 26.04 da shu sinov o'tdi. Sababi tekshirilmagan: kodimdagi xatomi yoki sinovdagi tasodifmi, noma'lum.
- `3f85de3`: faqat mahalliy sinovlar o'tdi (tests/peers.py, p2p24.js, lang.py). To'liq CI to'xtatildi, ya'ni 1.36.0 bilan birga haqiqiy serverda sinalmagan.
- Sinalmagan: haqiqiy tomoshabinlar, bir yadroli server, node'ning o'zi yuk ostida, paneldagi yangi qatorning rasmi (sinovi yozilgan, ishlamadi hali).

## Keyingi qadamlar
1. Jonli efir 22.04 dagi yiqilish sababini topish (birinchi qarash joyi: `Book.find` dagi first/last shartlari va `tests/efirserver.py` dagi orqaga qaytish masofasi).
2. `3f85de3` ni eng yangi main ustiga rebase qilib, to'liq CI va yuk sinovi.
3. Paneldagi "Hozirgi joy" rasmini ko'rish (kompyuter va telefon).
4. VERSION va 6 tildagi CHANGELOG (tayyor qatorlar: `CHANGELOG-qatorlari.md`). Undagi "60 000" soni FULL = 0.25 bilan qayta tekshirilsin: bitta film bitta dasturga tushadi.
5. Vaqtinchalik fayllarsiz chiqarish, keyin PR #1 da Astra'ga xabar.

## Tuzoqlar
- Squash qilishdan oldin main'ni qarang: 1.36.0 ustiga eski daraxt bilan squash qilinganda AI subtitr o'chib ketgan commit chiqdi (`99fb9c9`, `e66915c`). Ularni ishlatmang.
- `o.at` p2p.js da allaqachon funksiya, shuning uchun manzil `url` deb nomlangan.
- systemd 1024 ta fayl beradi: peers.py uni o'zi oshiradi, aks holda katta to'lqinda hech kimga javob bermaydi.
- Flask'dagi `/play/peers/` 503 qaytarishi shart: 404 bo'lsa, ochiq sahifalar P2P'ni butunlay yopadi.
- `yuk.yml` shu branchga har push'da ishga tushadi; `[skip ci]` yozilsa, ishlamaydi.
