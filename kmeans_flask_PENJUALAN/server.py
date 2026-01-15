# --- BAGIAN 1: Import Flask & Library Dasar ---
from flask import Flask, render_template, session, url_for, request, redirect, jsonify, make_response
import csv
import io
import os # Wajib ada untuk simpan file gambar
from sklearn.metrics import davies_bouldin_score, silhouette_score
from sklearn.preprocessing import StandardScaler

# --- BAGIAN 2: FIX MATPLOTLIB (Sangat Penting!) ---
# 'matplotlib.use' HARUS dijalankan SEBELUM 'import matplotlib.pyplot'
import matplotlib
matplotlib.use('Agg') # <--- EKSEKUSI INI DULUAN
import matplotlib.pyplot as plt # <--- BARU IMPORT INI # <--- Ini kuncinya! Jangan dipindah ke bawah.

# --- BAGIAN 3: Baru Import Pyplot & Pandas ---
import matplotlib.pyplot as plt 
import pandas as pd
import numpy as np
import mysql.connector as connection
from sklearn.cluster import KMeans
from datetime import datetime
from sklearn.metrics import davies_bouldin_score

app = Flask(__name__)
app.secret_key = 'admin'

# --- FUNGSI HELPER DATABASE ---

def get_db_connection():
    """Membuat dan mengembalikan koneksi database baru."""
    try:
        db = connection.connect(
            host="localhost",
            user="root",
            password="admin",
            database="klastering_barang",
            autocommit=True # Menggunakan autocommit untuk menyederhanakan kode
        )
        return db
    except connection.Error as err:
        print(f"Database connection error: {err}")
        # Dalam kasus gagal koneksi, kembalikan None atau raise error
        return None

def execute_query(sql, params=None, fetch=None):
    """Fungsi umum untuk mengeksekusi query. fetch=True untuk SELECT."""
    db = get_db_connection()
    if db is None:
        return [] if fetch else None
        
    try:
        cursor = db.cursor(dictionary=True)
        cursor.execute(sql, params or ())
        
        if fetch == 'one':
            result = cursor.fetchone()
        elif fetch == 'all':
            result = cursor.fetchall()
        else:
            result = None
        
        cursor.close()
        return result
        
    except connection.Error as err:
        print(f"Database query error: {err}")
        return [] if fetch else None
    finally:
        if db.is_connected():
            db.close()

# --- ROUTES AUTENTIKASI ---

@app.route('/')
def index():
    if not session.get('sudah_login'):
        return redirect(url_for('login'))
    return redirect(url_for('home'))

@app.route('/login',methods=['POST','GET'])
def login():
    if session.get('sudah_login'):
        return redirect(url_for('home'))

    pesan = None
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        
        sql = 'SELECT * FROM users WHERE username = %s AND password = %s'
        account = execute_query(sql, (username, password), fetch='one')
        
        if account:
            session['sudah_login'] = True
            session['id'] = account['id']
            session['username'] = account['username']
            return redirect(url_for('home'))
        else:
            pesan = "Sepertinya user / pass salah / akun tidak ada"
            
    return render_template('pages/login.html', pesan=pesan)

@app.route('/logout')
def logout():
    session.pop('sudah_login', None)
    session.pop('id', None)
    session.pop('username', None)
    return redirect(url_for('login', pesan='Anda telah logout'))

# --- ROUTES DATASET ---
@app.route('/tambah_manual', methods=['POST'])
def tambah_manual():
    if not session.get('sudah_login'):
        return redirect(url_for('login'))
    
    # Ambil data dari form
    data = (
        request.form.get('code'),
        request.form.get('produk'),
        request.form.get('class_produk'),
        request.form.get('penjualan'),
        request.form.get('transaksi'),
        request.form.get('item'),
        request.form.get('diskon') or 0,
        request.form.get('laba'),
        request.form.get('nilai_total') or 0,
        request.form.get('rata_rata') or 0
    )

    db = get_db_connection()
    if db:
        try:
            cursor = db.cursor()
            sql = """
                INSERT INTO dataset (code, produk, class_produk, penjualan, transaksi, item, diskon, laba, nilai_total, rata_rata) 
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """
            cursor.execute(sql, data)
            db.close()
            # Redirect kembali ke home dengan pesan sukses
            return redirect(url_for('home'))
        except Exception as e:
            print(f"Gagal tambah manual: {e}")
            return redirect(url_for('home'))
            
    return redirect(url_for('home'))

