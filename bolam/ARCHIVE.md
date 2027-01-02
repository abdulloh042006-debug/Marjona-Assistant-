# JARVIS va Bolam uchun mahalliy AI arxivi

Linux sinov tarmog‘i JARVIS v2.0.4 manbasining `a4d4c233a036d607a164e8eee0f9a4e95352ad40` commitiga mos. Bu yerda adapterlar, testlar va yig‘ish ko‘rsatmalari bor. Vaznlar, arxivlar, shaxsiy profil, ovoz yozuvlari va kalitlar alohida saqlanadi.

## Birinchi sinov

1. [Linux qo‘llanmasi](README.md) bo‘yicha alohida nusxani tayyorlang. `launch-jarvis` orqali oching. **Sozlamalar → AI arxivi** ichida mahalliy papkani tanlang va katalogni o‘qing. TeleDrive, tarmoq diski va ramziy havolalar mos kelmaydi.
2. Yozish maydonida `/arxiv kodni tekshir` yoki `/arxiv mobil ilova` deb kiriting. So‘rov mos bo‘limni ochadi. `/arxiv rasm chiz` model nomlarini ko‘rsatadi. Bu amallar modelni yuklamaydi. Mos yozuv bo‘lmasa natija bo‘sh qoladi.
3. **CPU modellari** bo‘limida MiniLM ni tanlang. Sinov matni sifatida `I want to review code and investigate a test failure.` yozing va bir marta ishlatish tugmasini bosing. Moslik balli manba sifatini kafolatlamaydi. Hujjatni o‘qish uchun alohida rozilik beriladi.
4. `Salom, bugun kayfiyatingiz qanday?` savoli salomga javob bilan cheklanmaydi. `Hazil rejimini yoq`, `Injiq rejimga o‘t` va `Hazil qilma, oddiy rejimga qayt` mahalliy rejimni boshqaradi. `Pet holati` oxirgi xabarni, `Pet ovozi holati` oxirgi ovoz so‘rovini tekshiradi.

Manba katalogidan oflayn misollarni quyidagicha takrorlash mumkin. Birinchi ikki buyruq faqat katalogni o‘qiydi. Oxirgi buyruq bitta mahalliy hisoblashni boshlaydi.

```bash
cd bolam/jarvis
export JARVIS_AI_ARCHIVE_ROOT="$HOME/Downloads/Free-AI-Research-20270101"
python3 -B -m ai_archive
python3 -B -m ai_archive --find "kodni ko‘rib chiq"
printf '%s\n' 'I want to review code and investigate a test failure.' |
    python3 -B -m ai_archive --cpu-once sentence-transformers/all-MiniLM-L6-v2
```

## 2027-01-02 kungi moslik

| Guruh | Indeksda | Mahalliy fayllar mos | Amal va dalil |
| --- | ---: | ---: | --- |
| MiniLM-L6-v2 INT8, BGE-small-en-v1.5, FLAN-T5-small | 3 | 3 | Uch model CPU da alohida sinalgan. MiniLM uchun AVX2 va ONNX Runtime zarur. |
| Qwen2.5-0.5B-Instruct, Qwen3-0.6B, SSD-1B, CogVideoX-2b, Wan2.1-T2V-1.3B | 5 | 5 | Egasi tasdiqlagan bepul HTTPS serveri kerak. Soxta server bilan tekshirildi. |
| DeepSeek-R1-Distill-Qwen-1.5B, Whisper-tiny, Kokoro-82M, TinyLlama, ViT, DETR, BK-SDM-tiny, AnimateDiff, Stable Diffusion 1.5, SDXL, Stable Video Diffusion | 11 | 11 | Faqat katalog. Lokal GPU yoki avtomatik yuklash yo‘li yo‘q. |
| Ma’lumot to‘plamlari | 4 | 4 | Faqat tavsif. O‘qitish boshlanmaydi. |
| Skill hujjatlari | 1553 | 1543 | 58/58 ustuvor, dizayn uchun 5 ta tekshirilgan havola. 10 tasida mahalliy manzil yetarli emas. Bir MIT hujjati rozilik bilan oddiy matn sifatida ochiladi. 0 ta avtomatik ijro. |
| Kod arxivlari | 32 | 27 | Tanlangan arxivning SHA-256 qiymati tekshiriladi. nanoGPT sinovdan o‘tdi. 5 ta manba mavjudlik talabiga javob bermadi. Arxiv ochilmaydi va kod bajarilmaydi. |

Model mavjudligi fayl yo‘li va umumiy hajm orqali baholanadi. Hisoblashdan oldin aniq reviziya, litsenziya, grafik va tokenizer SHA-256 qiymatlari tekshiriladi. Skill nomi yoki katalogdagi `verified` belgisi ijroga ruxsat bermaydi. `verification-before-completion` uchun siqilgan arxiv, MIT litsenziya va matn xeshi alohida tekshiriladi.

