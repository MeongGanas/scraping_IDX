import yfinance as yf
import pandas as pd
from curl_cffi import requests as crequests # Library sakti penembus Cloudflare
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import time

# --- KONFIGURASI ---
IDX_SOURCE_URL = "https://idx.co.id/primary/StockData/GetSecuritiesStock?start=0&length=9999&code=&sector=&board=&language=id-id"

# Kriteria Screening
MAX_PER = 10
MAX_PBV = 1.5
MIN_ROE = 0.10

def get_all_idx_tickers():
    """Mengambil daftar saham menggunakan curl_cffi (Impersonate Chrome)"""
    print("Sedang mengunduh daftar saham dari IDX...")
    
    tickers = []
    
    try:
        # KUNCI SUKSES: impersonate="chrome"
        # Ini membuat request kita 99% identik dengan browser asli (HTTP/2 + TLS)
        response = crequests.get(
            IDX_SOURCE_URL,
            impersonate="chrome110", 
            headers={
                "Referer": "https://www.idx.co.id/id/data-pasar/data-saham/daftar-saham/",
                "Origin": "https://www.idx.co.id"
            },
            timeout=20
        )
        
        if response.status_code == 200:
            data_json = response.json()
            if 'data' in data_json:
                for item in data_json['data']:
                    code = item.get('Code')
                    if code and len(code) == 4:
                        tickers.append(f"{code}.JK")
            print(f"SUKSES: Berhasil mendapatkan {len(tickers)} saham dari Server IDX.")
            return list(set(tickers))
        else:
            raise Exception(f"Status Code {response.status_code}")

    except Exception as e:
        print(f"\n[WARNING] Gagal tembus IDX: {e}")
        print("Menggunakan DAFTAR HARDCODED (LQ45) agar script tetap jalan...")
        
        # Fallback Hardcoded (Anti Gagal)
        # Saya masukkan daftar LQ45 manual agar tidak tergantung link GitHub yang mati
        tickers = [
            'ACES.JK', 'ADRO.JK', 'AKRA.JK', 'AMRT.JK', 'ANTM.JK', 'ARTO.JK', 'ASII.JK', 
            'BBCA.JK', 'BBNI.JK', 'BBRI.JK', 'BBTN.JK', 'BMRI.JK', 'BRIS.JK', 'BRPT.JK', 
            'BUKA.JK', 'CPIN.JK', 'EMTK.JK', 'ESSA.JK', 'EXCL.JK', 'GOTO.JK', 'HRUM.JK', 
            'ICBP.JK', 'INCO.JK', 'INDF.JK', 'INKP.JK', 'INTP.JK', 'ITMG.JK', 'KLBF.JK', 
            'MAPI.JK', 'MBMA.JK', 'MDKA.JK', 'MEDC.JK', 'MERK.JK', 'PGAS.JK', 'PGEO.JK', 
            'PTBA.JK', 'SIDO.JK', 'SMGR.JK', 'SRTG.JK', 'TBIG.JK', 'TLKM.JK', 'TOWR.JK', 
            'UNTR.JK', 'UNVR.JK'
        ]
        return tickers

def analyze_stock(ticker):
    """Analisis satu saham"""
    try:
        stock = yf.Ticker(ticker)
        # Kita pakai .info tapi dengan handling error ketat
        try:
            # Mengambil info bisa lambat, yfinance kadang timeout
            details = stock.info
            price = details.get('currentPrice', details.get('regularMarketPrice', 0))
            per = details.get('trailingPE', 999)
            pbv = details.get('priceToBook', 999)
            roe = details.get('returnOnEquity', 0)
        except:
            return None 

        if price is None or price == 0: return None
        if per is None: per = 999
        if pbv is None: pbv = 999
        if roe is None: roe = 0

        return {
            'Ticker': ticker,
            'Price': price,
            'PER': per,
            'PBV': pbv,
            'ROE': roe
        }
    except:
        return None

# --- EKSEKUSI UTAMA ---
if __name__ == "__main__":
    start_time = datetime.now()
    
    # 1. Ambil Data
    all_tickers = get_all_idx_tickers()
    
    # OPSI: Jika ingin test cepat, uncomment baris bawah ini
    # all_tickers = all_tickers[:20] 
    
    print(f"\nMemulai analisis untuk {len(all_tickers)} saham...")
    print("Proses ini memakan waktu (tergantung internet & Yahoo Finance)...")
    
    results = []
    
    # 2. Scanning Parallel (Hati-hati jangan terlalu banyak workers nanti IP di-ban Yahoo)
    with ThreadPoolExecutor(max_workers=8) as executor:
        futures = executor.map(analyze_stock, all_tickers)
        count = 0
        for res in futures:
            if res:
                results.append(res)
            count += 1
            if count % 10 == 0: print(f".", end="", flush=True)

    # 3. Hasil
    df = pd.DataFrame(results)
    
    if not df.empty:
        # --- PERBAIKAN START ---
        # Masalah: Data dari yfinance kadang bercampur string/text
        # Solusi: Paksa konversi ke Angka (Float)
        
        cols_numeric = ['PER', 'PBV', 'ROE', 'Price']
        
        for col in cols_numeric:
            # errors='coerce' akan mengubah text error menjadi NaN (Not a Number)
            df[col] = pd.to_numeric(df[col], errors='coerce')
            
        # Isi data kosong (NaN) dengan angka default agar tidak error saat filter
        # PER & PBV diisi 999 (biar dianggap mahal dan tidak lolos filter)
        # ROE diisi -999 (biar dianggap jelek dan tidak lolos filter)
        df['PER'] = df['PER'].fillna(999)
        df['PBV'] = df['PBV'].fillna(999)
        df['ROE'] = df['ROE'].fillna(-999)
        # --- PERBAIKAN END ---

        # Terapkan Filter (Sekarang aman karena semua sudah jadi angka)
        undervalued = df[
            (df['PER'] > 0) & (df['PER'] < MAX_PER) &
            (df['PBV'] > 0) & (df['PBV'] < MAX_PBV) &
            (df['ROE'] > MIN_ROE)
        ].sort_values(by='PER')
        
        print("\n\n" + "="*60)
        print(f"HASIL SCREENING: {len(undervalued)} SAHAM UNDERVALUE")
        print("="*60)
        
        # Tampilkan format persen yang rapi (hanya untuk display)
        pd.set_option('display.max_rows', None)
        undervalued_display = undervalued.copy()
        undervalued_display['ROE'] = undervalued_display['ROE'].apply(lambda x: f"{x:.2%}")
        undervalued_display['PER'] = undervalued_display['PER'].round(3)
        undervalued_display['PBV'] = undervalued_display['PBV'].round(3)
        undervalued_display['Price'] = undervalued_display['Price'].map('{:,.0f}'.format) # Format harga ribuan
        
        print(undervalued_display[['Ticker', 'Price', 'PER', 'PBV', 'ROE']])
        
        # Simpan ke CSV
        filename = f"hasil_scan_{datetime.now().strftime('%Y%m%d_%H%M')}.csv"
        undervalued.to_csv(filename, index=False)
        print(f"\nHasil lengkap disimpan di file: {filename}")
        
    else:
        print("\nTidak ada saham yang lolos kriteria atau data kosong.")
    
    print(f"\nWaktu Eksekusi: {datetime.now() - start_time}")