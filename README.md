# Studio Paket

Alat desktop berbahasa Indonesia untuk melihat isi paket aplikasi/game **tanpa menjalankannya**, memisahkan aset pilihan, dan membuat salinan hasil suntingan. Buka paket milik sendiri atau yang Anda punya izin untuk olah.

## Menjalankan

Perlu Python 3.10+ dengan Tkinter dan lingkungan desktop. Cek Tkinter dengan `python -m tkinter`; di Debian/Ubuntu paket sistemnya `python3-tk`. Pillow digunakan untuk membaca dan mengubah gambar.

```sh
python -m venv .venv
# Linux/macOS:
. .venv/bin/activate
# Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python app.py
```

## Menjelajah dan memisahkan aset

1. Klik **Buka paket…** dan pilih ZIP, APK, IPA, JAR, atau `.love` yang berbasis ZIP. Untuk contoh kecil, jalankan `python -m zipfile -c contoh.zip README.md studio.py` lalu buka `contoh.zip`.
2. Cari potongan nama/path atau saring menurut kategori. Pilih satu entri untuk melihat gambar, teks/kode UTF-8, atau 256 byte awal berkas biner dalam heksadesimal. Kategori ditentukan dari ekstensi; tidak semua `.xml` dalam APK adalah teks.
3. Klik **Ekspor pilihan…**: satu entri disimpan sebagai berkas lepas; beberapa entri (Ctrl/Shift) disimpan dalam ZIP baru dengan path internalnya. **Sunting teks…** membuka draf yang dapat disimpan dengan nama pilihan, tanpa mengemas ulang paket.

## AI opsional: Ollama lokal

Pratinjau, penyuntingan teks manual, dan ekspor **tidak memerlukan AI**. Untuk memakai AI, pasang [Ollama](https://ollama.com/), jalankan layanannya (`ollama serve` jika belum aktif), lalu unduh model, misalnya `ollama pull qwen2.5-coder:3b`. Nama pada kolom **Model Ollama** harus sama dengan model yang tersedia (`ollama list`). Unduhan awal model membutuhkan internet.

- **Ubah aset dengan AI…** pada teks: misalnya pilih JSON dialog, lalu minta “Terjemahkan nilai dialog ke bahasa Indonesia; pertahankan semua kunci.” Instruksi dan isi teks terpilih dikirim ke `127.0.0.1:11434`, bukan seluruh paket. Tinjau dan koreksi draf sebelum menyimpannya.
- Pada gambar: misalnya “Cerminkan kiri-kanan lalu jadikan monokrom.” Model hanya membuat daftar operasi; aplikasi memvalidasinya dan mengerjakan transformasi dengan Pillow. Operasi tersedia: cermin, balik vertikal, putar 90/180/270 derajat berlawanan arah jarum jam, dan monokrom. Piksel tidak dikirim ke model. Hasil disimpan sebagai PNG (untuk animasi: bingkai pertama saja).
- **Buat kode dengan AI…** tidak membutuhkan paket terbuka. Sebutkan bahasa, masukan, dan hasil yang diinginkan. Misalnya: “Buat fungsi Lua untuk membaca jumlah koin dari tabel inventaris.” Periksa kode pada draf dan beri ekstensi yang sesuai saat menyimpan. Kode tidak dieksekusi atau disisipkan otomatis ke aplikasi.

## Cakupan dan batas

Ini penjelajah arsip, **bukan decompiler**. Tidak membongkar EXE, enkripsi, DRM, format engine khusus, atau arsip bersarang secara otomatis. Hanya entri ZIP stored/deflate yang dibaca. Audio/font bisa dipisahkan, tetapi tidak diputar atau disunting oleh AI. Pratinjau gambar mendukung PNG/JPEG/WebP/GIF/BMP sesuai dukungan Pillow.

Batas: 50.000 entri per paket, 32 MiB per berkas yang diekspor, 256 MiB total per ekspor, 256 KiB per pratinjau teks, 12 megapiksel per gambar. Permintaan AI menerima maksimum 32.000 karakter aset dan 4.000 karakter instruksi. Nama path tidak aman, symlink, dan duplikat nama (tanpa membedakan kapitalisasi) dilewati. Paket sumber dibuka hanya untuk baca; ekspor dan draf tidak boleh menimpa paket tersebut.

## Pengujian

```sh
python -m unittest -v
```

Pengujian inti menggunakan paket sementara dan respons Ollama tiruan; tidak memerlukan model atau display. Pasang Pillow untuk menyertakan pengujian gambar.