Registry v1 va uchta CSV birgalikda `190f8bc2b6740e073a118208811d7ad77c6c55da7d6258aa5105a07ccb73409d` izini beradi. `jarvis-integration/REGISTRY-SHA256.txt` registr bilan mos bo‘lishi shart. Interfeys va ishchi jarayon indekslarni qayta o‘qiydi. Boshqa nusxa tanlansa natijani qayta olish kerak. Shu sinov versiyasining ishga tushish tekshiruvi aynan yuqoridagi izga bog‘langan.

| Model | Zarur bo‘sh RAM | Jarayon manzil makoni chegarasi | Acer natijasi |
| --- | ---: | ---: | --- |
| MiniLM | 1280 MiB | 320 MiB | B dagi Qt sinovida 1302 ms, 177,4 MiB. `requesting-code-review` 0,624 va `code-review` 0,545. |
| BGE | 1920 MiB | 352 MiB | Oldingi alohida sinovda 5457 ms va 178044 KiB. |
| FLAN | 1792 MiB | 512 MiB | Oldingi sinovda 3766 ms va 370892 KiB. “I love music.” uchun “Ich liebe Musik.” chiqdi. Fransiya poytaxti haqidagi savolga xato “london” dedi. |

Bitta arxivda bittadan hisoblashga ruxsat beriladi. Cgroup chegarasi va 64 MiB qo‘shimcha joy ham tekshiriladi. Kutish muddati 30 soniya. Kerakli NumPy, tokenizers yoki ONNX Runtime bo‘lmasa dastur modelni yuklab olmaydi va boshqa xizmatga o‘tmaydi.

## Ixtiyoriy server

Standart holatda server o‘chiq. Egasi `JARVIS_AI_SERVER_ORIGIN` va mustaqil tekshirgan `JARVIS_AI_SERVER_REVIEWED_ORIGIN` uchun ayni HTTPS manzilini, `JARVIS_AI_SERVER_MODEL` uchun `nom@reviziya` va `JARVIS_AI_SERVER_BUDGET=0` ni belgilaydi. Aniq mosliklar `ai_archive/server.py` da berilgan. Foydalanuvchi Online rejimida manzil, model va yuboriladigan matnni bir marta tasdiqlaydi.

`GET /v1/bolam/health` matnsiz yuboriladi. Model, reviziya va rol mos, `loaded`, `resources_ok`, `idle`, `free_only` rost va `cost_micros` nol bo‘lishi kerak. O‘sha TLS ulanishida `POST /v1/bolam/run` faqat tanlangan matn, model identifikatorlari va nol xarajat cheklovini oladi. Javobda matn yoki ish raqami qabul qilinadi. Avtomatik fayl olish va qayta yuborish yo‘q. Serverning haqiqiy tarifini egasi tekshirishi kerak. Jonli server sinalmagan.

## Mahalliy suhbat va pet

JARVIS uchun Aoede saqlanadi. Petning Gapiring Large v2 f1 keshi alohida. Oddiy pufakcha, sudrash va uyg‘onish avtomatik ovoz chiqarmaydi. `Pet ovozini sinab ko‘r` yoki menyudagi sinov orqali bitta keshlangan salom so‘raladi. Dinamik ovoz va karnay alohida sinov talab qiladi. Shaxsiy `~/Downloads/dirty.json` faqat ixtiyoriy hazil rejimida mahalliy salbiy filtr bo‘lib xizmat qiladi. Lug‘at matni javobga, modelga yoki jurnalga qo‘shilmaydi.

`~/.bolam-bridge/delivery.sqlite3` ko‘pi bilan 16 faol yozuv va 128 kvitansiya saqlaydi. 30 soniyadan oshgan so‘rov ijro qilinmaydi. Navbat to‘lsa yangi xabar qabul qilinmaydi. Jarayon xabarni olishdan avval identifikatorni diskka yozadi. Shu paytda uzilish bo‘lsa bitta xabar ko‘rinmay qolishi mumkin. Avtomatik takrorlash yo‘q. `displayed` haqiqiy chizish funksiyasi tugaganini, `played` pleyer muvaffaqiyatli chiqqanini bildiradi. Odam ko‘rgani yoki eshitganini tasdiqlamaydi. Oddiy rejimga qaytish kutilayotgan ovozni bekor qiladi. Bir foydalanuvchining boshqa mahalliy dasturlari bilan xavfsizlik chegarasi OS hisobiga bog‘liq.

