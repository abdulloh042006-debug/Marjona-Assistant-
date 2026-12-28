# Marjona Assistant

**0.3.1 · O‘zbekcha ovozli yordamchi · Linux x64 va Windows x64**

Marjona o‘zbekcha qisqa buyruqlarni shu kompyuterda taniydi. Internetdan foydalanmasdan kalkulyatorni ochish, vaqtni so‘rash va qoralama tayyorlash mumkin. Kichik Vosk modeli ikkala paketga ham kiritilgan. So‘zlashuv va diktovka hozircha tajriba bosqichida.

## Boshlash

1. Ilovalar menyusidan **Marjona Assistant**ni oching. Windows’da EXE faylni ishga tushiring. Dastlab mikrofon o‘chiq.
2. Avval **Mikrofonsiz sinov**ni bosing. Marjona sun’iy o‘zbekcha namunani taniydi. Bu sinov hech narsa ochmaydi.
3. Tinglashni xohlasangiz, **Mikrofonni yoqish**ni bir marta bosing. **Tinglayapman** yozuvi chiqishini kuting. Signal ko‘rsatkichi gapirganingizda harakatlanishi kerak.
4. **«Yordamchi, kalkulyatorni och»** deb bir jumlada ayting. «Yordamchi»dan so‘ng tabiiy qisqa pauza qilish mumkin. Aniq buyruq uchun tugmani ikkinchi marta bosish shart emas.
5. Tugatgach, **Mikrofonni o‘chirish**ni bosing. Ovoz orqali «Yordamchi, to‘xta» ham ishlatiladi. «Yordamchi, uxla» vaqtincha kutish rejimiga o‘tkazadi va mikrofonni ochiq qoldiradi. «Yordamchi, tingla» bilan qaytish mumkin.

## Paketlar

| Platforma | Fayl | Talab |
| --- | --- | --- |
| Linux Mint yoki Ubuntu | `marjona-assistant_0.3.1_amd64.deb` | x86-64, Python 3.10+, GTK 3, X11 va PulseAudio yoki unga mos PipeWire |
| Windows | `Marjona-Assistant-0.3.1-win-x64.exe` | Windows 10 yoki 11 x64 uchun yig‘ilgan. Haqiqiy Windows sinovi hali kerak |

### Linux

DEB turgan papkada terminal oching. Dastlab paket va uning bog‘liqliklarini ko‘ring. Administrator huquqi faqat o‘rnatish va olib tashlash paytida kerak.

```sh
apt install --simulate ./marjona-assistant_0.3.1_amd64.deb
sudo apt install ./marjona-assistant_0.3.1_amd64.deb
marjona-assistant --self-test
```

So‘ng foydalanuvchi hisobidan menyu orqali oching. Olib tashlash uchun `sudo apt remove marjona-assistant` buyrug‘idan foydalaning. Boshqa nusxalar, ish stoli mavzusi, klaviatura kombinatsiyalari va shaxsiy hujjatlar paketga kirmaydi. Eski qo‘lda o‘rnatilgan nusxani qoldirsangiz, menyuda ikki xil yozuv paydo bo‘lishi mumkin. Bir vaqtning o‘zida bitta tinglovchi ishlating.

Linux'da kalkulyator uchun Galculator, matn uchun Mousepad, fayllar uchun Thunar va brauzer uchun Firefox kerak. X11, AT-SPI yoki kerakli ilova mavjud bo‘lmasa, ba’zi amallar bajarilmaydi. Wayland uchun oynalarni boshqarish sinovdan o‘tmagan.

### Windows

EXE ko‘chma ilova. Python yoki Go o‘rnatish talab qilinmaydi. Oddiy foydalanuvchi sifatida oching. Ilova modelni zarur paytda vaqtinchalik alohida papkaga chiqaradi va odatiy yopilishda uni tozalaydi. Diskda kamida 250 MB bo‘sh joy qoldiring. Bu nashrda Authenticode imzosi yo‘q. Fayl manbasini va SHA-256 qiymatini tekshiring. Tizim himoyasini o‘chirmang.

PowerShell orqali mikrofonsiz sinov uchun chiqish kodi 0 bo‘lishi kerak.

```powershell
Get-FileHash .\Marjona-Assistant-0.3.1-win-x64.exe -Algorithm SHA256
$p = Start-Process .\Marjona-Assistant-0.3.1-win-x64.exe -ArgumentList '--self-test' -Wait -PassThru
$p.ExitCode
```

