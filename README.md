# Futbol ma'lumotlari

Python va Tkinter yordamida yaratilgan futbol statistikasi, o'yinlar, jamoalar, tarkiblar va yangiliklar dasturi.

## Imkoniyatlar

- **5 ta bo'lim (`ttk.Notebook`)**:
  1. **JADVAL**: Liga va sezon bo'yicha turnir jadvali (`№, Jamoa, O, G, D, M, GG, GM, F, Ochko`).
  2. **O'YINLAR**: Kelgusi va o'tgan o'yinlar ro'yxati (`Sana, Uy jamoasi, Hisob, Mehmon jamoasi, Holat`).
  3. **JAMOALAR**: Tanlangan liga jamoalari va jamoa bosilganda futbolchilar tarkibi (`№, Futbolchi, Pozitsiya, Yosh, O'yin, Gol`).
  4. **YANGILIKLAR**: Google News RSS orqali kalitsiz futbol yangiliklari (ikki marta bosilsa brauzerda ochiladi).
  5. **LIGALAR**: 1000+ ligani qidirish va ikki marta bosish orqali boshqa bo'limlarda tanlash.
- **Ko'p tilli interfeys (`UZ | RU | EN`)**: Barcha matnlar `translations/` papkasida saqlanadi, tanlangan til `config.json` ga yoziladi va yangiliklar ham shu tilda yuklanadi.
- **Disk keshi (`cache/`)**: Ligalar (24 soat), jadval (6 soat), o'yinlar (1 soat), jamoa va tarkiblar (24 soat).
- **Ko'p oqimli (`threading.Thread`)**: Internet so'rovlari fon oqimida bajariladi, interfeys muzlamaydi.

## O'rnatish va ishga tushirish

```bash
pip install -r requirements.txt
python main.py
```

## API kalitini sozlash

1. [API-Football](https://www.api-sports.io/) saytidan bepul API kalit oling (100 so'rov/kun).
2. `config.json` faylidagi `"api_key"` maydoniga kalitingizni yozing yoki dastur ichidagi **API kalit** tugmasi orqali kiriting.
3. **Yangiliklar** bo'limi API kalitisiz ham ishlaydi.