@app.route('/home', methods=['POST', 'GET'])
def home():
    if not session.get('sudah_login'):
        return redirect(url_for('login'))
        
    if request.method == 'POST':
        file = request.files.get('file')
        if file and file.filename != '':
            try:
                # Ambil ekstensi file
                ext = file.filename.split('.')[-1].lower()
                
                # Baca file berdasarkan ekstensi
                if ext == 'csv':
                    df = pd.read_csv(file)
                elif ext in ['xlsx', 'xls']:
                    df = pd.read_excel(file)
                else:
                    return render_template('pages/home.html', pesan="Format file tidak didukung!", status=False)

                # Pastikan data tidak kosong
                if df.empty:
                    return render_template('pages/home.html', pesan="File kosong!", status=False)

                db = get_db_connection()
                if db:
                    cursor = db.cursor()
                    # Query INSERT (sesuaikan urutan dengan kolom di database kamu)
                    sql = """
                        INSERT INTO dataset (code, produk, class_produk, penjualan, transaksi, item, diskon, laba, nilai_total, rata_rata) 
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """
                    
                    # Looping data dari DataFrame ke MySQL
                    # Kita gunakan .fillna(0) agar data yang kosong di Excel tidak bikin error
                    for _, row in df.fillna(0).iterrows():
                        values = (
                            str(row['code']), str(row['produk']), str(row['class_produk']),
                            float(row['penjualan']), float(row['transaksi']), float(row['item']),
                            float(row['diskon']), float(row['laba']), float(row['nilai_total']),
                            float(row['rata_rata'])
                        )
                        cursor.execute(sql, values)
                    
                    db.close()
                    return render_template('pages/home.html', pesan="Data Berhasil Disimpan!", status=True, data=execute_query('SELECT * FROM dataset', fetch='all'))
            
            except Exception as e:
                print(f"Error: {e}")
                return render_template('pages/home.html', pesan=f"Gagal memproses file: {str(e)}", status=False)
                
        return redirect(url_for('home'))
    
    # Bagian GET
    results = execute_query('SELECT * FROM dataset', fetch='all')
    return render_template('pages/home.html', data=results)

@app.route('/hapus_data')
def hapus_data():
    if not session.get('sudah_login'):
        return redirect(url_for('login'))
    
    # Menghapus semua data dari dataset dan instruksi
    execute_query("TRUNCATE TABLE dataset")
    execute_query("TRUNCATE TABLE instruksi")
    
    return redirect(url_for('home'))

# --- ROUTES K-MEANS ---

@app.route('/dashboard')
def dashboard():
    if not session.get('sudah_login'):
        return redirect(url_for('login'))
    return render_template('pages/dashboard.html')

@app.route('/elbow')
def elbow():
    if not session.get('sudah_login'):
        return redirect(url_for('login'))
    return render_template('pages/elbow.html')

@app.route('/hitung_elbow',methods=['POST','GET'])
def hitung_elbow():
    if request.method == 'POST':
        try:
            klaster = int(request.form['klaster'])
        except ValueError:
            # Handle input non-numerik
            return render_template('pages/elbow.html', pesan="Input klaster harus angka.")

        # Ambil data yang relevan. Hati-hati dengan kolom yang hilang di dataset!
        db = get_db_connection()
        tarik_data = pd.read_sql('SELECT penjualan, transaksi, item, diskon, laba, nilai_total FROM dataset', db)
        db.close()

        if tarik_data.empty:
             return render_template('pages/elbow.html', pesan="Data kosong. Silakan unggah data dulu.")
             
        wcss = []
        # Batasi jumlah klaster agar tidak terlalu besar
        max_k = min(klaster, len(tarik_data) - 1 if len(tarik_data) > 1 else 1) 
        
        for i in range(1, max_k + 1):
            kmeans = KMeans(n_clusters=i, n_init='auto', random_state=42) # Tambah random_state
            kmeans.fit(tarik_data)
            wcss.append(kmeans.inertia_)
        
        plt.figure()
        plt.plot(range(1, max_k + 1), wcss, marker='o')
        plt.ylabel('WCSS')
        plt.xlabel('Jumlah Klaster (K)')
        plt.title('Perhitungan Metode Elbow')
        stempel_waktu = datetime.now().strftime("%Y%m%d%H%M%S") # Format waktu lebih rapi
        nama_baru = stempel_waktu + '_plot.png'
        plt.savefig(f'static/temp/{nama_baru}')
        plt.close() # PENTING: Tutup plot untuk melepaskan memori

        return render_template('pages/hasil_elbow.html', gambar=nama_baru, wcss=wcss, max_k=max_k)
    return redirect(url_for('elbow'))


