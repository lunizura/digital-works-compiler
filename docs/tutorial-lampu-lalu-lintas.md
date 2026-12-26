# Cara membuat traffic light simpang 3 dengan 4 flip-flop D di Digital Works

[English version](tutorial-traffic-light.md)

Rangkaian ini mengatur lampu lalu lintas simpang tiga. Setiap jalan bergantian
mendapat lampu hijau selama tiga detak clock, lalu kuning selama satu detak,
sementara dua jalan lainnya tetap merah.

Rangkaian jadinya ada di [`examples/traffic_light_3way.dwm`](../examples/traffic_light_3way.dwm).
Unduh, buka di Digital Works 3.04, lalu tekan Run.

## 1. Hitung jumlah keadaan

Tiga jalan dikali empat detak sama dengan 12 keadaan, jadi kita butuh pencacah
(counter) dari 0 sampai 11. Untuk itu diperlukan 4 flip-flop, `Q3 Q2 Q1 Q0`:

- `Q3 Q2` memilih jalan: `00` jalan 1, `01` jalan 2, `10` jalan 3.
- `Q1 Q0` adalah pewaktu: `00`, `01`, `10` hijau, `11` kuning.

| Keadaan | Q3 Q2 Q1 Q0 | Jalan 1 | Jalan 2 | Jalan 3 |
| --- | --- | --- | --- | --- |
| 0-2 | 00 00 s.d. 00 10 | hijau | merah | merah |
| 3 | 00 11 | kuning | merah | merah |
| 4-6 | 01 00 s.d. 01 10 | merah | hijau | merah |
| 7 | 01 11 | merah | kuning | merah |
| 8-10 | 10 00 s.d. 10 10 | merah | merah | hijau |
| 11 | 10 11 | merah | merah | kuning |

## 2. Logika keadaan berikutnya

Dengan `Y = Q1 & Q0` (detak terakhir) dan `G = ~Y`:

```text
D0 = ~Q0
D1 = Q1 ^ Q0
D2 = ~Q3 & (Q2 ^ Y)
D3 = (Q3 & G) | (Q2 & Y)
```

## 3. Logika lampu

```text
R1 = ~(Q3 | Q2)
jalan 1:  merah = Q3 | Q2   kuning = R1 & Y   hijau = R1 & G
jalan 2:  merah = ~Q2       kuning = Q2 & Y   hijau = Q2 & G
jalan 3:  merah = ~Q3       kuning = Q3 & Y   hijau = Q3 & G
```

## 4. Periksa logikanya sebelum menggambar

Anggap keluaran flip-flop sebagai masukan, lalu alat ini mencetak seluruh tabel
kebenarannya:

```bash
dwm-compile expr "Y = Q1 & Q0; G = ~Y; D0 = ~Q0; D1 = Q1 ^ Q0; D2 = ~Q3 & (Q2 ^ Y); D3 = (Q3 & G) | (Q2 & Y)" -o next_state.dwm --truth-table
```

Setelah itu, tambahkan empat flip-flop D dan satu clock.
[`examples/counter_2bit.py`](../examples/counter_2bit.py) menunjukkan cara menempatkan
dan menyambungkan flip-flop dari Python.

---

Kalau ini menghemat waktumu saat membuat rangkaian, ⭐ [di GitHub](https://github.com/lunizura/digital-works-compiler) membantu mahasiswa lain menemukannya.
