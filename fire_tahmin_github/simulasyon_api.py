"""Bağımsız yerel demo: gerçek MES/PostgreSQL bağlantısı ve otomatik yazma yoktur."""
from pathlib import Path
import csv
import io
import sqlite3
import zipfile
from xml.sax.saxutils import escape
from datetime import datetime
from contextlib import contextmanager

import joblib
import pandas as pd
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parent
DB = ROOT / 'simulasyon_kayitlari.sqlite3'
app = FastAPI(title='Fire Tahmini — Simülasyon')
active_lot = 'LOT-A-901'
model = joblib.load(ROOT / 'simulasyon_xgb.pkl')
# Referanslar yalnizca sentetik egitim senaryosuna aittir.
PROFILES = {
    'LOT-A-901': {'name':'Stok-1 (PP)', 'temp':182.0, 'pressure':4.8, 'moisture':1.35, 'code':0},
    'LOT-B-204': {'name':'Stok-2 (ABS)', 'temp':208.0, 'pressure':5.2, 'moisture':0.90, 'code':1},
    'LOT-C-102': {'name':'Stok-3 (PA66)', 'temp':184.0, 'pressure':5.0, 'moisture':1.80, 'code':2},
}
MACHINES = {'INJ-01 (150T)':0, 'INJ-02 (250T)':1, 'INJ-03 (350T)':2, 'ALL':1}
# Grafik icin kurgusal baslangic verileri (kg); model tahminleri veya gercek olcumler degildir.
EXAMPLE_LOSSES = {
    'LOT-A-901': {'depo': 12.0, 'proses': 28.0},
    'LOT-B-204': {'depo': 8.0, 'proses': 22.0},
    'LOT-C-102': {'depo': 15.0, 'proses': 35.0},
}

@contextmanager
def connection():
    db = sqlite3.connect(DB)
    db.row_factory = sqlite3.Row
    db.execute('CREATE TABLE IF NOT EXISTS tahminler (id INTEGER PRIMARY KEY, timestamp TEXT, lot_no TEXT, machine TEXT, temp_c REAL, press_bar REAL, moist_pct REAL, pred_scrap REAL, status TEXT, kaynak TEXT)')
    cols = {row[1] for row in db.execute('PRAGMA table_info(tahminler)')}
    if 'model_version' not in cols:
        db.execute("ALTER TABLE tahminler ADD COLUMN model_version TEXT NOT NULL DEFAULT 'eski'")
    db.execute('CREATE TABLE IF NOT EXISTS depo_ornek (id INTEGER PRIMARY KEY, lot_no TEXT, neden TEXT, miktar REAL, aciklama TEXT)')
    db.execute('CREATE TABLE IF NOT EXISTS yorumlar (id INTEGER PRIMARY KEY, timestamp TEXT, lot_no TEXT, scrap_rate REAL, priority TEXT, comment TEXT)')
    db.commit()
    try:
        with db:
            yield db
    finally:
        db.close()

@app.on_event('startup')
def prepare_database():
    with connection():
        pass

class Prediction(BaseModel):
    temp: float = Field(..., ge=100, le=300)
    pressure: float = Field(..., ge=0, le=20)
    moisture: float = Field(..., ge=0, le=10)
    lot_no: str = Field(..., max_length=40)
    machine: str = Field(default='INJ-01 (150T)', max_length=60)

class Login(BaseModel):
    kullanici_adi: str
    sifre: str

class Depo(BaseModel):
    lot_no: str = Field(..., max_length=40)
    fire_nedeni: str = Field(..., max_length=80)
    miktar_kg: float = Field(..., gt=0, le=100000)
    aciklama: str = Field(default='', max_length=300)
    kullanici: str = Field(default='demo', max_length=80)

def infer(req):
    profile = PROFILES.get(req.lot_no)
    if profile is None or req.machine not in MACHINES:
        raise HTTPException(422, 'Bilinmeyen örnek stok veya makine.')
    values = pd.DataFrame([[req.temp-profile['temp'], req.pressure-profile['pressure'],
                            req.moisture-profile['moisture'], profile['code'], MACHINES[req.machine]]])
    val = round(float(model.predict(values)[0]), 2)
    return max(0.0, val)

