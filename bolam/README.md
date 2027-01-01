# Bolam 1.1.1 setup
Linux X11, Python 3.12+, GTK 3 va JARVIS dependencies. Tizim paketlarini o‘zingizning distributivingizda o‘rnating: `python3-gi`, `gir1.2-gtk-3.0`, `python3-cairo`, `python3-pil`, `python3-venv`, `libxcb-cursor0`, `git`. Mavjud Marjona yoki Bolam papkalari ustidan yozilmaydi.
```bash
bash bolam/install-linux.sh
```
Script yangi, alohida candidate katalogida JARVIS v2.0.4 ni oladi, aniq commitni tekshiradi, patch va Bolam plaginini qo‘llaydi, pip izolyatsiyalangan venv ichida ishlaydi. Keyin `$HOME/.local/share/bolam-1.1.1/launch-pet` va `launch-jarvis` ni qo‘lda oching. JARVIS sozlash oynasida o‘z API kalitingizni kiriting; hech qachon GitHub yoki xabarga tashlamang. Cloud consentni o‘zingiz tanlaysiz. Bolam petni ikki marta bossangiz JARVIS ochiladi; 6 xavfsiz kayfiyat buyrug‘i tasdiqsiz, boshqa yuqori xavfli amallar o‘z himoyasini saqlaydi.
Linux test: `/usr/bin/python3 bolam/linux/pet.py --self-test`. `python3 -m unittest discover -s bolam/jarvis -p 'test_*.py'` bridge testi. Windows: `cd bolam/windows && go test ./... && GOOS=windows GOARCH=amd64 go build -ldflags=-H=windowsgui -o Bolam.exe .`. Windows haqiqiy mikrofoni, GUI va JARVIS to‘liq integratsiyasi tekshirilmagan. Rasm fayllari ilovaning animatsion atlaslari; shaxsiy suhbat yoki API credential yo‘q.
