# Manbadan yig‘ish

Yig‘ish Linux x86-64 muhitida bajariladi. Dasturlar oddiy foydalanuvchi nomidan ishlaydi. Ishchi tizimga paket o‘rnatish yoki mikrofonni yoqish shart emas.

## Asboblar

- Python 3.11 yoki yangi versiya, standart kutubxona, `dpkg-deb` 1.21.10+, `binutils` va `desktop-file-utils`.
- Go 1.22 yoki yangi versiya. Ushbu nashr Python 3.12.3, dpkg 1.22.6 va Go 1.27.5 bilan yig‘ilgan. Go faqat standart kutubxonadan foydalanadi.
- GTK oynasini ochish uchun `python3-gi`, `gir1.2-gtk-3.0` va X11 kerak. Qo‘shimcha tizim paketlari `tools/build_deb.py` ichidagi Debian boshqaruv faylida ko‘rsatilgan.
- Model va ikkala tizimning Vosk kutubxonalari uchun ilk yig‘ishda HTTPS kerak. Qayta yig‘ishda tekshirilgan keshdan foydalanish mumkin. Kamida 1.5 GB bo‘sh joy tavsiya etiladi.

## 1. Resurslar

Manba papkasidan bajaring.

```sh
set -eu
export PYTHONDONTWRITEBYTECODE=1
python3 -B tools/dependencies.py --windows
python3 -B tools/grammar.py
desktop-file-validate marjona-assistant.desktop
```

`tools/dependencies.py` PyPI’dan Vosk 0.3.45 uchun ikki arxivni va Alpha Cephei’dan kichik o‘zbek modelini oladi. Ikkala wheel SHA-256 bo‘yicha tekshiriladi. Modelning 14 fayli `model-sha256.json` qiymatlariga mos kelishi shart. Faqat belgilangan fayllar chiqariladi. Audio namuna xeshi ham tekshiriladi. Kutubxonalarning Python o‘ramini o‘rnatish shart emas.

Model va wheel fayllari allaqachon mavjud bo‘lsa, birinchi Python buyrug‘ini quyidagiga almashtiring. Keshda `vosk-0.3.45` ning `manylinux_2_12_x86_64.manylinux2010_x86_64` va `win_amd64` wheel fayllari asl nomlari bilan turishi kerak.

```sh
python3 -B tools/dependencies.py --windows --cache /path/to/cache --model-dir /path/to/vosk-model-small-uz-0.22
```

`tools/grammar.py` Linux iboralari va haqiqiy model lug‘atidan Windows uchun `commands.json`ni yaratadi. Uyg‘otish so‘zi, inkor, noma’lum so‘zlar va bajarilishi mumkin bo‘lgan amallar alohida tekshiriladi.

## 2. Testlar

```sh
python3 -B -m unittest discover -s linux -p 'test_*.py' -q
(
  cd windows
  export CGO_ENABLED=0 GOPROXY=off
  MARJONA_REPLAY=1 go test -trimpath -count=1 -v ./...
  GOOS=windows GOARCH=amd64 go vet -trimpath ./...
)
```

`MARJONA_REPLAY=1` sinovi Linux muhitida Windows’ning ovoz chegarasi, lug‘ati va qaror kodini Linux uchun libvosk orqali tekshiradi. Bu WinMM yoki Windows GUI sinovi o‘rnini bosa olmaydi.

## 3. Paketlar

```sh
python3 -B tools/build_deb.py
(
  cd windows
  CGO_ENABLED=0 GOOS=windows GOARCH=amd64 GOPROXY=off go build \
    -trimpath -buildvcs=false -ldflags='-s -w -H windowsgui -buildid=' \
    -o ../dist/Marjona-Assistant-0.3.1-win-x64.exe .
)
python3 -B tools/verify_release.py
sha256sum dist/*.deb dist/*.exe
```

Tekshiruv EXE sarlavhasini, ichki arxivni, DLL importlari va Vosk funksiyalarini, DEB ichidagi fayllar ro‘yxatini, to‘liq tarkibini va ruxsatlarini solishtiradi. DEB qurishda tizim paket bazasiga yozilmaydi. Boshqa asbob versiyalari va siqish algoritmlari nashr faylining SHA-256 qiymatini o‘zgartirishi mumkin.

## 4. O‘rnatmasdan sinash

```sh
testdir=$(mktemp -d)
dpkg-deb -x dist/marjona-assistant_0.3.1_amd64.deb "$testdir"
"$testdir/usr/bin/marjona-assistant" --version
"$testdir/usr/bin/marjona-assistant" --self-test
"$testdir/usr/bin/marjona-assistant" --simulate 'Yordamchi, kalkulyatorni och'
"$testdir/usr/bin/marjona-assistant" --window browser --simulate 'Yordamchi, brauzerni yop' 'Yordamchi, tasdiqlamayman'
```

Oxirgi ikki buyruq faqat sun’iy holatda rejalashtirilgan argumentlarni ko‘rsatadi. Ikkinchisida `mode=pending` va amallar ro‘yxati bo‘sh qoladi. Faqat test matnini kiriting. Diagnostika rejimi berilgan matnni terminalga chiqarishi mumkin. Vaqtinchalik test papkasini sinovdan so‘ng olib tashlash mumkin.

Windows sinovi va odatiy ishga tushirish [README](README.md)da keltirilgan. Nashrga faqat tekshirilgan manbani, ochiq litsenziyalarni va belgilangan paketlarni qo‘shing. `build/`, Windows vaqtinchalik modeli, keshlar, sinov oynalari, yozuvlar va mahalliy sozlamalarni Git tarixiga kiritmang.
