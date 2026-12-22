# Telegram Access

Telegram Anda dalam jendela sederhana yang dibuat untuk NVDA. Tata letak dan tombolnya sama dengan [WhatsApp Access](https://github.com/InfiArtt/whatsapp-access), jadi kalau sudah bisa yang satu, Anda langsung bisa yang lain. Fitur khas Telegram juga ada: grup bertopik, channel dan komentarnya, polling, bot, dan lainnya.

Telegram Access terhubung langsung ke Telegram lewat API klien resmi Telegram. Anda tidak perlu browser atau aplikasi Telegram yang berjalan. NVDA membaca daftar dan tombol Windows biasa, jadi jendelanya tetap ringan walaupun chat Anda ratusan.

Ini jendela lain untuk akun Anda sendiri, bukan bot. Add-on ini hanya mengirim apa yang Anda tulis, saat Anda mengirimnya.

## Yang dibutuhkan

- NVDA 2025.1 atau yang lebih baru.
- Akun Telegram, dan aplikasi Telegram di HP untuk menerima kode login.

Anda tidak perlu membuka my.telegram.org. Telegram Access punya API ID sendiri, yaitu identitas yang diperlukan setiap program yang memakai Telegram sebagai orang, jadi Anda cukup masuk dengan nomor HP, seperti di aplikasi Telegram resmi. Kalau Anda lebih suka memakai API ID dan API hash sendiri, masukkan di pengaturan add-on.

## Mulai

1. Pasang add-on lalu mulai ulang NVDA.
2. Tekan **NVDA+Control+Shift+T**. Pertama kali, Telegram Access menanyakan nomor HP, lalu kode yang dikirim Telegram. Kalau akun Anda memakai verifikasi dua langkah, kata sandinya juga ditanyakan.
3. Jendela Telegram terbuka berisi chat Anda.

Setelah itu, Telegram Access tersambung saat NVDA mulai dan membacakan pesan baru, walaupun jendelanya tertutup. **NVDA+Control+Shift+T** membuka jendela kapan saja. Escape menutupnya, dan Telegram tetap tersambung.

Tombolnya bisa diganti di Input Gestures NVDA, di bagian Telegram Access.

## Jendelanya

Di kiri ada bagian **Chat**, **Story**, **Diarsipkan**, dan **Pengaturan** (Ctrl+1 sampai Ctrl+4). Chat yang dibuka tampil di kanan dan daftar chat tetap di sampingnya, seperti di WhatsApp Access.

- **Grup bertopik** menampilkan daftar topiknya dulu. Enter membuka topik. Pesan yang Anda tulis masuk ke topik itu, dan Escape kembali ke daftar topik.
- **Channel** menampilkan postingannya, dengan jumlah dilihat dan komentar. **Alt+O** pada postingan membuka komentarnya, tempat Anda bisa membaca dan membalas.
- **Polling**: Enter pada polling menampilkan jawaban dan hasilnya, untuk memilih atau menarik pilihan.
- **Bot**: Alt+B pada pesan bot menampilkan tombol-tombolnya untuk ditekan.
- **Terakhir dilihat**: nama chat di atas menyebut online, terakhir dilihat, atau siapa yang sedang mengetik. Alt+T membacakannya.
- **Info chat** (Info di menu chat, atau tombol nama chat di atas pesan) seperti di aplikasi Telegram: tab untuk info, anggota grup atau channel (atau grup yang sama-sama Anda ikuti dengan seseorang), dan yang pernah dikirim di chat itu: foto dan video, file, tautan, musik, pesan suara, dan GIF, lengkap dengan jumlahnya. Enter membuka atau memutarnya; **Simpan di Downloads** dan **Buka pesan** melakukan sesuai namanya. Ctrl+Tab berpindah antar-tab.
- **Story** (Ctrl+2) menampilkan orang dan channel yang punya story, yang baru di atas. Enter menampilkan story orang itu; Enter pada satu story membuka foto atau videonya dan membacakan keterangannya. **Posting story foto** memposting story selama 24 jam, untuk kontak, teman dekat, atau semua orang.
- **Grup dan channel**: Ctrl+Shift+N membuat grup atau channel dan menambahkan kontak Anda. Menu grup atau channel (tombol Aplikasi) berisi anggotanya (untuk dikirimi pesan, dikeluarkan, atau dijadikan admin), menambahkan orang, tautan undangan, serta nama dan deskripsinya.
- **Lampirkan** (Alt+A) mengirim file, kontak, polling atau kuis baru, stiker, atau GIF tersimpan.
- **Kontak** dan **Tambah kontak** ada di bagian Pengaturan.
- **Pesan suara** diputar langsung di jendela: Enter memutar atau menjeda, panah kiri dan kanan mundur atau maju 5 detik, **Ctrl+S** memutarnya 1, 1,5, 2, 2,5, atau 3 kali lebih cepat tanpa suaranya jadi cempreng, dan **Alt+V** menampilkan isi pesan suara sebagai teks dari Telegram (tanpa batas dengan Telegram Premium; tanpa Premium, beberapa kali seminggu).
- **Beberapa pesan sekaligus**: Spasi memilih atau membatalkan pilihan pesan; lalu **Alt+F** meneruskan semuanya ke satu atau beberapa chat, dan **Delete** menghapusnya. Escape menghapus pilihan.
- **Bot inline**: ketik `@gif kucing`, `@wiki NVDA`, atau nama bot inline lain dan yang Anda cari di awal kotak pesan. Panah atas dan bawah memilih hasilnya, dan Enter mengirimnya.
- **Ekspor chat…** di menu chat menyimpan seluruh chat ke file teks, dari pesan paling lama.
- **Disimpan dari chat…** di menu Pesan Tersimpan menampilkan pesan yang Anda simpan dari satu chat.
- **Beberapa akun**: **Ctrl+Shift+A** (atau **Akun** di bagian Pengaturan) pindah ke akun lain atau menambah akun. Pesan dan panggilan baru masuk di semua akun; yang datang dari akun yang tidak sedang dibuka diawali nama akunnya.

## Pesan suara

**Ctrl+R** mulai merekam. Tekan lagi untuk berhenti dan mendengarkan rekamannya, **Ctrl+Shift+R** untuk mengirim, **Ctrl+Shift+D** untuk menjeda dan melanjutkan, serta **Ctrl+D** atau Escape untuk membuangnya. Pesan suara masuk ke chat, topik, atau komentar yang terbuka saat Anda mulai merekam, sebagai balasan kalau Anda sedang membalas.

Pesan suara direkam pada 48 kHz, mono atau, untuk mikrofon stereo, stereo, dan dikirim pada 128 kbps, jauh lebih jernih daripada aplikasi Telegram resmi. Di pengaturan NVDA, bagian **Telegram Access**, Anda bisa memilih mikrofon, stereo, kualitas (dari 32 kbps seperti biasa di Telegram sampai 192 kbps untuk musik), dan volume pesan suara.

Tekan **Ctrl+/** di jendela untuk melihat semua tombol. Yang paling sering dipakai:

| Tombol | Fungsi |
| --- | --- |
| Enter | Di daftar chat, membuka chat. Pada pesan, memutar pesan suaranya, atau membuka foto, file, polling, atau komentarnya |
| Ctrl+R, Ctrl+Shift+R | Merekam pesan suara, mengirimnya |
| Alt+1, Alt+3, Alt+E | Pesan, daftar chat, kotak pesan |
| Alt+2 | Pesan pertama yang belum dibaca |
| Alt+R, Alt+F, Alt+Y | Balas, teruskan, beri reaksi |
| Alt+C, Ctrl+C | Buka teks pesan untuk dibaca per karakter atau kata, salin |
| Alt+D, Alt+L | Unduh ke folder Downloads, buka tautan |
| Ctrl+J | Sudah sampai mana unduhan dan kiriman file. File yang butuh waktu juga memberi tahu sendiri di 25, 50, dan 75 persen |
| Delete | Hapus pesan, untuk semua orang atau untuk Anda |
| Panah atas di kotak pesan kosong | Edit pesan terakhir Anda |
| / di awal, @, :nama | Di kotak pesan: perintah bot, orang yang bisa di-mention di grup, emoji (misalnya :smile atau :senyum) |
| Tombol Aplikasi | Semua hal lain untuk chat atau pesan |
| Ctrl+N | Chat baru: nama, @username, nomor HP, atau tautan t.me |
| NVDA+Ctrl+Tab | Ke jendela WhatsApp Access, dan kembali (hanya di dua jendela ini) |
| F6, F7, F8 | Pilih volume (efek suara, notifikasi, pesan suara, lawan bicara di panggilan), lalu kecilkan atau besarkan, seperti di WhatsApp Access |
| Alt+U | Chat belum dibaca berikutnya |
| Alt+Shift+1 sampai Alt+Shift+6 | Semua, Belum dibaca, Pribadi, Grup, Channel, Bot |
| Alt+Shift+7 sampai Alt+Shift+9 | Tiga folder Telegram pertama Anda; semua folder ada di pilihan Filter |
| Ctrl+F | Cari pesan di chat, topik, atau komentar yang terbuka, lalu buka salah satunya |
| Alt+4 | Pesan yang disematkan |
| Ctrl+Shift+M, Ctrl+Shift+Y | Sebutan berikutnya yang belum dibaca, reaksi baru berikutnya di pesan Anda |
| Alt+Q | Pada balasan, buka pesan yang dibalas |
| Alt+P | Baca teks di foto dengan OCR Windows |
| Alt+M | Simpan pesan ke Pesan Tersimpan |
| Alt+K | Salin tautan pesan (channel dan supergrup) |
| Ctrl+Shift+F | Cari pesan di semua chat, lalu buka salah satunya |
| Ctrl+Shift+Enter, Ctrl+Alt+Enter | Di kotak pesan: kirim tanpa suara, jadwalkan pesan |
| Ctrl+B, Ctrl+I, Ctrl+Shift+X, Ctrl+Shift+M, Ctrl+Shift+P | Di kotak pesan: tebal, miring, coret, monospace, spoiler |

## Bersama WhatsApp Access

Telegram Access dan [WhatsApp Access](https://github.com/InfiArtt/whatsapp-access) bekerja seperti satu add-on kalau keduanya terpasang:

- **Satu set tombol panggilan.** NVDA+Alt+A menerima atau menampilkan lagi panggilan, NVDA+Alt+H menolak atau mengakhirinya, dan NVDA+Alt+M mematikan atau menyalakan mikrofon, di add-on mana pun panggilannya. Kalau keduanya sama-sama ada panggilan, tombolnya bekerja untuk add-on yang lebih dulu menerimanya dari NVDA.
- **NVDA+Ctrl+Tab berpindah antara dua jendela.** Di jendela Telegram tombol ini membuka jendela WhatsApp Access, dan di jendela WhatsApp Access kembali ke sini; kalau jendela yang lain belum terbuka, dibuka dulu.
- **Satu jendela sekaligus.** Jendela yang Anda tinggalkan disembunyikan setelah yang lain tampil, jadi Escape hanya menutup jendela tempat Anda berada. Jendela yang disembunyikan tidak ditutup: NVDA+Ctrl+Tab, atau tombolnya sendiri, menampilkannya lagi seperti saat ditinggalkan. Jendela yang sedang membuka dialog tetap tampil.
- **Di tempat lain tidak ada yang berubah.** Di luar dua jendela ini, NVDA+Ctrl+Tab tetap untuk NVDA dan programnya seperti biasa.
- Tanpa WhatsApp Access, NVDA+Ctrl+Tab memberi tahu bahwa add-on itu belum terpasang, atau terpasang tapi tidak berjalan.

## Pengaturan

Bagian **Pengaturan** di jendela berisi:

- profil Anda: nama, bio, dan username;
- privasi: terakhir dilihat, nomor HP, foto profil, bio, tanggal lahir, penerusan pesan, panggilan, dan siapa yang boleh menambahkan Anda ke grup;
- akun: notifikasi Telegram untuk chat pribadi, grup, dan channel, hapus otomatis pesan di chat baru, kapan akun dihapus kalau Anda tidak aktif, kapan perangkat yang tidak dipakai dikeluarkan, mengarsipkan chat dari orang yang bukan kontak, menyembunyikan waktu Anda membaca pesan, dan konten sensitif;
- perangkat tempat Anda masuk (perangkat lain bisa dikeluarkan), daftar yang diblokir, dan kontak Anda.

Menu pesan juga berisi siapa yang sudah membaca (di grup kecil) dan siapa yang bereaksi; menu chat berisi pesan terjadwalnya, hapus otomatis pesan baru (sehari, seminggu, atau sebulan), hapus riwayat untuk Anda, dan tandai semua chat sudah dibaca. Tulisan yang belum terkirim di sebuah chat disimpan sebagai draf, juga di aplikasi Telegram lain.

Pengaturan add-on sendiri ada di pengaturan NVDA, bagian **Telegram Access**, dengan susunan seperti WhatsApp Access: bahasa dan pesan baru mana yang dibacakan, lalu satu tombol untuk setiap kelompok:

- **Koneksi dan API ID**: tersambung saat NVDA mulai, memeriksa versi baru sekali sehari (dengan tombol untuk memeriksa sekarang), dan API ID Anda sendiri kalau mau.
- **Pembacaan dan petunjuk**: cara pesan baru dibacakan (lengkap, pengirimnya saja, atau suaranya saja), petunjuk tombol yang perlu ditekan, dan memutar pesan suara berikutnya saat satu pesan selesai.
- **Suara dan volume**: suara pesan baru di chat pribadi dan di grup (Klasik, Lonceng, Kalimba, Seruling, tanpa suara, atau file WAV Anda sendiri), folder tempat file WAV Anda menggantikan suara add-on, dan tiga volume.
- **Mikrofon, speaker, dan pesan suara**: mikrofon untuk merekam, speaker atau headphone untuk memutar pesan suara, kecepatan putar, stereo, dan kualitas.
- **Terjemahan**: bahasa untuk **Ctrl+T**, yang membacakan pesan dalam bahasa Anda (dua kali: menampilkannya) atau, di kotak pesan, menerjemahkan tulisan Anda (Ctrl+T lagi mengembalikan tulisan asli). Teks dikirim ke Google Translate hanya saat Anda menekan Ctrl+T.

## Pembaruan

Telegram Access memeriksa versi baru di GitHub releases sekali sehari, kalau pengaturannya tetap menyala. Kalau ada, add-on menampilkan apa yang baru lalu bertanya; **Unduh dan pasang** mengunduhnya, mencocokkannya dengan checksum dari GitHub, lalu memasangnya dengan installer NVDA sendiri, yang kemudian meminta NVDA dimulai ulang. **Periksa pembaruan** di bagian Pengaturan memeriksa sekarang juga.

## Panggilan

Panggilan suara antara dua orang bekerja seperti di aplikasi Telegram, dengan NVDA 2026.1 atau lebih baru (64-bit).

- **Ctrl+Shift+C** di chat seseorang, tombol **Panggilan suara** di samping namanya, atau **Panggilan suara** di menu chat menelepon orang itu. NVDA memberi tahu saat berdering, tersambung, dan berakhir, beserta alasannya (ditolak, sibuk, tidak diangkat).
- Saat ada yang menelepon, nada dering berbunyi dan NVDA menyebut siapa yang menelepon. Di program lain Anda tetap di tempat; di jendela Telegram panggilan langsung muncul, dengan **Terima**, **Tolak**, dan **Tolak dengan pesan** (jawaban cepat Telegram, atau tulis sendiri).
- Dari program apa pun: **NVDA+Alt+A** menerima, atau menampilkan lagi jendela panggilan; **NVDA+Alt+H** menolak atau mengakhiri panggilan; **NVDA+Alt+M** mematikan atau menyalakan mikrofon. Tombol ini sama dengan WhatsApp Access: kalau dua add-on terpasang, tombolnya bekerja untuk add-on yang sedang ada panggilan.
- Jendela panggilan berisi tombol yang sama, **Ctrl+M** untuk membisukan, **Ctrl+K** untuk kunci enkripsi panggilan (empat emoji yang sama di kedua pihak berarti aman), **Ctrl+I** untuk lama panggilan, dan pilihan mikrofon serta speaker yang bisa diganti saat panggilan. Escape menyembunyikan jendela; panggilan tetap berjalan.
- Selama panggilan, bagian atas jendela Telegram berisi **Kembali ke panggilan** dan **Matikan mikrofon**, seperti di WhatsApp Access.
- Kalau tombol-tombol ini Anda pindah di dialog Gestur Input NVDA, tombol dan petunjuknya menyebut tombol pilihan Anda.
- **Panggilan** di bagian Pengaturan berisi panggilan terakhir Anda, untuk menelepon balik atau mengirim pesan.

Pakai headset: lewat speaker, lawan bicara bisa mendengar suara NVDA. Nada dering ada di **Suara dan volume**. Panggilan memakai ntgcalls, library panggilan Telegram (LGPL-3), yang membuat add-on sekitar 12 MB lebih besar. Pesan suara yang dipercepat memakai Sonic (Apache 2.0).

## Belum ada

- Video call dan voice chat grup.
- Memposting story video, dan secret chat.

## Login dan privasi Anda

Telegram Access menyimpan login Anda di folder data lokal akun Windows Anda (`%LOCALAPPDATA%\NVDA Telegram Access`, dan folder `accounts` di dalamnya untuk akun yang Anda tambahkan), tidak pernah di pengaturan NVDA. Siapa pun yang memegang file itu bisa memakai Telegram Anda, jadi jangan dibagikan. **Pengaturan, Keluar dari Telegram di sini** menghapusnya, begitu juga saat perangkat ini dikeluarkan dari aplikasi Telegram lain.

Kode login dan kata sandi verifikasi dua langkah tidak pernah disimpan. File yang Anda buka dari pesan ditandai sebagai unduhan dari internet supaya diperiksa Windows, dan file yang bisa menjalankan program tidak pernah dibuka, hanya disimpan.

## Lisensi

GNU General Public License, versi 2 atau yang lebih baru. Telethon, library yang terhubung ke Telegram, berlisensi MIT, dan Opus, yang merekam dan memutar pesan suara, berlisensi BSD; lisensi keduanya dan lisensi library yang diperlukan Telethon ada di folder `lib` add-on.