Yozish maydoni va mahalliy yakuniy STT bir ishlovchidan foydalanadi. Doimiy rejim o‘zgarishi, ovoz sinovi va qaytarish uchun matn yoki mahalliy push-to-talk kerak. Xabar yuborish odatda o‘chiq. Haqiqiy hisob, kontakt va transport ulanmagan. Sinovda aniq yozma buyruq yoki tasdiqlangan egaga bog‘langan sun’iy nutq, yagona kontakt, bitta hisob va aynan kiritilgan matn ishlatiladi. Noaniq natijada kvitansiya tekshiriladi va qayta yuborilmaydi. Tashqi sahifa, ekran, chat va TTS buyruq manbai sifatida qabul qilinmaydi.

## Linux yangilash va tiklash

`launch-jarvis` faol versiya manifesti va manba fayllarini tekshiradi. Profil manbadan tashqarida. Yangi o‘rnatish o‘z profilidan foydalanadi. `linux/owner_entry.py` mavjud launcher uchun alohida ko‘rib chiqiladigan moslama. O‘rnatish skripti eski launcher yoki mavjud profilni almashtirmaydi.

```bash
root="$HOME/.local/share/bolam-1.1.1"
"$root/jarvis/.venv/bin/python" -IB "$root/bolam_release.py" package "$REVIEWED_SOURCE" "$NEW_PACKAGE" "$BUILD_ID"
# Faqat mustaqil tekshirilgan manifest egasi tasdiqlagan reviewed.json ga kiritilgach
"$root/jarvis/.venv/bin/python" -IB "$root/bolam_release.py" apply "$NEW_PACKAGE"
```

`reviewed.json` egasi boshqaradigan, build raqamini aniq manifest SHA-256 qiymatiga bog‘lovchi JSON obyektidir. Paket o‘zini tasdiqlay olmaydi. Faqat katalog qidiruvi, panel va uch til fayliga o‘zgarish ruxsat etilgan. Datchiklar, ruxsatlar, ishga tushirgich va xavfsizlik kodi alohida tekshiruvdan o‘tadi. Avtomatik yuklash yo‘q.

`apply` regressiya, alohida boshlash va atomik o‘tishdan keyingi tekshiruvlardan foydalanadi. Tekshiruvlarda tarmoq uzilgan, uy papkasi sun’iy, RAM 640 MiB, swap 0, CPU 85% bilan chegaralanadi. Mahalliy OCR va yuzni tekshirish muhiti faqat regressiyada, aniq tekshirilgan nusxadan o‘qiladi. Xatoda oldingi sog‘lom versiya saqlanadi yoki tiklanadi. `release-logs/` ichida o‘zgarishlar xeshi, muddat, resurs va natijalar bor. `active.json` joriy versiyani, `known-good.json` tiklash nuqtasini bildiradi. O‘chib qolgan sinov versiyasi keyingi ochilishda ishga tushmaydi.

Matn yoki push-to-talk bilan **Oldingi versiyaga qayt** deyish mumkin. Dastur ochilmasa `"$root/recover-jarvis"`, so‘ng `"$root/launch-jarvis"` ishlatiladi. Zaxira bo‘lmasa amaldagi nusxa saqlanadi.

## Dalil chegarasi

- Sinov A manifesti `670c89f0dd0557c139cdb97f14b3122ee04bbc402885ec70d01c811ebf1bada1`. B manifesti `fec8c646a1509378fe45cd2a7bbc3735f7cc48901555d983a34df3e5b6e9a828`. Avvalgi B tekshiruvida 409 ta test o‘tdi, Windows hodisalari va ixtiyoriy MiniLM sinovi o‘tkazib yuborildi. Keyin B dagi haqiqiy Qt MiniLM sinovi alohida 6,81 soniyada o‘tdi.
- Avvalgi sinovlarda yozma va sun’iy STT orqali B dan A ga qaytildi. C regressiyadan o‘tmadi. D oxirgi tekshiruvda yiqilgach B avtomatik tiklandi. Mustaqil tekshiruv B ning 784 fayli va oltita C/D kvitansiyasini qayta tasdiqladi.
- O‘rnatilgan eski launcher o‘z yo‘lidan, alohida mount namespace ichida, A va B ni ochdi va tiklangach A ni qayta ochdi. Bir xil profil yo‘lida beshta sun’iy fayl, Aoede/Gemini va kamera ruxsati saqlandi. Faol foydalanuvchi profili sinovga ulanmagan.
- Navbatli yangi manba 785 fayldan iborat. Uning alohida boshlang‘ich manifesti `058c6ba8d642b38bfe785b8bbab513989df58e2101b40a0740a4826f1dd27c54`. Toza o‘rnatish, buyruq, pufakcha va qayta ochish sinovlari alohida bajariladi. 409 ta natija avvalgi B ga tegishli.
- X11 ulanishlari bo‘yicha avvalgi sinovlar 300 ta mahalliy so‘rov va 136 ta regressiyani qamradi. Yangi o‘rnatishda `core/presence.py` xeshi yana tekshiriladi. Jonli mikrofon, karnay, kamera, shaxsiy yozishma va Windows integratsiyasi bu sinovga kirmaydi.
