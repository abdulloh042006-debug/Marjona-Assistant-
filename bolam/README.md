# Bolam 1.1.1 va JARVIS sinov nusxasi

[AI arxivi qo‘llanmasi](ARCHIVE.md) model tanlash, ovoz, maxfiylik, tiklash va moslik jadvalini tushuntiradi. Asosiy tizim Linux X11, Python 3.12+, GTK 3, Git, systemd foydalanuvchi sessiyasi, cgroup v2 va Bubblewrap bilan tekshiriladi. GTK uchun `python3-gi`, `gir1.2-gtk-3.0`, `python3-cairo`, `python3-pil` va Qt uchun `libxcb-cursor0` kerak.

## Alohida mahalliy nusxa

Quyidagi buyruqlarni repo ildizidan bajaring. `JARVIS_SRC` JARVIS v2.0.4 commiti mavjud ishonchli lokal Git papkasi, `JARVIS_VENV` mos tayyor Python muhiti bo‘lsin. Ikkala yo‘l mutlaq bo‘lishi kerak. Arxivdagi beshta metama’lumot fayli va tekshirilgan iz [qo‘llanmada](ARCHIVE.md) berilgan. Yangi versiya ularni topa olmasa ishga tushish tekshiruvi to‘xtaydi.

```bash
export JARVIS_AI_ARCHIVE_ROOT="$HOME/Downloads/Free-AI-Research-20270101"
bash bolam/install-linux.sh --offline "$JARVIS_SRC" "$JARVIS_VENV"
root="$HOME/.local/share/bolam-1.1.1"
"$root/launch-jarvis" --smoke-test
"$root/launch-jarvis"
# Petni alohida ochish uchun
"$root/launch-pet"
```

Oflayn rejim tayyor muhitga havola yaratadi. Manba va kutubxonalarni alohida saqlang. Mavjud target ustiga yozilmaydi. Yangi nusxada oldingi profil, haqiqiy kalit va ruxsatlar ko‘chirilmaydi. O‘rnatish skriptida uyg‘otuvchi so‘z o‘chiq. Faol ilova yoki shaxsiy profilni sinov papkasi sifatida ishlatmang.

`bash bolam/install-linux.sh` parametrsiz berilsa avvalgi tarmoqli usul upstream manbasini oladi va yangi venv ichiga talablarni pip orqali o‘rnatadi. Bu yo‘l alohida internet va `python3-venv` talab qiladi. Yangi tekshiruv tayyor mahalliy muhitda bajarilgan. Gapiring f1 ovoz keshi, model fayllari va ixtiyoriy server paketga kirmaydi.

## Sinovlar

```bash
# Manba sinovlari. Matematik testlar uchun NumPy kerak.
(cd bolam/jarvis && python3 -B -m unittest -q test_bolam_pet &&
    python3 -B -m unittest discover -s archive_tests -p 'test_*.py' -q)

# Izolyatsiyalangan HOME ichida haqiqiy o‘rnatish, launcher, tiklash va pet kvitansiyalari
bash bolam/verify-release.sh --install-only "$JARVIS_SRC" "$JARVIS_VENV" "$JARVIS_AI_ARCHIVE_ROOT"

# Ixtiyoriy ravishda ikkinchi, alohida tekshirilgan mahalliy pet nusxasi va f1 keshi
bash bolam/verify-release.sh --install-only "$JARVIS_SRC" "$JARVIS_VENV" \
    "$JARVIS_AI_ARCHIVE_ROOT" "$JARVIS_VISION_ROOT" "$PET_STAGING"

# To‘liq regressiya, sinov versiyalari va ortga qaytish. Haqiqiy profil ulanmaydi.
bash bolam/verify-release.sh "$JARVIS_SRC" "$JARVIS_VENV" \
    "$JARVIS_AI_ARCHIVE_ROOT" "$JARVIS_VISION_ROOT"
```

To‘liq tekshiruvga xeshi tasdiqlangan mahalliy OCR, `face-env` va `models/face_landmarker.task` kerak. Faqat o‘rnatish sinovida ular ulanmaydi. Ixtiyoriy haqiqiy arxiv sinovi uchun alohida tarmoqsiz muhitda tayyorlangan JARVIS manbasiga o‘ting va `BOLAM_TEST_ARCHIVE` ni lokal arxivga yo‘naltiring.

```bash
BOLAM_TEST_ARCHIVE="$JARVIS_AI_ARCHIVE_ROOT" QT_QPA_PLATFORM=offscreen \
    "$JARVIS_VENV/bin/python" -EB -m pytest -p no:cacheprovider -qs \
    tests/test_ai_archive.py::test_real_archive_through_settings
```

GitHub PR sinovi standart kutubxonadagi kichik testlarni ishlatadi. Mahalliy arxiv, GTK, Qt, NumPy, Windows yoki haqiqiy uskuna natijalari uning hisobiga qo‘shilmaydi. Oldingi reliz workflow’i qo‘lda chiqariladigan, aniq manba xeshiga bog‘langan alohida jarayon bo‘lib qoladi.

Windows petini tekshirish uchun `cd bolam/windows && go test ./...` ishlatiladi. Ushbu Linux o‘zgarishlari Windows bilan to‘liq integratsiyani tasdiqlamaydi. JARVIS muallifi Akrom Rustamov, [MIT litsenziya](jarvis/LICENSE-MIT).