@app.route('/instruksi',methods=['POST','GET'])
def instruksi():
    if not session.get('sudah_login'):
        return redirect(url_for('login'))
        
    pesan = None
    if request.method == 'POST':
        klaster = request.form['klaster']
        iterasi = request.form['iterasi']

        temp_sql = []
        # Mendapatkan kolom yang dicentang
        fields = ['penjualan', 'transaksi', 'item', 'diskon', 'laba', 'nilai_total', 'rata_rata']
        for field in fields:
            if request.form.get(field):
                temp_sql.append(field)

        if not temp_sql:
            pesan = 'Wajib memilih minimal satu parameter untuk klastering!'
            return render_template('pages/instruksi.html', pesan=pesan)
        
        sqlan = f"SELECT {', '.join(temp_sql)} FROM dataset"
        
        # Simpan instruksi ke DB
        sql_insert = "INSERT INTO instruksi (kluster, iterasi, parameter) VALUES (%s, %s, %s)"
        db = get_db_connection()
        if db:
            cursor = db.cursor()
            cursor.execute(sql_insert, (klaster, iterasi, sqlan))
            db.close()
            pesan = 'Berhasil memasukkan instruksi klastering'
        else:
            pesan = 'Gagal menyimpan instruksi karena masalah database.'

        return render_template('pages/instruksi.html', pesan=pesan)
    
    return render_template('pages/instruksi.html')

@app.route('/klastering')
def klastering():
    if not session.get('sudah_login'):
        return redirect(url_for('login'))
        
    info_data = 'Kosong'
    info_instruksi = 'Kosong'
    saran = '! Syarat Tidak Terpenuhi. Silahkan cek data & instruksi !'
    lanjut = False

    sql_instruksi = "SELECT kluster, iterasi, parameter FROM instruksi ORDER BY id DESC LIMIT 1"
    instruksi_data = execute_query(sql_instruksi, fetch='one')

    if instruksi_data:
        info_instruksi = 'Tersedia'
        sql_data = instruksi_data['parameter']
        permintaan_klaster = int(instruksi_data['kluster'])
        permintaan_iterasi = int(instruksi_data['iterasi'])
        
        db = get_db_connection()
        hasil_data = pd.read_sql(sql_data, db)
        
        if db:
            hasil_id = pd.read_sql("SELECT id FROM dataset", db)['id'].tolist()
            db.close()
            
            if not hasil_data.empty and hasil_id:
                info_data = 'Tersedia'
                lanjut = True
            
    if lanjut:
        saran = 'Syarat Terpenuhi! Proses dapat Dilaksanakan'
        
        # --- PROSES SCALING ---
        scaler = StandardScaler()
        # Pastikan hanya data numerik dan tangani nilai NaN/Null
        data_clean = hasil_data.fillna(0)
        data_scaled = scaler.fit_transform(data_clean)
        
        # --- PROSES K-MEANS ---
        n_clusters = min(permintaan_klaster, len(data_clean))
        
        if n_clusters > 1:
            kmeans = KMeans(n_clusters=n_clusters, n_init='auto', max_iter=permintaan_iterasi, random_state=42)
            label = kmeans.fit_predict(data_scaled)

            # --- EVALUASI MODEL ---
            dbi = davies_bouldin_score(data_scaled, label)
            sil_score = silhouette_score(data_scaled, label)
            
            # Simpan ke session
            session['dbi'] = float(dbi)
            session['silhouette'] = float(sil_score)
            session.modified = True # <--- PENTING: Paksa Flask simpan perubahan session
            
            # --- UPDATE DATABASE ---
            db = get_db_connection()
            if db:
                cursor = db.cursor()
                sql_update = "UPDATE dataset SET cluster = %s WHERE id = %s"
                for k, id_val in enumerate(hasil_id):
                    if k < len(label):
                         cursor.execute(sql_update, (str(label[k]), str(id_val)))
                db.close()
        else:
            session['silhouette'] = 0.0
            session['dbi'] = 0.0
            session.modified = True
    
    return render_template('pages/klastering.html', 
                           info_data=info_data, 
                           info_instruksi=info_instruksi, 
                           saran=saran)

