# Telegram Access

NVDA için tasarlanmış sade bir pencerede kendi Telegram hesabınız. [WhatsApp Access](https://github.com/InfiArtt/whatsapp-access) ile aynı pencere düzenine ve aynı kısayol tuşlarına sahiptir; birini biliyorsanız diğerini de hemen kullanabilirsiniz. Üstelik Telegram'ın kendine özgü özelliklerini de barındırır: konulu gruplar, kanallar ve yorumları, anketler, botlar ve daha fazlası.

Telegram Access, doğrudan Telegram'ın resmi istemci API'si üzerinden Telegram ile iletişim kurar. Arka planda açık bir web tarayıcısına veya Telegram uygulamasına ihtiyaç duymaz; NVDA standart Windows listelerini ve düğmelerini okuduğu için yüzlerce sohbetiniz olsa bile pencere hızlı çalışır.

Bu eklenti bir bot değil, kendi hesabınıza açılan erişilebilir bir penceredir. Yalnızca sizin yazdıklarınızı, siz gönderdiğinizde iletir.

## Gereksinimler

- NVDA 2025.1 veya daha yeni bir sürüm.
- Bir Telegram hesabı ve giriş kodunu almak için telefonunuzda kurulu Telegram uygulaması.

`my.telegram.org` adresine girmenize gerek yoktur. Telegram Access, Telegram'ı kişisel hesapla kullanan her programın ihtiyaç duyduğu kendi yerleşik API ID kimliğine sahiptir; bu sayede tıpkı Telegram'ın kendi uygulamalarında olduğu gibi yalnızca telefon numaranızla giriş yaparsınız. İsterseniz kendi API ID ve API hash değerlerinizi eklenti ayarlarından girebilirsiniz.

## Başlarken

1. Eklentiyi kurun ve NVDA'yı yeniden başlatın.
2. **NVDA+Control+Shift+T** tuşlarına basın. İlk açılışta Telegram Access telefon numaranızı, ardından Telegram'ın gönderdiği giriş kodunu sorar. Hesabınızda iki adımlı doğrulama açıksa o parolayı da ister.
3. Sohbetlerinizin yer aldığı Telegram penceresi açılır.

Bundan sonra Telegram Access, NVDA başladığında otomatik olarak bağlanır ve pencere kapalı olsa bile yeni gelen mesajları seslendirir. **NVDA+Control+Shift+T** istediğiniz zaman pencereyi açar. Escape pencereyi kapatır ve Telegram arka planda bağlı kalmaya devam eder.

Bu kısayolu NVDA'nın **Girdi Hareketleri** iletişim kutusundaki **Telegram Access** kategorisi altından değiştirebilirsiniz.

## Pencere Düzeni

Sol tarafta bölümler yer alır: **Sohbetler**, **Hikâyeler**, **Arşivlenenler** ve **Ayarlar** (`Ctrl+1` ile `Ctrl+4` arası). Bir sohbeti açtığınızda sağ tarafta görüntülenir ve tıpkı WhatsApp Access'te olduğu gibi sohbet listesi sol yanında kalır.

- **Konulu gruplar** önce konularını listeler. `Enter` bir konuyu açar. Yazdığınız mesajlar o konuya gider, `Escape` ise konu listesine geri döner.
- **Kanallar** gönderilerini görüntülenme ve yorum sayılarıyla birlikte gösterir. Bir gönderi üzerinde **Alt+O** yorumları açar; burada yorumları okuyabilir ve yanıt yazabilirsiniz.
- **Anketler**: Bir anket üzerinde `Enter` tuşu seçenekleri ve sonuçları gösterir; oy verebilir veya oyunuzu geri alabilirsiniz.
- **Botlar**: Bir bot mesajı üzerinde **Alt+B**, basabileceğiniz bot düğmelerini listeler.
- **Son görülme**: Üstteki sohbet adı çevrimiçi durumunu, son görülme zamanını veya kimin yazdığını belirtir. **Alt+T** bu bilgiyi seslendirir.
- **Sohbet bilgisi** (sohbet menüsündeki **Bilgi** veya mesajların üzerindeki sohbet adını taşıyan düğme), Telegram uygulamalarındaki gibidir: genel bilgiler, grup veya kanal üyeleri (ya da bir kişiyle ortak gruplarınız) ve sohbette paylaşılan içerikler (fotoğraflar ve videolar, dosyalar, bağlantılar, müzik, sesli mesajlar ve GIF'ler — her birinin sayısıyla birlikte) ayrı sekmelerde yer alır. `Enter` seçili öğeyi açar veya oynatır; **İndirilenler'e kaydet** ve **Mesaja git** düğmeleri doğrudan ilgili işlemi yapar. `Ctrl+Tab` sekmeler arasında geçiş yapar.
- **Hikâyeler** (`Ctrl+2`), hikâyesi olan kişileri ve kanalları yeniler başta olacak şekilde listeler. `Enter` seçili kişinin hikâyelerini listeler; bir hikâye üzerinde `Enter` fotoğrafı veya videoyu açar ve açıklamasını okur. **Fotoğraf hikâyesi paylaş** düğmesi kişileriniz, yakın arkadaşlarınız veya herkes için 24 saatliğine hikâye paylaşır.
- **Gruplar ve kanallar**: `Ctrl+Shift+N` yeni grup veya kanal oluşturur ve kişilerinizi ekler. Bir grup veya kanalın menüsünde (`Uygulama` tuşu) üyeler (mesaj yazmak, çıkarmak veya yönetici yapmak için), kişi ekleme, davet bağlantısı ve ad/açıklama düzenleme seçenekleri bulunur.
- **Ekle** (`Alt+A`) dosya, kişi kartı, yeni anket veya test, çıkartma ya da kayıtlı GIF gönderir.
- **Kişiler** ve **Kişi ekle** seçenekleri **Ayarlar** bölümündedir.
- **Sesli mesajlar** doğrudan pencere içinde oynatılır: `Enter` oynatır veya duraklatır, `Sol` ve `Sağ Ok` 5 saniye geri veya ileri sarar, **Ctrl+S** ses tonunu inceltmeden 1, 1.5, 2, 2.5 veya 3 kat hızda oynatır ve **Alt+V** Telegram'ın sesli mesaj dökümünü metin olarak gösterir (Telegram Premium ile sınırsız; Premium olmadan haftada birkaç ücretsiz deneme hakkıyla).
- **Birden fazla mesaj seçimi**: `Aralık çubuğu` bir mesajı seçer veya seçimi kaldırır; ardından **Alt+F** seçilen tüm mesajları bir veya birden fazla sohbete iletir, **Delete** ise hepsini siler. `Escape` seçimi temizler.
- **Satır içi botlar**: Mesaj kutusunun başında `@gif kedi`, `@wiki NVDA` gibi bir satır içi bot adını ve aradığınız ifadeyi yazın. `Yukarı` ve `Aşağı Ok` bulunan sonuçlar arasında gezinir, `Enter` seçileni gönderir.
- Sohbet menüsündeki **Sohbeti dışa aktar…**, tüm sohbeti en eski mesajdan başlayarak bir metin (`.txt`) dosyasına yazar.
- Kayıtlı Mesajlar menüsündeki **Bir sohbetten kaydedilenler…**, belirli bir sohbetten kaydettiğiniz mesajları filtreleyip gösterir.
- **Birden fazla hesap**: **Ctrl+Shift+A** (veya Ayarlar bölümündeki **Hesaplar**) başka bir hesaba geçer veya yeni hesap ekler. Yeni mesajlar ve aramalar bağlı tüm hesaplara gelir; o an açık olmayan bir hesaba gelen bildirimler o hesabın adıyla başlar.

## Sesli Mesajlar

**Ctrl+R** kaydı başlatır. Kaydı durdurup dinlemek için tekrar **Ctrl+R**, göndermek için **Ctrl+Shift+R**, kaydı duraklatıp sürdürmek için **Ctrl+Shift+D**, iptal edip silmek için **Ctrl+D** veya `Escape` tuşlarına basın. Sesli mesaj, kayda başladığınızda açık olan sohbete, konuya veya yorumlara (bir mesajı yanıtlıyorsanız yanıt olarak) gönderilir.

Sesli mesajlar 48 kHz örnekleme hızında, mono veya stereo mikrofonlarda stereo olarak kaydedilir ve Telegram'ın kendi uygulamalarından çok daha net biçimde 128 kbps kalitesinde gönderilir. NVDA ayarlarındaki **Telegram Access** bölümünden mikrofonu, stereo kaydı, kaliteyi (Telegram'ın standart 32 kbps değerinden müzik için 192 kbps değerine kadar) ve sesli mesaj ses düzeyini seçebilirsiniz.

Tüm kısayolların listesi için pencere içindeyken **Ctrl+/** tuşlarına basın. En sık kullanılanlar:

| Kısayol | İşlevi |
| --- | --- |
| Enter | Sohbet listesinde sohbeti açar. Mesaj üzerinde sesli mesajı oynatır ya da fotoğrafı, dosyayı, anketi veya yorumları açar |
| Ctrl+R, Ctrl+Shift+R | Sesli mesaj kaydet, gönder |
| Alt+1, Alt+3, Alt+E | Mesajlar listesi, sohbet listesi, mesaj yazma kutusu |
| Alt+2 | İlk okunmamış mesaj |
| Alt+R, Alt+F, Alt+Y | Yanıtla, ilet, tepki ver |
| Alt+C, Ctrl+C | Mesaj metnini harf veya sözcük bazında okumak için pencerede aç, kopyala |
| Alt+D, Alt+L | İndirilenler klasörüne indir, bağlantıyı aç |
| Ctrl+J | İndirme ve yüklemelerin ilerleme durumu. Uzun süren aktarımlar yüzde 25, 50 ve 75'te otomatik bildirilir |
| Delete | Mesajı herkesten veya yalnızca kendinizden silin |
| Boş mesaj kutusunda Yukarı Ok | Son mesajınızı düzenleyin |
| Başta /, @, :ad | Mesaj kutusunda: bot komutları, grupta bahsedilecek kişiler, emoji (örneğin `:smile`) |
| Uygulama tuşu | Bir sohbet veya mesaj üzerinde yapılabilecek diğer tüm işlemler |
| Ctrl+N | Yeni sohbet: ad, `@kullanıcıadı`, telefon numarası veya `t.me` bağlantısı |
| NVDA+Ctrl+Tab | WhatsApp Access penceresine geç ve geri dön (yalnızca bu iki pencerede çalışır) |
| F6, F7, F8 | Ses düzeyi türünü seçin (ses efektleri, bildirimler, sesli mesajlar, arama sesi), ardından kısın veya açın |
| Alt+U | Sonraki okunmamış sohbet |
| Alt+Shift+1 - Alt+Shift+6 | Tümü, Okunmamış, Kişisel, Gruplar, Kanallar, Botlar |
| Alt+Shift+7 - Alt+Shift+9 | İlk üç Telegram klasörünüz; tamamı Filtre seçim kutusundadır |
| Ctrl+F | Açık sohbette, konuda veya yorumlarda mesaj arayın ve seçilene gidin |
| Alt+4 | Sabitlenmiş mesajlar |
| Ctrl+Shift+M, Ctrl+Shift+Y | Sonraki okunmamış bahsetme, mesajlarınıza gelen sonraki yeni tepki |
| Alt+Q | Yanıt olan bir mesajdayken yanıtladığı mesaja git |
| Alt+P | Windows OCR ile fotoğraftaki metni oku |
| Alt+M | Mesajı Kayıtlı Mesajlar'a kaydet |
| Alt+K | Mesaj bağlantısını kopyala (kanallar ve süper gruplar) |
| Ctrl+Shift+F | Tüm sohbetlerinizdeki mesajlarda arayın ve seçilene gidin |
| Ctrl+Shift+Enter, Ctrl+Alt+Enter | Mesaj kutusunda: sessiz gönder, mesajı zamanla |
| Ctrl+B, Ctrl+I, Ctrl+Shift+X, Ctrl+Shift+M, Ctrl+Shift+P | Mesaj kutusunda: kalın, eğik, üstü çizili, eş aralıklı, gizli metin (spoiler) |

## WhatsApp Access ile Birlikte Kullanım

Telegram Access ve [WhatsApp Access](https://github.com/InfiArtt/whatsapp-access) birlikte kurulu olduğunda tek bir sistem gibi çalışır:

- **Ortak arama kısayolları.** Arama hangi eklentide olursa olsun **NVDA+Alt+A** aramayı yanıtlar veya arama penceresini öne getirir, **NVDA+Alt+H** aramayı reddeder veya sonlandırır, **NVDA+Alt+M** mikrofonunuzu kapatır veya açar.
- **NVDA+Ctrl+Tab iki pencere arasında geçiş yapar.** Telegram penceresindeyken WhatsApp Access penceresini açar, WhatsApp Access penceresindeyken buraya geri döner (diğer pencere henüz açık değilse önce onu açar).
- **Aynı anda tek pencere.** Diğer pencere öne geldiğinde ayrıldığınız pencere gizlenir; böylece `Escape` yalnızca içinde bulunduğunuz pencereyi kapatır. Gizlenen pencere kapanmaz: **NVDA+Ctrl+Tab** veya kendi kısayolu bıraktığınız yerden geri getirir. Açık bir iletişim kutusu bulunan pencere kapanmadan yerinde kalır.
- **Başka programlarda hiçbir şey değişmez.** Bu iki pencerenin dışında **NVDA+Ctrl+Tab** her zamanki işlevini sürdürür.
- WhatsApp Access kurulu değilse **NVDA+Ctrl+Tab** eklentinin kurulu olmadığını veya kurulu olup çalışmadığını bildirir.

## Ayarlar

Pencere içindeki **Ayarlar** bölümünde şunlar yer alır:

- profiliniz: ad, hakkında ve kullanıcı adı;
- gizlilik: son görülme, telefon numarası, profil fotoğrafı, hakkında, doğum tarihi, iletilen mesajlar, aramalar ve sizi gruplara kimlerin ekleyebileceği;
- hesap: kişisel sohbetler, gruplar ve kanallar için Telegram bildirimleri, yeni sohbetlerde otomatik mesaj silme, belirli süre aktif olmazsanız hesabın silinme süresi, kullanılmayan cihazlardan otomatik çıkış süresi, kişilerinizde olmayanlardan gelen yeni sohbetleri arşivleme, mesaj okuma zamanını gizleme ve duyarlı içerik ayarı;
- oturum açık olan cihazlar (diğer cihazlardan çıkış yapabilirsiniz), engellenen kişiler ve kişileriniz.

Bir mesajın menüsünde mesajı kimlerin okuduğu (küçük gruplarda) ve kimlerin tepki verdiği; sohbet menüsünde ise zamanlanmış mesajlar, yeni mesajlar için otomatik silme süresi (1 gün, 1 hafta veya 1 ay), geçmişi kendiniz için temizleme ve tüm sohbetleri okundu olarak işaretleme seçenekleri bulunur. Bir sohbette yazıp göndermeden bıraktığınız metin taslak olarak saklanır ve diğer Telegram uygulamalarında da görünür.

Eklentinin kendi ayarları NVDA ayarları altındaki **Telegram Access** kategorisindedir ve WhatsApp Access ile aynı düzendedir: önce dil ve hangi yeni mesajların seslendirileceği, ardından her ayar grubu için ayrı bir düğme yer alır:

- **Bağlantı ve API ID**: NVDA başladığında bağlanma, günde bir kez yeni sürüm denetimi (şimdi denetleme düğmesiyle birlikte) ve isterseniz kendi API ID değerleriniz.
- **Seslendirme ve ipuçları**: Yeni mesajların nasıl okunacağı (tamamı, yalnızca gönderen veya yalnızca ses), hangi tuşlara basılacağını söyleyen ipuçları ve bir sesli mesaj bittiğinde sonrakini otomatik oynatma.
- **Sesler ve ses düzeyleri**: Kişisel sohbetlerdeki ve gruplardaki yeni mesaj sesleri (Klasik, Zil, Kalimba, Flüt, Yok veya kendi seçeceğiniz bir WAV dosyası), kendi WAV dosyalarınızı koyarak eklenti seslerini değiştirebileceğiniz klasör ve ses düzeyi kaydırıcıları.
- **Mikrofon, hoparlör ve sesli mesajlar**: Kayıt mikrofonu, sesli mesajların çalınacağı hoparlör veya kulaklık, oynatma hızı, stereo kayıt ve kayıt kalitesi.
- **Çeviri**: Mesajı kendi dilinizde okuyan (iki kez basıldığında pencerede gösteren) veya mesaj kutusundayken yazdığınızı çeviren (tekrar basıldığında kendi metninizi geri getiren) **Ctrl+T** kısayolunun dilleri. Metin yalnızca **Ctrl+T** tuşlarına bastığınızda Google Çeviri'ye gönderilir.

## Güncellemeler

Telegram Access, ayarı açık bıraktığınız sürece günde bir kez GitHub sürümlerinden yeni sürüm olup olmadığını denetler. Yeni sürüm bulunduğunda yenilikleri gösterir ve onayınızı sorar; **İndir ve kur** düğmesi paketi indirir, GitHub doğrulama toplamıyla (checksum) kontrol eder ve NVDA'nın kendi kurucusuyla kurup NVDA'yı yeniden başlatmanızı ister. Ayarlar bölümündeki **Güncellemeleri denetle** seçeneği anında kontrol yapar.

## Aramalar

İki kişi arasındaki sesli aramalar, 64 bit NVDA 2026.1 veya daha yeni sürümlerde tıpkı Telegram uygulamalarındaki gibi çalışır.

- Bir kişiyle olan sohbette **Ctrl+Shift+C**, adının yanındaki **Sesli arama** düğmesi veya sohbet menüsündeki **Sesli arama** seçeneği aramayı başlatır. NVDA karşı tarafın telefonunun çaldığını, bağlandığını, kapandığını ve kapanma nedenini (reddedildi, meşgul, yanıt yok) seslendirir.
- Biri sizi aradığında zil sesi çalar ve NVDA kimin aradığını söyler. Başka bir programdaysanız odağınız bozulmaz; Telegram penceresindeyseniz arama penceresi **Yanıtla**, **Reddet** ve **Mesajla reddet** (Telegram'ın hazır yanıtları veya kendi yazacağınız mesaj) düğmeleriyle hemen öne gelir.
- Herhangi bir programdan: **NVDA+Alt+A** aramayı yanıtlar veya arama penceresini öne getirir; **NVDA+Alt+H** aramayı reddeder veya sonlandırır; **NVDA+Alt+M** mikrofonunuzu kapatır veya açar. Bu tuşlar WhatsApp Access ile ortaktır: her iki eklenti kuruluyken arama hangisindeyse tuşlar onda çalışır.
- Arama penceresinde aynı düğmelerin yanı sıra mikrofonu kapatmak için **Ctrl+M**, aramanın şifreleme anahtarı için **Ctrl+K** (her iki tarafta aynı dört emojinin olması aramanın güvenli olduğunu gösterir), arama süresi için **Ctrl+I** ve arama sırasında değiştirilebilen mikrofon/hoparlör seçimi yer alır. `Escape` arama penceresini gizler; arama devam eder.
- Arama sırasında Telegram penceresinin üst kısmında **Aramaya dön** ve **Mikrofonu kapat** düğmeleri görünür.
- Bu kısayolları NVDA Girdi Hareketleri iletişim kutusundan değiştirirseniz, düğmeler ve ipuçları yeni atadığınız tuşları söyler.
- Ayarlar bölümündeki **Aramalar**, geri aramak veya mesaj yazmak için son aramalarınızı listeler.

Kulaklık kullanmanız önerilir; hoparlör kullanıldığında karşı taraf NVDA'nın sesini duyabilir. Zil sesi **Sesler ve ses düzeyleri** altındadır. Aramalar için Telegram'ın arama kitaplığı olan `ntgcalls` (LGPL-3) kullanılır; hızlı sesli mesaj oynatma için `Sonic` (Apache 2.0) kullanılır.

## Henüz Desteklenmeyenler

- Görüntülü aramalar ve grup sesli sohbetleri.
- Video hikâyesi paylaşma ve gizli sohbetler.

## Oturum ve Gizlilik

Telegram Access oturum bilgilerinizi asla NVDA ayarlarında değil, Windows kullanıcı hesabınızın yerel veri klasöründe (`%LOCALAPPDATA%\NVDA Telegram Access` ve eklediğiniz hesaplar için bunun içindeki `accounts` klasöründe) saklar. Bu dosyaya sahip olan herkes Telegram hesabınızı kullanabileceği için kimseyle paylaşmayın. **Ayarlar > Bu bilgisayarda Telegram oturumunu kapat** seçeneği veya başka bir Telegram uygulamasından bu cihazın oturumunu sonlandırmak dosyayı siler.

Giriş kodunuz veya iki adımlı doğrulama parolanız asla kaydedilmez. Mesajlardan açtığınız dosyalar internetten indirilmiş olarak işaretlenir (böylece Windows güvenlik denetiminden geçer) ve program çalıştırabilecek türdeki dosyalar asla doğrudan açılmaz, yalnızca kaydedilebilir.

## Derleme

Eklentiyi kaynak koddan derlemek için `python build_addon.py` komutunu çalıştırın. İlk derleme sesli mesajlar için Xiph'ten Opus ses kodeğini indirir ve Zig ile derler (`pip install -e ".[dev]"` Zig'i kurar); bu işlem yalnızca ilk seferde birkaç dakika sürer. Yerleşik API ID değerleri `TELEGRAM_API_ID` ve `TELEGRAM_API_HASH` ortam değişkenlerinden veya depo kök dizinindeki `telegram_api.json` dosyasından (`{"api_id": 12345, "api_hash": "..."}`) alınır. Git bu dosyayı yok sayar: API hash değerini asla depoya işlemeyin. Bu değerler olmadan derlenirse eklenti her kullanıcıdan kendi API ID değerini girmesini ister. `python build_addon.py --local` komutu eklentiyi NVDA'nın geliştirici `scratchpad` klasöründen denemek için aynı dosyayı `addon` klasörüne de yazar.

## Lisans

GNU Genel Kamu Lisansı (GPL), sürüm 2 veya sonrası. Telegram ile iletişim kuran Telethon kitaplığı MIT lisansı, sesli mesajları kaydedip oynatan Opus ise BSD lisansı altındadır; bunların ve Telethon bağımlılıklarının lisansları eklentinin `lib` klasöründe yer alır.
