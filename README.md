# Discord Moderasyon Botu

Bu bot `.ban`, `.kick`, `.mute`, `.unmute`, `.warn`, `.clear`, `.lock`, `.unlock`, `.slowmode` ve bilgi komutlarını içerir.

## Kurulum

1. Discord Developer Portal'da bir Application oluştur.
2. Bot sekmesinden bot oluştur ve token'ı kopyala.
3. Bot -> Privileged Gateway Intents bölümünde `MESSAGE CONTENT INTENT` ve `SERVER MEMBERS INTENT` açık olsun.
4. OAuth2 -> URL Generator'da `bot` seç; gerekli izinleri seç ve botu sunucuna davet et.
5. Proje klasöründe `.env.example` dosyasının adını `.env` yap.
6. `.env` içindeki `DISCORD_TOKEN` değerini bot token'ıyla değiştir.
7. Korunacak rol ID'si `.env` içindeki `PROTECTED_ROLE_ID` değeridir. Varsayılan olarak `1578832764642263232` kullanılır.
8. Kayıt kanalının ID'si `.env` içindeki `REGISTER_CHANNEL_ID` değeridir.
9. `.erişimver` komutuyla verilecek rolün ID'si `.env` içindeki `ACCESS_ROLE_ID` değeridir.
10. `.erişimver` komutunu yalnızca `ACCESS_COMMAND_ROLE_ID` rolündeki kullanıcılar kullanabilir.
11. Ticket panel kanalı, kategori ve yetkili rol ID'leri `.env` içindeki ilgili değerlerdir.
12. Terminalde:

```powershell
py -3 -m pip install -r requirements.txt
py -3 bot.py
```

## Windows açılışında otomatik başlatma

PowerShell'i açıp şu komutu çalıştır:

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\setup-startup.ps1
```

Kurulumdan sonra bot Windows oturum açıldığında otomatik başlayacaktır.

## Komut örnekleri

- `.help`
- `.ban @uye spam`
- `.kick @uye kurallara uymadı`
- `.mute @uye 10m spam`
- `.unmute @uye`
- `.warn @uye küfür`
- `.warnings @uye`
- `.clear 20`
- `.lock`
- `.unlock`
- `.slowmode 5`
- `.serverinfo`
- `.userinfo @uye`
- `.avatar @uye`
- `.kurucu`
- `.erişimver` (bir kullanıcının mesajını yanıtlayarak)

## Otomatik kayıt

`REGISTER_CHANNEL_ID` ile ayarlanan kanalda kullanıcı bir isim yazdığında bot sunucu takma adını ayarlar. Her kelimenin ilk harfi büyük, diğerleri küçük olur:

- `mehmet can` -> `Mehmet Can`
- `AHMET YILMAZ` -> `Ahmet Yılmaz`

Botun **Üyeleri Yönet** yetkisi olması gerekir. Korunacak role sahip kullanıcılar otomatik kayda alınmaz.

## Ticket sistemi

Bot açılışta `TICKET_CHANNEL_ID` kanalına panel gönderir. Paneldeki butonlardan biri seçildiğinde kullanıcıya özel `ticket-1`, `ticket-2` gibi kanal açılır. Numara 100'e ulaştığında tekrar 1'den başlar.

Botun ticket kategorisinde **Kanalları Yönet** yetkisi ve yetkili rolü için erişim olması gerekir.

Ticket açıldığında bot kanala hoş geldin mesajı ve iki buton gönderir:

- **Ticket'a Katıl**: Yetkili rolündeki kullanıcı ticket'a katılır.
- **Ticketı Kapat**: Yetkili rolündeki kullanıcı ticket kanalını siler.

Ticket kapatılırken tüm mesajlar HTML dosyasına dönüştürülür ve `TICKET_ARCHIVE_CHANNEL_ID` kanalına gönderilir. Arşiv gönderilemezse ticket kanalı silinmez.