@app.route('/hasil_klastering')
def hasil_klastering():
    # Ambil parameter terakhir dari instruksi
    sql_param = "SELECT parameter FROM instruksi ORDER BY id DESC LIMIT 1"
    result = execute_query(sql_param, fetch='one')
    
    if result:
        hasil_param = result['parameter']
        # Membersihkan string SQL menjadi daftar kolom
        bersih = hasil_param.replace('SELECT ', '').replace(' FROM dataset', '')
        param_list = bersih.split(',')
    else:
        param_list = []

    return render_template('pages/hasil_klastering.html', param=param_list)

@app.route('/jumlah_klaster')
def jumlah_klaster():
    # Mengambil klaster unik dan menghitung jumlahnya
    sql_count = "SELECT cluster, COUNT(cluster) as jumlah FROM dataset GROUP BY cluster ORDER BY cluster"
    results = execute_query(sql_count, fetch='all')
    
    if not results:
        return make_response(jsonify({'label': [], 'jumlah': []}), 200)

    data = {
        'label': [item['cluster'] for item in results],
        'jumlah': [item['jumlah'] for item in results]
    }

    return make_response(jsonify(data), 200)



@app.route('/cek_per_cluster/<id>')
def cek_per_cluster(id):
    
    # 1. Dapatkan parameter apa yang digunakan untuk klastering
    sql_param = "SELECT parameter FROM instruksi ORDER BY id DESC LIMIT 1"
    param_result = execute_query(sql_param, fetch='one')
    
    if not param_result:
        return make_response(jsonify({"error": "Instruksi klastering tidak ditemukan"}), 400)
        
    hasil_param_sql = param_result['parameter']
    param_string = hasil_param_sql.replace('SELECT ', '').replace(' FROM dataset', '')
    param_list = [p.strip() for p in param_string.split(',')]
    
    db = get_db_connection()
    if db is None:
        return make_response(jsonify({"error": "Gagal koneksi database"}), 500)

    # 2. Dapatkan rata-rata KESELURUHAN dataset (untuk perbandingan)
    avg_query_parts = [f"AVG({p}) as {p}_avg" for p in param_list]
    overall_avg_query = f"SELECT {', '.join(avg_query_parts)} FROM dataset"
    
    overall_avg_decimal = pd.read_sql(overall_avg_query, db).iloc[0].to_dict()

    # Konversi Decimal (dari MySQL) ke float (PENTING untuk perhitungan)
    overall_avg = {key: float(value) for key, value in overall_avg_decimal.items()}

    # 3. Dapatkan data SPESIFIK untuk klaster ini
    cluster_data_query = f"SELECT produk, code, cluster, {param_string} FROM dataset WHERE cluster='{id}'"
    cluster_df = pd.read_sql(cluster_data_query, db)
    db.close() # Tutup koneksi setelah semua data diambil

    if cluster_df.empty:
        return make_response(jsonify({"error": f"Data untuk klaster {id} tidak ditemukan"}), 404)

    cluster_avg = cluster_df[param_list].mean()

    # 4. Buat Analisis dan Strategi Dinamis
    persona = []
    analysis_details = []
    rekomendasi = ""
    
    # Ambang batas perbandingan
    THRESHOLD_HIGH = 1.25
    THRESHOLD_LOW = 0.75
    
    # Fungsi Helper untuk Analisis
    def analyze_param(param, high_label, low_label, high_detail, low_detail):
        avg_key = f"{param}_avg"
        if param in cluster_avg and avg_key in overall_avg:
            avg_val = cluster_avg[param]
            overall_val = overall_avg[avg_key]
            
            if avg_val > overall_val * THRESHOLD_HIGH:
                persona.append(high_label)
                analysis_details.append(f"{high_detail} (Rata-rata klaster: {avg_val:.2f}, Rata-rata total: {overall_val:.2f}).")
            elif avg_val < overall_val * THRESHOLD_LOW:
                persona.append(low_label)
                analysis_details.append(f"{low_detail} (Rata-rata klaster: {avg_val:.2f}, Rata-rata total: {overall_val:.2f}).")
            else:
                analysis_details.append(f"Nilai {param.capitalize()} produk di klaster ini standar ({avg_val:.2f}).")


    analyze_param('penjualan', "Best Seller", "Slow Moving", "Penjualan produk di klaster ini JAUH DI ATAS rata-rata.", "Penjualan produk di klaster ini JAUH DI BAWAH rata-rata.")
    analyze_param('laba', "High Profit", "Low Profit", "Laba dari produk ini SANGAT TINGGI.", "Laba dari produk ini SANGAT RENDAH.")
    analyze_param('transaksi', "Sering Dibeli", "Jarang Dibeli", "Frekuensi transaksi TINGGI.", "Frekuensi transaksi RENDAH.")

    # Menentukan Rekomendasi Final
    persona_str = " ".join(persona)
    
    if "Best Seller" in persona_str and "High Profit" in persona_str:
        rekomendasi = "Strategi 'Champion': Pertahankan! Jadikan produk ini 'hero product'. Gunakan untuk program loyalitas, dan tawarkan produk premium lainnya kepada pembeli (upselling)."
    elif "Best Seller" in persona_str and "Low Profit" in persona_str:
        rekomendasi = "Strategi 'Cross-Sell': Produk ini laku keras tapi margin tipis. Gunakan sebagai 'pancingan'. WAJIB di-bundle (cross-sell) dengan produk 'High Profit' untuk menaikkan nilai laba per transaksi."
    elif "Slow Moving" in persona_str and "Low Profit" in persona_str:
        rekomendasi = "Strategi 'Review/Bundle': Produk ini 'bermasalah'. Pertimbangkan untuk mengurangi stok, cuci gudang (clearance sale), atau bundle paksa dengan produk 'Best Seller'."
    elif "Slow Moving" in persona_str and "High Profit" in persona_str:
        rekomendasi = "Strategi 'Niche Marketing': Produk ini jarang dibeli tapi untung besar. Targetkan pemasarannya ke segmen yang sangat spesifik (niche). Jangan beri diskon, fokus pada nilai/kualitas."
    else:
        rekomendasi = "Strategi 'Standar': Tidak ada karakteristik menonjol. Fokus pada peningkatan volume penjualan melalui promosi umum atau optimasi harga."

    if not persona_str:
        persona_str = "Klaster Standar"


    # 5. Siapkan data untuk dikirim ke frontend
    product_list = cluster_df[['produk', 'code', 'cluster']].values.tolist()

    response_data = {
        "products": product_list,
        "analysis": {
            "persona": persona_str,
            "details": "\n".join(analysis_details),
            "rekomendasi": rekomendasi,
            "cluster_avg": cluster_avg.to_dict() # Kirim rata-rata klaster juga
        }
    }
    
    return make_response(jsonify(response_data))