## Amallar va tasdiq

| Misol | Linux | Windows |
| --- | --- | --- |
| «Yordamchi, soat necha» | Mahalliy vaqt | Mahalliy vaqt |
| «Yordamchi, kalkulyatorni och» | Galculator | Calculator |
| «Yordamchi, fayllarni och» | Thunar | Tasdiqdan so‘ng Explorer |
| «Yordamchi, muharrir och keyin matn yoz» | Tasdiqdan so‘ng yangi Mousepad. Matn uchun yana tasdiq | Tasdiqdan so‘ng Notepad va ilova ichidagi qoralama |
| «Yordamchi, internetda qidir» | So‘rovni ayting va tasdiqlang | So‘rovni ayting, «Yakunlash» va «Tasdiqlash»ni bosing |
| «Yordamchi, hisoblagichni och keyin fayllarni och» | Avval reja ko‘rinadi | Avval reja ko‘rinadi |

Ovozdan kelgan «ha» yoki «tasdiqlayman» tasdiq tugmasini bosa olmaydi. Tasdiq oynasi 25 soniyada yopiladi. «Bekor qilish» bilan amal va qoralamani bekor qiling. Ko‘p bosqichli rejada ikkinchi qadam bajarilmasa, avval ochilgan dastur ochiq qolishi mumkin.

Linux’da ayrim aniq ochish, navigatsiya va ovoz balandligi buyruqlari darhol ishlaydi. Oynani yopish, boshqa ilovaga matn kiritish va qidirish uchun ekrandagi tasdiq kerak. Nishon o‘zgarsa, yozish va yopish bekor qilinadi. Windows’da dastur ochish va tashqi amallar uchun ham tasdiq kerak. Qisqa, ravshan kalkulyator buyrug‘i bundan mustasno. Ovoz o‘chirish va yoqish so‘rovlari Windows ovoz sozlamalarini ochadi.

## Diktovka va maxfiylik

- **Yangi diktovka**ni tanlang. Qisqa gaplarni alohida ayting. «Yordamchi, vergul», «Yordamchi, oxirgi so‘zni o‘chir», «Yordamchi, tamom» yordam beradi.
- Linux’da tasdiqlangan yangi Mousepad oynasi yoki mos ChatGPT qoralama maydoni tekshiriladi. Yozishdan oldin matnni o‘qing. Xato bo‘lsa, **Qayta aytish** yoki **Bekor qilish**ni tanlang. Windows matnni o‘z qoralamasida ko‘rsatadi. Kerakli qismini foydalanuvchi o‘zi ko‘chiradi. Tashqi oynaga yozish va yopish Windows nashrida yo‘q.
- Marjona mikrofon yozuvini faylga saqlamaydi, nutqni serverga uzatmaydi va almashuv buferini o‘qimaydi. Oyna tekshiruvi faol ilova, oynaning nomi, jarayon va tegishli maydon xususiyatlarini mahalliy tekshiradi. Ilova xabarni avtomatik yubormaydi.
- Qidiruv tasdiqlangach, so‘rov Google’ga brauzer orqali yuboriladi. Ochilgan sayt yoki tashqi ilovada o‘sha xizmatning maxfiylik qoidalari amal qiladi. Saqlanmagan hujjat yuzasidan ilovaning o‘z ogohlantirishini tekshiring.
- Parol, karta, maxfiy kod va shaxsiy ma’lumotlarni aytmang. Maxfiy so‘zlar filtri barcha holatni taniy olmaydi. Fon nutqi va shovqin xato tanishga olib kelishi mumkin.

## Muammo bo‘lsa

| Holat | Tekshirish |
| --- | --- |
| Mikrofon o‘chiq | Tinglash tugmasini bosing. Model ochilishini kuting. |
| Chiziq siljimaydi | Tizim kirish qurilmasi va ovoz darajasini tekshiring. |
| Signal baland yoki uzilib qoladi | Mikrofondan biroz uzoqlashing. Jim joyda qisqaroq gapiring. |
| Buyruq tanilmadi | «Yordamchi» va «och»ni aniq ayting. Uzoq tanaffusda buyruq bo‘linadi. |
| Qoralama noto‘g‘ri | Tasdiqlamang. Qayta ayting yoki qo‘lda yozing. |

[Sinovlar va cheklovlar](TESTS.md) · [Manbadan yig‘ish](BUILD.md) · [Litsenziya](LICENSE) · [Komponentlar](NOTICE)
