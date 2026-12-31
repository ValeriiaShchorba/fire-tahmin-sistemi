# Fire Tahmin ve Proses Takip Sistemi

Üretim süreçlerinde fire oranını örnek veriler üzerinden tahmin etmek ve sonuçları görselleştirmek için hazırlanmış **yerel bir simülasyon prototipi**. Proje, üretim ve MES kavramlarını makine öğrenmesi, web geliştirme ve raporlama ile bir araya getirir.

> Projedeki veriler, stok referansları, kayıp miktarları ve model senaryoları kurgusaldır. Sistem gerçek fabrika verileriyle doğrulanmamıştır ve gerçek üretim kararlarında kullanılmak üzere tasarlanmamıştır.

## Özellikler

- **Canlı hat simülasyonu:** Tarayıcıda yaklaşık 3 saniyede bir örnek sıcaklık, basınç ve nem değeri üretilir; XGBoost modeli tahmini fire oranını döndürür.
- **Manuel senaryo:** Sürgülerle parametre değiştirerek farklı koşulların tahmine etkisi incelenir. Manuel senaryolar telemetri kaydına eklenmez.
- **Stok hafızası:** Üç örnek stok için referanslar ve önceki simülasyon tahminlerinin özeti gösterilir.
- **Fire kaynak dağılımı:** Örnek depo ve proses kayıpları karşılaştırılır. Formla girilen örnek depo kayıtları toplama eklenir.
- **Telemetri:** Stok ve makineye göre filtrelenen en fazla 500 son kayıt görüntülenir; CSV veya gerçek XLSX olarak dışa aktarılır.
- **Parametre yorumu:** Son örnek tahmin özetlenir. Referans sapması grafiği kural tabanlıdır; SHAP veya gerçek kök neden analizi değildir.
- **Görünüm:** Açık ve koyu tema, uyumlu kartlar ve grafikler.

## Kullanılan teknolojiler

Python 3.12, FastAPI, SQLite, pandas, NumPy, scikit-learn, XGBoost, JavaScript, Tailwind CSS ve Chart.js.

```text
Tarayıcıda simüle edilen veriler → FastAPI → XGBoost tahmini
                                            ↓
                                   SQLite simülasyon kayıtları
                                            ↓
                                 Grafikler ve CSV/XLSX raporları
```

## Kurulum

Python 3.12 kurulu bir bilgisayarda proje klasöründe PowerShell açın:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8010
```

Tarayıcıda **http://127.0.0.1:8010** adresini açın. Demo girişi: kullanıcı adı `demo`, şifre `demo`. API belgeleri: **http://127.0.0.1:8010/docs**. Sunucuyu durdurmak için terminalde `Ctrl+C` kullanın. Kurulumdan sonra Windows'ta `BASLAT.bat` ile de başlatılabilir.

Tailwind CSS, Chart.js ve yazı tipleri CDN üzerinden yüklenir; arayüz için internet bağlantısı gerekebilir.

## Model ve veri sınırlamaları

Model, `simulasyon_model_egit.py` içinde sabit rastgele tohumla üretilen 9.000 sentetik örnek üzerinde eğitilmiştir. Girdiler sıcaklık, basınç ve nemin stok bazlı örnek referanslardan farkı ile stok ve makine kodlarıdır. Sentetik test performansı gerçek fabrika performansını göstermez.

Canlı akış PLC veya gerçek sensör bağlantısı değildir. Örnek depo ve proses kayıpları ölçülmüş veri değildir. Risk eşikleri ve referans değerleri demonstrasyon içindir. `Tüm Makineler` seçeneği modelde orta makineyi örnek varsayılan olarak kullanır; makinelerin ortalaması değildir. E-posta gönderimi ve gerçek ERP/MES entegrasyonu bu sürümde yoktur.

SQLite dosyası uygulama açıldığında yerelde oluşturulur ve Git'e eklenmez. Giriş ekranı sadece gösterim amaçlıdır; API'leri koruyan gerçek kimlik doğrulama veya yetkilendirme sağlamaz. Uygulamayı genel internete açmayın. `joblib` model dosyalarını yalnızca güvenilir kaynaklardan yükleyin.

## Test

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
node tests/frontend_reports.test.cjs
```

İkinci komut için Node.js gerekir. Testler geçici bir SQLite veri tabanı kullanır; uygulama kayıtlarını değiştirmez.

## Dosya yapısı

| Dosya | Görevi |
|---|---|
| `index.html` | Uygulama arayüzü ve tarayıcı işlevleri |
| `main.py` | FastAPI uygulama giriş noktası |
| `simulasyon_api.py` | Tahmin, simülasyon kayıtları ve rapor API'si |
| `simulasyon_model_egit.py` | Sentetik veri üretimi ve XGBoost model eğitimi |
| `simulasyon_xgb.pkl` | Proje için eğitilmiş örnek model |
| `tests/` | API ve raporlama testleri |

## English summary

A local manufacturing scrap prediction prototype using FastAPI, XGBoost and SQLite. All data and process references are synthetic. The application is not validated for real production decisions.
