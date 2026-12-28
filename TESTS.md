# Sinov hisoboti · 0.3.1

Ovoz sinovlari sun’iy nutq bilan bajarildi. Natijalarni jonli foydalanuvchi ovozining aniqligi sifatida talqin qilmang. Windows uchun mahalliy ishga tushirish va ikkala platformada jismoniy mikrofon bilan tekshirish ochiq qolgan.

## Asosiy natijalar

| Tekshiruv | Natija |
| --- | --- |
| Linux buyruq, holat, qoralama, nishon va himoya testlari | 125/125 |
| Windows uchun Go mantiqi va signallarni ajratish testlari Linux’da | 15/15, Vosk bilan sinov ham ishladi |
| Windows x64 | Go vet o‘tdi. PE32+ GUI, ichki buyruqlar, 4 DLL, kerakli funksiyalar, litsenziyalar va model xeshlari tekshirildi |
| Debian amd64 | 41 fayl, manba va model to‘liq mos, o‘rnatish skriptlari yo‘q |
| APT sinovi | Sinov tizimida 1 ta yangi paket, 0 ta olib tashlash, 0 ta yangilash |
| Linux ishga tushirish | Xfce Whisker menyusi → ilova → mahalliy namuna → bitta tinglash tugmasi → ikkita alohida ijobiy buyruq |

## Linux menyusi va audio

DEB vaqtinchalik ildizga chiqarildi. Menyudagi `Exec` yo‘liga faqat sinov papkasining prefiksi qo‘shildi. Paketning asl bajariluvchi fayli va Python manbasi ishladi. X11 ekrani, foydalanuvchi papkasi, D-Bus hamda PulseAudio serveri alohida edi. Ovoz manbai yagona sun’iy monitor edi.

- Dastlab kirish oqimlari soni 0. Mikrofonsiz tekshiruv o‘zbekcha namunani tanidi va hech narsa ochmadi.
- Bir marta yoqilgach, 1 ta oqim ishladi. Diktovka tasdig‘ini kutish vaqtida inkor gapi Mousepad’ni ochmadi. «Bekor qilish» bilan oddiy tinglashga qaytildi.
- Tugallanmagan ibora, uyg‘otish so‘zidan keyingi 1000 va 1400 ms pauzalar uchun 0 ta ishga tushish va 0 ta taklif kuzatildi.
- Oddiy buyruq bitta Galculator oynasini ochdi. 620 ms pauzali buyruq yana bitta yangi oyna ochdi. Har safar alohida jarayon tekshirildi. O‘lchangan 5.192 va 5.493 soniya ichiga sinov oldi sukuti, butun nutq, nutq tugashini kutish va oynani tekshirish ham kiradi.
- 16 kHz, 35 soniya, 0 ta kechikkan blok. Asosiy jarayonning kuzatilgan eng yuqori rezident xotirasi 298280 KiB (taxminan 291 MiB). To‘xtatilgach, oqimlar soni 0 ga qaytdi.
- Oxirgi paket tizimga o‘rnatilmadi. Boshqa ish stollari, X11’dan tashqari seanslar yoki yangi o‘rnatilgan Ubuntu tizimida ayni natija kafolatlanmaydi.

## Windows mantiqi

`MARJONA_REPLAY=1` Windows uchun Go kodida sun’iy WAV’dan ovoz bo‘laklarini ajratadi. Shu bo‘laklarni Linux libvosk bir xil o‘zbek modeli va Windows lug‘ati yordamida tahlil qiladi. Qaror yana Go kodida tekshiriladi. Oddiy va 620 ms pauzali namuna bittadan kalkulyator amali sifatida qabul qilindi. Tugallanmagan ibora, faqat uyg‘otish so‘zi, 1 va 1.4 soniyali tanaffuslarda 0 ta amal. Tashqi dasturlar bu sinovda ochilmadi.

Mahalliy ishlab chiqish to‘plamida 50 ta eSpeak NG namunasi ikki xil tezlikda tekshirildi. Aralash 68 ta buyruqqa Windows’da qo‘llanmaydiganlari va ataylab ovoz bilan tasdiqlanmaydiganlari ham kiradi. Qayta tahlil qo‘shilgach, mos kelgan natija 21/68 dan 23/68 ga ko‘tarildi. 45 ta buyruq rad etildi. 32 ta salbiy yoki begona namunada 0 ta xato moslik. 18 ta turlicha kalkulyator gapidan 5 tasi tanildi, ulardan 3 tasi bevosita ochish shartiga mos keldi. Qayta tahlil faqat dastlabki iborada to‘liq fe’l bo‘lsa ishlaydi va ikkala natija mos tushganda ham faqat ekrandagi taklifga olib keladi. Bu qo‘shimcha to‘plam paketga kiritilmagan.

## Diktovka chegaralari

Erkin o‘zbekcha diktovka tajribaviy. O‘sha kichik modelni grammatik cheklovsiz 7 ta sun’iy gapda tekshirganda 36 ta tayanch so‘zga 30 ta tahrir xatosi to‘g‘ri keldi (WER 83.3%). WER almashtirish, o‘chirish va qo‘shish sonini tayanch so‘zlar soniga bo‘ladi. Bu kichik sinov inson ovozi uchun umumiy baho bera olmaydi. Tezlik, tovush balandligi va filtrlar ishonchli yutuq bermadi. Ular standart sozlamalarga kiritilmadi.

## Keyingi mahalliy tekshiruv

1. Windows’da EXE xeshini tekshirib, `--self-test` chiqish kodini qayd eting. Oynani ochganda mikrofon o‘chiq tursin.
2. Faqat foydalanuvchi ixtiyoriy ravishda yoqqanida qisqa buyruq, inkor va tugallanmagan iborani tekshiring. Audio yozuvini saqlash talab qilinmaydi.
3. Qidiruv rejasi paytida «tasdiqlamayman» deng. Hech narsa yuborilmasin. Tasdiq tugmasini bosmasdan bekor qiling.
4. Ilovadan chiqqach, oqim to‘xtaganini tekshiring. Windows’ning WinMM, ekran masshtabi, haqiqiy Calculator ochilishi va vaqtinchalik modelning tozalanishi alohida tekshirilishi kerak.