# --- ROUTE UNTUK PROSES EDIT DATA ---
@app.route('/edit_data', methods=['POST'])
def edit_data():
    if not session.get('sudah_login'):
        return redirect(url_for('login'))
    
    id_data = request.form.get('id')
    # Menyiapkan data untuk query UPDATE
    data_update = (
        request.form.get('produk'),
        request.form.get('class_produk'),
        request.form.get('penjualan'),
        request.form.get('transaksi'),
        request.form.get('item'),
        request.form.get('diskon') or 0,
        request.form.get('laba'),
        request.form.get('nilai_total') or 0,
        request.form.get('rata_rata') or 0,
        id_data # Digunakan untuk WHERE id = %s
    )

    db = get_db_connection()
    if db:
        try:
            cursor = db.cursor()
            sql = """
                UPDATE dataset 
                SET produk=%s, class_produk=%s, penjualan=%s, transaksi=%s, 
                    item=%s, diskon=%s, laba=%s, nilai_total=%s, rata_rata=%s 
                WHERE id=%s
            """
            cursor.execute(sql, data_update)
            db.close()
        except Exception as e:
            print(f"Gagal melakukan update: {e}")
            
    return redirect(url_for('home'))

# --- ROUTE UNTUK HAPUS SATU DATA ---
@app.route('/hapus_satu_data/<int:id>')
def hapus_satu_data(id):
    if not session.get('sudah_login'):
        return redirect(url_for('login'))
    
    # Menggunakan fungsi helper execute_query yang sudah Anda buat
    execute_query("DELETE FROM dataset WHERE id = %s", (id,))
    return redirect(url_for('home'))

