# AZURA bulut kurulumu (telefon + bilgisayar, tek veri)

Mimari: iki özel GitHub deposu.
- `azura-app`: kod (bu klasördeki dosyalar)
- `azura-vault`: verin (projelerin, notların, dosyaların)
Streamlit Cloud kodu çalıştırır; veriyi vault deposundan çeker, her kayıttan sonra geri yollar.

## 1) İki özel depo aç (GitHub)
1. `azura-vault` adında **Private** depo aç. "Add a README" işaretli olsun (boş olmasın).
2. `azura-app` adında **Private** depo aç.
3. Bu klasördeki dosyaları (azura_*.py, requirements.txt, .gitignore, .streamlit/config.toml)
   `azura-app` deposuna yükle (GitHub'da "Add file > Upload files"). `secrets.toml.ornek` yüklenebilir, içinde gerçek değer yok.
4. `azura-vault` boş kalabilir. Projeleri, notları ve dosyaları artık uygulamanın içinden eklersin; Obsidian gerekmiyor.

## 2) Token oluştur (sadece vault deposuna)
GitHub > Settings > Developer settings > Fine-grained tokens > Generate:
- Repository access: **Only select repositories** > `azura-vault`
- Permissions: **Contents: Read and write** (başka izin verme)
- Süre: 90 gün (bitince yenilersin)
Token'ı kimseyle paylaşma, sohbete de yapıştırma.

## 3) Streamlit Community Cloud
1. share.streamlit.io > GitHub ile giriş > Create app.
2. Repository: `azura-app`, Branch: `main`, Main file: `azura_app.py`.
3. Advanced settings > Secrets: `secrets.toml.ornek` içeriğini kendi değerlerinle yapıştır.
4. Deploy. İlk açılışta parola ekranı gelir.

## 4) Telefonda (yerleşim telefon ekranına göre sıkılaştırıldı)
Tarayıcıda adresi aç, parolayı gir, menüden "Ana ekrana ekle".

## Önemli kurallar
- Parola şart: parola tanımlı değilse uygulama kendini kapatır.
- Uygulamanın görünürlüğünü Streamlit'in Share ayarından da "yalnızca belirli kişiler" yap; ama buna güvenme, asıl koruma parola.
- Bulut sunucusu geçicidir; her kayıt hemen GitHub'a gider. "depoya gönderilemedi" hatası görürsen sayfayı kapatma, aynı işlemi tekrar dene.
- Tek kaynak `azura-vault` deposu: telefon da bilgisayar da aynı adresten uygulamaya girer, başka senkron gerekmez. Notları uygulamada "Notu düzenle" ile değiştirirsin.
- Yedek: Ayarlar > "Yedek hazırla (zip)". Ayda bir indirip sakla; GitHub'da da her kayıt geçmişte durur.
- Büyük dosya yükleme sınırı 25 MB (GitHub 100 MB'ı reddeder).
- Asistan için API anahtarı kullanırsan harcama limitini Anthropic konsolundan ayarla.