def score(req, record):
    value = infer(req)
    status = 'KRİTİK' if value >= 5.5 else 'RİSKLİ' if value >= 3.5 else 'OPTİMAL'
    # Aşağıdakiler SHAP/model açıklaması değil, basit referans sapmasıdır.
    profile = PROFILES[req.lot_no]
    deviations = [abs(req.temp-profile['temp'])/10, abs(req.pressure-profile['pressure']), max(0,req.moisture-profile['moisture'])]
    total = sum(deviations)
    pct = [round(x*100/total) for x in deviations] if total else [0,0,0]
    if total: pct[2] = 100-pct[0]-pct[1]
    if record:
        with connection() as db:
            db.execute('INSERT INTO tahminler (timestamp,lot_no,machine,temp_c,press_bar,moist_pct,pred_scrap,status,kaynak,model_version) VALUES (?,?,?,?,?,?,?,?,?,?)',
                       (datetime.now().strftime('%Y-%m-%d %H:%M:%S'),req.lot_no,req.machine,req.temp,req.pressure,req.moisture,value,status,'simülasyon','v2'))
    with connection() as db:
        avg, count = db.execute("SELECT AVG(pred_scrap), COUNT(*) FROM tahminler WHERE lot_no=? AND model_version='v2'", (req.lot_no,)).fetchone()
    memory = round(avg, 2) if count else value
    return {'scrap_rate':value,'hafiza_scrap_rate':memory,'status':status,'machine':req.machine,
            'shap':{'temp_pct':pct[0],'press_pct':pct[1],'moist_pct':pct[2]},
            'hafiza_karti':{'durum':'SİMÜLASYON','renk':'text-sky-500',
            'aciklama':f'Bu stok için {count} simülasyon kaydı; ortalama tahmin %{memory:.2f}.'},
            'email_triggered':False,'veri_kaynagi':'simülasyon', 'model':'XGBoost'}

@app.get('/')
def index(): return FileResponse(ROOT / 'index.html')

@app.post('/api/login')
def login(req: Login):
    if req.kullanici_adi != 'demo' or req.sifre != 'demo':
        raise HTTPException(401, 'Demo giriş bilgileri: demo / demo')
    return {'status':'success','kullanici_adi':'demo','rol':'Demo'}

@app.post('/api/live-predict')
def live(req: Prediction): return score(req, True)

@app.post('/api/manual-predict')
def manual(req: Prediction): return score(req, False)

@app.post('/api/sistem/aktif-stok-ayarla')
def select_stock(lot_no: str):
    global active_lot
    if lot_no not in PROFILES:
        raise HTTPException(404, 'Örnek stok bulunamadı.')
    active_lot = lot_no
    return {'status':'success','aktif_lot':active_lot}

@app.get('/api/sistem/aktif-stok')
def get_stock(): return {'aktif_lot':active_lot}

@app.get('/api/rapor-verisi')
def reports(lot: str = 'ALL', machine: str = 'ALL'):
    with connection() as db:
        sql = "SELECT * FROM tahminler WHERE model_version='v2'"
        args = []
        if lot not in ('ALL', ''):
            sql += ' AND lot_no=?'
            args.append(lot)
        if machine not in ('ALL', '', 'Tüm Makineler'):
            sql += ' AND machine=?'
            args.append(machine)
        return [dict(x) for x in db.execute(sql + ' ORDER BY id DESC LIMIT 500', args)]

@app.get('/api/canli-hat-durumu')
def latest():
    rows=reports()
    return rows[0] if rows else {'status':'BEKLEMEDE','pred_scrap':0,'message':'Henüz simülasyon tahmini yok.'}

@app.get('/api/stok-risk-tablosu')
def risk_table():
    result = []
    with connection() as db:
        for lot, p in PROFILES.items():
            avg, count = db.execute("SELECT AVG(pred_scrap),COUNT(*) FROM tahminler WHERE lot_no=? AND model_version='v2'",(lot,)).fetchone()
            high = db.execute("SELECT temp_c FROM tahminler WHERE lot_no=? AND status=? AND model_version='v2' ORDER BY id DESC LIMIT 1",(lot,'KRİTİK')).fetchone()
            result.append({'lot_no':lot, 'dogru_proses_sicaklik':f"{p['temp']:.1f} °C",
                'dogru_proses_nem':f"%{p['moisture']:.2f}", 'fire_ihtimali_sicaklik':f'{high[0]:.1f} °C' if high else 'Kayıt yok',
                'beklenen_fire_ihtimali':f'%{avg:.2f}' if count else 'Kayıt yok', 'durum':f'{count} kayıt'})
    return result

@app.post('/api/fire/depo')
def warehouse(req: Depo):
    with connection() as db:
        db.execute('INSERT INTO depo_ornek (lot_no,neden,miktar,aciklama) VALUES (?,?,?,?)', (req.lot_no,req.fire_nedeni,req.miktar_kg,req.aciklama))
    return {'status':'success','kaynak':'örnek kullanıcı girişi'}

@app.get('/api/fire/analiz/{lot_no}')
def analysis(lot_no: str):
    if lot_no not in EXAMPLE_LOSSES:
        raise HTTPException(404, 'Örnek stok bulunamadı.')
    with connection() as db:
        entered=float(db.execute('SELECT COALESCE(SUM(miktar),0) FROM depo_ornek WHERE lot_no=?',(lot_no,)).fetchone()[0])
    depo=round(EXAMPLE_LOSSES[lot_no]['depo']+entered, 2)
    proses=EXAMPLE_LOSSES[lot_no]['proses']
    total=round(depo+proses,2)
    depo_share=round(100*depo/total,1) if total else 0
    return {'toplam_kayip_kg':total,'depo_firesi_kg':depo,'proses_firesi_kg':proses,
            'kayip_agirligi':{'depo_payi_yuzde':depo_share,'proses_payi_yuzde':round(100-depo_share,1) if total else 0},
            'kaynak':'kurgusal başlangıç verisi ve kullanıcı tarafından girilen örnek depo kayıtları',
            'ornek_depo_kg':EXAMPLE_LOSSES[lot_no]['depo'],'girilen_depo_kg':round(entered,2),'ornek_proses_kg':proses}