# app.py (Perbaikan untuk menghindari bentrok di dashboard)

@app.route('/dbi') # <--- JANGAN GANTI NAMA ROUTE INI
def dbi():
    if not session.get('sudah_login'):
        return make_response(jsonify({'error': 'Unauthorized'}), 401)
    
    # Dapatkan nilai DBI dari session. Jika tidak ada, kembalikan None (yang akan jadi null di JSON).
    hasil_dbi = session.get('dbi') 
    
    # Pastikan selalu mengembalikan JSON agar JavaScript di dashboard.html bisa membacanya
    return make_response(jsonify({'dbi': hasil_dbi}), 200)

# Jika Anda ingin halaman HTML DBI tetap ada, Anda harus menggunakan NAMA ROUTE YANG BERBEDA:

@app.route('/api/silhouette')
def api_silhouette():
    if not session.get('sudah_login'):
        return make_response(jsonify({'error': 'Unauthorized'}), 401)
    
    hasil_sil = session.get('silhouette')
    return make_response(jsonify({'silhouette': hasil_sil}), 200)

@app.route('/detail_silhouette')
def detail_silhouette():
    if not session.get('sudah_login'):
        return redirect(url_for('login'))
    
    hasil_sil = session.get('silhouette')
    return render_template('pages/silhouette.html', data=hasil_sil)

@app.route('/detail_dbi') 
def detail_dbi():
    if not session.get('sudah_login'):
        return redirect(url_for('login'))
    
    hasil_dbi = session.get('dbi')
    # Menggunakan template HTML yang Anda tunjukkan
    return render_template('pages/dbi.html', data=hasil_dbi)

@app.route('/api/all')
def api_all():
    if not session.get('sudah_login'):
        return make_response(jsonify({"error": "Unauthorized"}), 401)
    
    # 1. Dapatkan koneksi database menggunakan fungsi helper
    db = get_db_connection()
    if db is None:
        # Menangani kegagalan koneksi
        return make_response(jsonify({"error": "Database connection failed"}), 500)
    
    try:
        # 2. Lanjutkan proses seperti semula
        cursor = db.cursor(dictionary=True)
        cursor.execute("SELECT id, produk, code, penjualan, laba, cluster FROM dataset")
        rows = cursor.fetchall()
        cursor.close()
        
        # Pastikan nilai numerik dikonversi ke float agar Chart.js bisa membaca
        for row in rows:
            # Menggunakan .get() untuk keamanan jika kolom tidak ada (meskipun seharusnya ada)
            row['penjualan'] = float(row.get('penjualan', 0))
            row['laba'] = float(row.get('laba', 0))
        
        return jsonify(rows)
        
    except connection.Error as err:
        print(f"Query error in api_all: {err}")
        return make_response(jsonify({"error": "Database query error"}), 500)
    
    finally:
        # 3. Pastikan koneksi ditutup
        if db.is_connected():
            db.close()



@app.route('/about')
def about():
    if not session.get('sudah_login'):
        return redirect(url_for('login'))
    return render_template('pages/about.html')
 
if __name__ == "__main__":
    # Matikan reloader biar tidak restart2 sendiri saat ada library grafik
    app.run(debug=True, use_reloader=False)