# Bolam Assistant
Universal o‘zbekcha desktop yordamchi va animatsion pet. Bu repodagi avvalgi Marjona Voice 0.3.1 kodi tarixda va eski relizlarda saqlanadi; yangi faol loyiha `bolam/` papkasida.

## AI arxivi va qaytariladigan Linux yangilanishi

[Mahalliy demo, moslik jadvali va tiklash](bolam/ARCHIVE.md) · [O‘rnatish va sinov](bolam/README.md)

Sozlamalardagi **AI arxivi** yoki `/arxiv kodni tekshir` yordamida boshlang. Modellar faqat aniq tanlovdan keyin yuklanadi. Normal rejimda pet muloyim, JARVIS ovozi Aoede. Xabar yuborish haqiqiy hisobga ulanmagan. Ushbu manba nusxasi faol launcher yoki profilni almashtirmaydi.

## Bolam 1.1.1 — Linux sinov versiyasi
- Linux GTK/X11 pet: 85 poza, yurish, tirmashish, o'tirish, sakrash, uloqtirish va qaytish; odatiy, sho‘x va ixtiyoriy injiq hazil rejimi.
- Akrom Rustamov JARVIS v2.0.4 (MIT, aniq upstream commit `a4d4c233a036d607a164e8eee0f9a4e95352ad40`) bilan integratsiya. JARVIS manbasi upstream’dan olinadi; ushbu repo Bolam plagini va tekshirilgan o‘zgarishlarni saqlaydi.
- Oltita oldindan belgilangan pet reaksiyasi to‘g‘ridan-to‘g‘ri ishlaydi. Boshqa tashqi plagin, fayl va xavfli tizim amallarining asl tasdiqlash himoyasi saqlanadi.
- Linux X11 kursor kuzatuvchisi input muammosini oldini olish uchun haqiqiy QWidget kursoriga almashtirildi; tasdiqlash dialogi alohida oynada ochiladi.
- Gemini kaliti foydalanuvchining o‘z Google AI Studio loyihasiga tegishli. Kalitlar, shaxsiy suhbatlar va konfiguratsiya repoga kiritilmaydi. Bepul tarif limitli, cloud xizmatiga yuborilgan kontent Google mahsulotlarini yaxshilashda ishlatilishi mumkin; billing majburiy emas.

## Ishga tushirish
Linux Mint/Ubuntu X11: [o‘rnatish va test qo‘llanmasi](bolam/README.md). Windows alohida native pet manbasi: `bolam/windows/`. Windows JARVIS integratsiyasi va haqiqiy GUI sinovi hali tasdiqlanmagan, shuning uchun buni yakuniy Windows installer deb hisoblamang.

## Avvalgi versiya tekshiruvi
2027-01-02: Acer Linux Mint’da JARVIS UI va pet ochildi; Gemini 3.5 Flash-Lite haqiqiy HTTPS 200, o‘zbekcha javob; pip check; 137 passed/1 skipped, 11 subtests; bildirish dialogi confirm/cancel/close synthetic; haqiqiy X11 settings + 4 navigation + EXP/ACT/SYS 8/8; bridge 6/6. Yangi fonetik ko‘rsatma "Bolam" O — "ota" kabi, o‘ emas; real ovozda qayta sinov kerak. Mualliflik: JARVIS Akrom Rustamov, MIT litsenziya [bu yerda](bolam/jarvis/LICENSE-MIT).