@app.post('/api/ai/fire-yorumu')
def interpretation():
    rows=reports(active_lot)
    last=rows[0] if rows else None
    distribution=analysis(active_lot)['kayip_agirligi']
    priority = 'DİKKAT' if last and last['pred_scrap']>=3.5 else 'STABİL'
    if last:
        with connection() as db:
            db.execute('INSERT INTO yorumlar (timestamp,lot_no,scrap_rate,priority,comment) VALUES (?,?,?,?,?)',
                (datetime.now().strftime('%Y-%m-%d %H:%M:%S'),active_lot,last['pred_scrap'],priority,'Sentetik model tahmini; gerçek üretim analizi değildir.'))
    return {'status':'success','oncelik':priority,
       'polimer_adi':active_lot,'depo_payi':distribution['depo_payi_yuzde'],'proses_payi':distribution['proses_payi_yuzde'],
       'teshisler':['Simülasyon verileriyle hesaplanan model tahmini: %'+str(last['pred_scrap']) if last else 'Henüz tahmin yok.', 'Bu yorum kök neden analizi değildir.'],
       'aksiyonlar':['Gerçek üretim için uzman değerlendirmesi ve doğrulama gereklidir.']}

@app.get('/api/ai-logs')
def logs():
    with connection() as db:
        rows = [dict(r) for r in db.execute('SELECT * FROM yorumlar ORDER BY id DESC LIMIT 50')]
    return [{'id':r['id'],'timestamp':r['timestamp'],'stock_code':r['lot_no'],
             'material':PROFILES.get(r['lot_no'],{}).get('name',r['lot_no']),
             'scrap_rate':r['scrap_rate'],'critical_params':'Simülasyon',
             'ai_comment':r['comment'],'priority':r['priority']} for r in rows]

def make_xlsx(rows):
    """Standart XLSX: kullanıcı girdileri formül değil, metin hücresidir."""
    headers=['Zaman','Makine / Hat','Stok Kodu','Sıcaklık (°C)','Tahmini Fire (%)','Durum','Kaynak']
    fields=['timestamp','machine','lot_no','temp_c','pred_scrap','status','kaynak']
    def cell(value, col, row):
        ref=f'{chr(65+col)}{row}'
        if isinstance(value,(int,float)) and not isinstance(value,bool):
            return f'<c r="{ref}"><v>{value}</v></c>'
        # XML 1.0'da izin verilmeyen kontrol karakterlerini çıkar.
        safe=''.join(ch for ch in str(value if value is not None else '') if ch in '\t\n\r' or ord(ch)>=32)
        return f'<c r="{ref}" t="inlineStr"><is><t xml:space="preserve">{escape(safe)}</t></is></c>'
    data=[headers]+[[r.get(k,'') for k in fields] for r in rows]
    sheet=''.join(f'<row r="{n}">'+''.join(cell(v,i,n) for i,v in enumerate(row))+'</row>' for n,row in enumerate(data,1))
    output=io.BytesIO()
    with zipfile.ZipFile(output,'w',zipfile.ZIP_DEFLATED) as z:
        z.writestr('[Content_Types].xml','''<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/></Types>''')
        z.writestr('_rels/.rels','''<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>''')
        z.writestr('xl/workbook.xml','''<?xml version="1.0" encoding="UTF-8"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="Simülasyon" sheetId="1" r:id="rId1"/></sheets></workbook>''')
        z.writestr('xl/_rels/workbook.xml.rels','''<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/></Relationships>''')
        z.writestr('xl/worksheets/sheet1.xml',f'''<?xml version="1.0" encoding="UTF-8"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><cols><col min="1" max="1" width="22" customWidth="1"/><col min="2" max="7" width="20" customWidth="1"/></cols><sheetData>{sheet}</sheetData></worksheet>''')
    return output.getvalue()

@app.get('/api/rapor-indir')
def export_report(format: str='csv', lot: str='ALL', machine: str='ALL'):
    rows=reports(lot=lot, machine=machine)
    if format == 'xlsx':
        return Response(make_xlsx(rows),media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',headers={'Content-Disposition':'attachment; filename=simulasyon_tahminleri.xlsx'})
    if format != 'csv':
        raise HTTPException(400, 'Desteklenen biçimler: csv ve xlsx.')
    out=io.StringIO()
    fields=['timestamp','lot_no','machine','temp_c','press_bar','moist_pct','pred_scrap','status','kaynak']
    writer=csv.DictWriter(out,fieldnames=fields,extrasaction='ignore'); writer.writeheader(); writer.writerows(rows)
    return Response('\ufeff'+out.getvalue(), media_type='text/csv', headers={'Content-Disposition':'attachment; filename=simulasyon_tahminleri.csv'})
