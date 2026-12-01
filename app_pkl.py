import tkinter as tk
from tkinter import messagebox, ttk, filedialog
import mysql.connector
import pandas as pd
from matplotlib.figure import Figure
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import letter
import os

# ==========================================
# KONFIGURASI DATABASE
# ==========================================
DB_CONFIG = {
    'host': 'localhost',
    'user': 'root',
    'password': '',  # Sesuaikan dengan password MySQL Anda
    'database': 'pkl_db2'
}

def get_db_connection():
    try:
        return mysql.connector.connect(**DB_CONFIG)
    except mysql.connector.Error as err:
        messagebox.showerror("Database Error", f"Gagal koneksi: {err}")
        return None

# ==========================================
# FUNGSI BANTU: TREEVIEW DENGAN KOLOM ID + NO URUT
# ==========================================
def buat_treeview(parent, kolom_tampil):
    """
    Membuat Treeview dengan 2 kolom identitas:
      - 'ID' : ID asli dari database (terlihat, agar bisa dipakai di form lain)
      - 'No' : nomor urut tampilan (1, 2, 3, ...)
    kolom_tampil: list of (key, heading, width) untuk kolom data.
    """
    semua_kolom = ("ID", "No") + tuple(k[0] for k in kolom_tampil)
    tree = ttk.Treeview(parent, columns=semua_kolom, show="headings")

    tree.heading("ID", text="ID")
    tree.column("ID", width=50, anchor="center")

    tree.heading("No", text="No")
    tree.column("No", width=45, anchor="center")

    for key, heading, w in kolom_tampil:
        tree.heading(key, text=heading)
        tree.column(key, width=w, anchor="w")

    tree["displaycolumns"] = ("ID", "No") + tuple(k[0] for k in kolom_tampil)
    return tree


def isi_treeview(tree, rows):
    """rows = list of tuple (id, *data). Tampilkan sebagai (ID, No, data...)."""
    for i, row in enumerate(rows, start=1):
        tree.insert("", "end", values=(row[0], i) + tuple(row[1:]))


# ==========================================
# 1. FORM LOGIN & HAK AKSES
# ==========================================
class LoginWindow:
    def __init__(self, root):
        self.root = root
        self.root.title("Login Sistem PKL")
        self.root.geometry("300x250")
        self.root.configure(bg="#ecf0f1")

        tk.Label(root, text="LOGIN APLIKASI PKL", font=("Arial", 14, "bold"),
                 bg="#ecf0f1", fg="#2c3e50").pack(pady=20)

        tk.Label(root, text="Username", bg="#ecf0f1").pack()
        self.entry_user = tk.Entry(root)
        self.entry_user.pack(pady=5)

        tk.Label(root, text="Password", bg="#ecf0f1").pack()
        self.entry_pass = tk.Entry(root, show="*")
        self.entry_pass.pack(pady=5)

        tk.Button(root, text="Login", command=self.proses_login,
                  bg="#27ae60", fg="white", width=15).pack(pady=15)

    def proses_login(self):
        user = self.entry_user.get()
        pw = self.entry_pass.get()

        conn = get_db_connection()
        if conn:
            try:
                cursor = conn.cursor()
                cursor.execute("SELECT role FROM users WHERE username=%s AND password=%s", (user, pw))
                result = cursor.fetchone()
                if result:
                    role = result[0]
                    self.root.destroy()
                    buka_aplikasi_utama(role, user)
                else:
                    messagebox.showerror("Gagal", "Username atau Password salah!")
            except mysql.connector.Error as err:
                messagebox.showerror("Error DB", f"Terjadi kesalahan: {err}")
            finally:
                conn.close()


# ==========================================
# 2. APLIKASI UTAMA (DASHBOARD)
# ==========================================
class AplikasiPKL:
    def __init__(self, root, role, username):
        self.root = root
        self.role = role
        self.username = username
        self.root.title(f"Sistem Informasi PKL - Dashboard ({role})")
        self.root.geometry("1150x720")

        # --- FRAME SIDEBAR ---
        sidebar = tk.Frame(root, bg="#2c3e50", width=220)
        sidebar.pack(side="left", fill="y")

        tk.Label(sidebar, text="MENU UTAMA", bg="#2c3e50", fg="white",
                 font=("Arial", 12, "bold")).pack(pady=15)

        if self.role == 'Admin':
            menu_items = [
                ("Dashboard Grafik", self.menu_dashboard),
                ("Data Siswa", self.menu_siswa),
                ("Data Perusahaan", self.menu_perusahaan),
                ("Data Pembimbing", self.menu_pembimbing),
                ("Penempatan PKL", self.menu_penempatan),
                ("Presensi & Jurnal", self.menu_presensi),
                ("Penilaian & Laporan", self.menu_nilai)
            ]
        else:
            menu_items = [("Lihat Nilai Saya", self.menu_nilai_siswa)]

        for text, command in menu_items:
            btn = tk.Button(sidebar, text=text, command=command, width=25,
                            anchor="w", bg="#34495e", fg="white", bd=0, pady=5)
            btn.pack(pady=2, padx=10)

        if self.role == 'Admin':
            tk.Button(sidebar, text="Backup DB", command=self.backup_db,
                      width=25, bg="#f39c12", fg="white").pack(side="bottom", pady=5)
            tk.Button(sidebar, text="Restore DB", command=self.restore_db,
                      width=25, bg="#d35400", fg="white").pack(side="bottom", pady=5)

        tk.Button(sidebar, text="Logout", command=self.logout,
                  width=25, bg="#e74c3c", fg="white").pack(side="bottom", pady=15)

        # --- FRAME KONTEN ---
        self.main_frame = tk.Frame(root, bg="white")
        self.main_frame.pack(side="right", fill="both", expand=True, padx=20, pady=20)

        if self.role == 'Admin':
            self.menu_dashboard()
        else:
            self.menu_nilai_siswa()

    def clear_frame(self):
        for widget in self.main_frame.winfo_children():
            widget.destroy()

    def logout(self):
        self.root.destroy()
        root_login = tk.Tk()
        app_login = LoginWindow(root_login)
        root_login.mainloop()

    # ==========================================
    # AMBIL ID DARI TREEVIEW (ID asli = values[0])
    # ==========================================
    def get_selected_id(self, tree):
        selected = tree.selection()
        if not selected:
            return None
        return tree.item(selected[0])['values'][0]

    # ==========================================
    # HAPUS UNIVERSAL
    # ==========================================
    def hapus_data(self, table_name, id_column, tree_widget, refresh_function):
        data_id = self.get_selected_id(tree_widget)
        if data_id is None:
            messagebox.showwarning("Peringatan", "Pilih data pada tabel terlebih dahulu!")
            return

        if messagebox.askyesno("Konfirmasi", f"Yakin ingin menghapus data ID {data_id}?"):
            conn = get_db_connection()
            if conn:
                try:
                    cursor = conn.cursor()
                    cursor.execute(f"DELETE FROM {table_name} WHERE {id_column} = %s", (data_id,))
                    conn.commit()
                    messagebox.showinfo("Sukses", "Data berhasil dihapus!")
                    refresh_function()
                except mysql.connector.Error as err:
                    messagebox.showerror("Error", f"Gagal menghapus: {err}")
                finally:
                    conn.close()

    # ==========================================
    # DROPDOWN PENEMPATAN (Nomor Urut)
    # ==========================================
    def get_data_penempatan(self):
        conn = get_db_connection()
        list_penempatan = []
        mapping_id = {}
        if conn:
            try:
                cursor = conn.cursor()
                cursor.execute("""
                    SELECT pen.id_penempatan, s.nama_siswa, p.nama_perusahaan
                    FROM penempatan_pkl pen
                    JOIN siswa s ON pen.id_siswa = s.id_siswa
                    JOIN perusahaan p ON pen.id_perusahaan = p.id_perusahaan
                    ORDER BY pen.id_penempatan
                """)
                for i, row in enumerate(cursor.fetchall(), start=1):
                    display_text = f"{i}. {row[1]} — {row[2]}"
                    list_penempatan.append(display_text)
                    mapping_id[display_text] = row[0]
            finally:
                conn.close()
        return list_penempatan, mapping_id

    # ==========================================
    # DASHBOARD STATISTIK
    # ==========================================
    def menu_dashboard(self):
        self.clear_frame()
        tk.Label(self.main_frame, text="DASHBOARD STATISTIK PKL",
                 font=("Arial", 16, "bold"), bg="white").pack(anchor="w", pady=10)

        conn = get_db_connection()
        if not conn:
            return

        try:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT p.nama_perusahaan, COUNT(pen.id_siswa)
                FROM penempatan_pkl pen
                JOIN perusahaan p ON pen.id_perusahaan = p.id_perusahaan
                GROUP BY p.nama_perusahaan
            """)
            data = cursor.fetchall()

            if not data:
                tk.Label(self.main_frame,
                         text="Belum ada data penempatan untuk ditampilkan.",
                         bg="white").pack()
                return

            perusahaan = [row[0] for row in data]
            jumlah = [row[1] for row in data]

            fig = Figure(figsize=(7, 4.2), dpi=100)
            ax = fig.add_subplot(111)
            ax.bar(perusahaan, jumlah, color='#3498db')
            ax.set_title("Jumlah Siswa PKL per Perusahaan")
            ax.set_ylabel("Jumlah Siswa")
            fig.autofmt_xdate(rotation=30)

            canvas_chart = FigureCanvasTkAgg(fig, master=self.main_frame)
            canvas_chart.draw()
            canvas_chart.get_tk_widget().pack(fill="both", expand=True, pady=20)
        except Exception as e:
            messagebox.showerror("Error", f"Gagal memuat grafik: {e}")
        finally:
            conn.close()

    # ==========================================
    # EKSPOR EXCEL & PDF
    # ==========================================
    def ekspor_excel(self):
        conn = get_db_connection()
        if not conn:
            return
        query = """
            SELECT s.nama_siswa, p.nama_perusahaan, n.nilai_sikap, n.nilai_kompetensi
            FROM nilai_pkl n
            JOIN penempatan_pkl pen ON n.id_penempatan = pen.id_penempatan
            JOIN siswa s ON pen.id_siswa = s.id_siswa
            JOIN perusahaan p ON pen.id_perusahaan = p.id_perusahaan
        """
        try:
            df = pd.read_sql(query, conn)
            file_path = filedialog.asksaveasfilename(
                defaultextension=".xlsx",
                filetypes=[("Excel Files", "*.xlsx")],
                title="Simpan Laporan Excel")
            if file_path:
                df.to_excel(file_path, index=False)
                messagebox.showinfo("Sukses", f"Laporan berhasil diekspor ke:\n{file_path}")
        except Exception as e:
            messagebox.showerror("Error", f"Gagal ekspor Excel: {e}")
        finally:
            conn.close()

    def ekspor_pdf(self):
        conn = get_db_connection()
        if not conn:
            return
        try:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT s.nama_siswa, p.nama_perusahaan, n.nilai_sikap, n.nilai_kompetensi
                FROM nilai_pkl n
                JOIN penempatan_pkl pen ON n.id_penempatan = pen.id_penempatan
                JOIN siswa s ON pen.id_siswa = s.id_siswa
                JOIN perusahaan p ON pen.id_perusahaan = p.id_perusahaan
            """)
            data = cursor.fetchall()

            file_path = filedialog.asksaveasfilename(
                defaultextension=".pdf",
                filetypes=[("PDF Files", "*.pdf")],
                title="Simpan Laporan PDF")
            if file_path:
                c = canvas.Canvas(file_path, pagesize=letter)
                c.setFont("Helvetica-Bold", 16)
                c.drawString(200, 750, "LAPORAN HASIL PKL SISWA")

                c.setFont("Helvetica", 12)
                y = 700
                c.drawString(50, y, "No | Nama Siswa | Perusahaan | Nilai Sikap | Nilai Kompetensi")
                y -= 20

                for idx, row in enumerate(data, 1):
                    c.drawString(50, y, f"{idx}. {row[0]} | {row[1]} | {row[2]} | {row[3]}")
                    y -= 20
                    if y < 50:
                        c.showPage()
                        y = 750
                c.save()
                messagebox.showinfo("Sukses", f"Laporan PDF disimpan di:\n{file_path}")
        except Exception as e:
            messagebox.showerror("Error", f"Gagal ekspor PDF: {e}")
        finally:
            conn.close()

    # ==========================================
    # BACKUP & RESTORE
    # ==========================================
    def backup_db(self):
        file_path = filedialog.asksaveasfilename(
            defaultextension=".sql",
            filetypes=[("SQL Files", "*.sql")],
            title="Simpan Backup Database")
        if file_path:
            try:
                cmd = f"C:/xampp/mysql/bin/mysqldump.exe -u root pkl_db2 > \"{file_path}\""
                os.system(cmd)
                messagebox.showinfo("Sukses", "Backup Database Berhasil!")
            except Exception as e:
                messagebox.showerror("Error", f"Gagal backup: {e}")

    def restore_db(self):
        file_path = filedialog.askopenfilename(
            filetypes=[("SQL Files", "*.sql")],
            title="Pilih File Backup SQL")
        if file_path:
            try:
                cmd = f"C:/xampp/mysql/bin/mysql.exe -u root pkl_db2 < \"{file_path}\""
                os.system(cmd)
                messagebox.showinfo("Sukses", "Restore Database Berhasil! Silakan restart aplikasi.")
            except Exception as e:
                messagebox.showerror("Error", f"Gagal restore: {e}")

    # ==========================================
    # DATA SISWA
    # ==========================================
    def menu_siswa(self):
        self.clear_frame()
        tk.Label(self.main_frame, text="DATA SISWA PKL",
                 font=("Arial", 16, "bold"), bg="white").pack(anchor="w", pady=10)

        form = tk.Frame(self.main_frame, bg="white")
        form.pack(anchor="w", pady=10)
        tk.Label(form, text="NIS:", bg="white").grid(row=0, column=0)
        ent_nis = tk.Entry(form); ent_nis.grid(row=0, column=1, padx=5)
        tk.Label(form, text="Nama:", bg="white").grid(row=0, column=2)
        ent_nama = tk.Entry(form); ent_nama.grid(row=0, column=3, padx=5)
        tk.Label(form, text="Kelas:", bg="white").grid(row=0, column=4)
        ent_kelas = tk.Entry(form); ent_kelas.grid(row=0, column=5, padx=5)
        tk.Label(form, text="Jurusan:", bg="white").grid(row=0, column=6)
        ent_jurusan = tk.Entry(form); ent_jurusan.grid(row=0, column=7, padx=5)

        def simpan():
            if not ent_nis.get() or not ent_nama.get():
                messagebox.showwarning("Peringatan", "NIS dan Nama tidak boleh kosong!")
                return
            conn = get_db_connection()
            if conn:
                try:
                    cursor = conn.cursor()
                    cursor.execute(
                        "INSERT INTO siswa (nis, nama_siswa, kelas, jurusan) VALUES (%s, %s, %s, %s)",
                        (ent_nis.get(), ent_nama.get(), ent_kelas.get(), ent_jurusan.get()))
                    conn.commit()
                    messagebox.showinfo("Sukses", "Data Ditambahkan")
                    self.menu_siswa()
                except mysql.connector.Error as err:
                    messagebox.showerror("Error", f"Gagal menyimpan: {err}")
                finally:
                    conn.close()

        tk.Button(form, text="Simpan", command=simpan,
                  bg="#3498db", fg="white").grid(row=0, column=8, padx=10)

        tk.Button(self.main_frame, text="Hapus Data Terpilih",
                  bg="#e74c3c", fg="white",
                  command=lambda: self.hapus_data(
                      "siswa", "id_siswa", self.tree_siswa, self.menu_siswa)
                  ).pack(anchor="w", pady=5)

        self.tree_siswa = buat_treeview(
            self.main_frame,
            [("nis", "NIS", 100), ("nama", "Nama", 200),
             ("kelas", "Kelas", 80), ("jurusan", "Jurusan", 120)])
        self.tree_siswa.pack(fill="both", expand=True)

        conn = get_db_connection()
        if conn:
            try:
                cursor = conn.cursor()
                cursor.execute("SELECT id_siswa, nis, nama_siswa, kelas, jurusan FROM siswa ORDER BY id_siswa")
                isi_treeview(self.tree_siswa, cursor.fetchall())
            finally:
                conn.close()

    # ==========================================
    # DATA PERUSAHAAN
    # ==========================================
    def menu_perusahaan(self):
        self.clear_frame()
        tk.Label(self.main_frame, text="DATA PERUSAHAAN",
                 font=("Arial", 16, "bold"), bg="white").pack(anchor="w", pady=10)

        form = tk.Frame(self.main_frame, bg="white")
        form.pack(anchor="w", pady=10)
        tk.Label(form, text="Nama PT:", bg="white").grid(row=0, column=0)
        ent_nama = tk.Entry(form); ent_nama.grid(row=0, column=1, padx=5)
        tk.Label(form, text="Alamat:", bg="white").grid(row=0, column=2)
        ent_alamat = tk.Entry(form); ent_alamat.grid(row=0, column=3, padx=5)

        def simpan():
            conn = get_db_connection()
            if conn:
                try:
                    cursor = conn.cursor()
                    cursor.execute(
                        "INSERT INTO perusahaan (nama_perusahaan, alamat) VALUES (%s, %s)",
                        (ent_nama.get(), ent_alamat.get()))
                    conn.commit()
                    messagebox.showinfo("Sukses", "Data Ditambahkan")
                    self.menu_perusahaan()
                except mysql.connector.Error as err:
                    messagebox.showerror("Error", f"Gagal menyimpan: {err}")
                finally:
                    conn.close()

        tk.Button(form, text="Simpan", command=simpan,
                  bg="#3498db", fg="white").grid(row=0, column=4, padx=10)

        tk.Button(self.main_frame, text="Hapus Data Terpilih",
                  bg="#e74c3c", fg="white",
                  command=lambda: self.hapus_data(
                      "perusahaan", "id_perusahaan", self.tree_pt, self.menu_perusahaan)
                  ).pack(anchor="w", pady=5)

        self.tree_pt = buat_treeview(
            self.main_frame,
            [("nama", "Nama Perusahaan", 220), ("alamat", "Alamat", 300)])
        self.tree_pt.pack(fill="both", expand=True)

        conn = get_db_connection()
        if conn:
            try:
                cursor = conn.cursor()
                cursor.execute("SELECT id_perusahaan, nama_perusahaan, alamat FROM perusahaan ORDER BY id_perusahaan")
                isi_treeview(self.tree_pt, cursor.fetchall())
            finally:
                conn.close()

    # ==========================================
    # DATA PEMBIMBING
    # ==========================================
    def menu_pembimbing(self):
        self.clear_frame()
        tk.Label(self.main_frame, text="DATA PEMBIMBING",
                 font=("Arial", 16, "bold"), bg="white").pack(anchor="w", pady=10)

        form = tk.Frame(self.main_frame, bg="white")
        form.pack(anchor="w", pady=10)
        tk.Label(form, text="Nama:", bg="white").grid(row=0, column=0)
        ent_nama = tk.Entry(form); ent_nama.grid(row=0, column=1, padx=5)
        tk.Label(form, text="Jenis:", bg="white").grid(row=0, column=2)
        ent_jenis = ttk.Combobox(form, values=["Sekolah", "Industri"])
        ent_jenis.grid(row=0, column=3, padx=5)

        def simpan():
            conn = get_db_connection()
            if conn:
                try:
                    cursor = conn.cursor()
                    cursor.execute(
                        "INSERT INTO pembimbing (nama_pembimbing, jenis) VALUES (%s, %s)",
                        (ent_nama.get(), ent_jenis.get()))
                    conn.commit()
                    messagebox.showinfo("Sukses", "Data Ditambahkan")
                    self.menu_pembimbing()
                except mysql.connector.Error as err:
                    messagebox.showerror("Error", f"Gagal menyimpan: {err}")
                finally:
                    conn.close()

        tk.Button(form, text="Simpan", command=simpan,
                  bg="#3498db", fg="white").grid(row=0, column=4, padx=10)

        tk.Button(self.main_frame, text="Hapus Data Terpilih",
                  bg="#e74c3c", fg="white",
                  command=lambda: self.hapus_data(
                      "pembimbing", "id_pembimbing", self.tree_pem, self.menu_pembimbing)
                  ).pack(anchor="w", pady=5)

        self.tree_pem = buat_treeview(
            self.main_frame,
            [("nama", "Nama Pembimbing", 250), ("jenis", "Jenis", 120)])
        self.tree_pem.pack(fill="both", expand=True)

        conn = get_db_connection()
        if conn:
            try:
                cursor = conn.cursor()
                cursor.execute("SELECT id_pembimbing, nama_pembimbing, jenis FROM pembimbing ORDER BY id_pembimbing")
                isi_treeview(self.tree_pem, cursor.fetchall())
            finally:
                conn.close()

    # ==========================================
    # PENEMPATAN PKL
    # ==========================================
    def menu_penempatan(self):
        self.clear_frame()
        tk.Label(self.main_frame, text="PENEMPATAN LOKASI PKL",
                 font=("Arial", 16, "bold"), bg="white").pack(anchor="w", pady=10)
        tk.Label(self.main_frame,
                 text="*Isi ID Siswa / ID PT / ID Pembimbing sesuai kolom ID di tabel master.",
                 fg="red", bg="white").pack(anchor="w")

        form = tk.Frame(self.main_frame, bg="white")
        form.pack(anchor="w", pady=10)
        tk.Label(form, text="ID Siswa:", bg="white").grid(row=0, column=0)
        ent_siswa = tk.Entry(form, width=5); ent_siswa.grid(row=0, column=1, padx=5)
        tk.Label(form, text="ID PT:", bg="white").grid(row=0, column=2)
        ent_pt = tk.Entry(form, width=5); ent_pt.grid(row=0, column=3, padx=5)
        tk.Label(form, text="ID Pembimbing:", bg="white").grid(row=0, column=4)
        ent_pem = tk.Entry(form, width=5); ent_pem.grid(row=0, column=5, padx=5)
        tk.Label(form, text="Tgl Mulai:", bg="white").grid(row=0, column=6)
        ent_mulai = tk.Entry(form, width=12); ent_mulai.grid(row=0, column=7, padx=5)
        tk.Label(form, text="Tgl Selesai:", bg="white").grid(row=0, column=8)
        ent_selesai = tk.Entry(form, width=12); ent_selesai.grid(row=0, column=9, padx=5)

        def simpan():
            conn = get_db_connection()
            if conn:
                try:
                    cursor = conn.cursor()
                    cursor.execute(
                        "INSERT INTO penempatan_pkl "
                        "(id_siswa, id_perusahaan, id_pembimbing, tanggal_mulai, tanggal_selesai) "
                        "VALUES (%s, %s, %s, %s, %s)",
                        (ent_siswa.get(), ent_pt.get(), ent_pem.get(),
                         ent_mulai.get(), ent_selesai.get()))
                    conn.commit()
                    messagebox.showinfo("Sukses", "Penempatan Berhasil Dibuat")
                    self.menu_penempatan()
                except mysql.connector.IntegrityError:
                    messagebox.showerror(
                        "Gagal",
                        "ID Siswa, ID PT, atau ID Pembimbing tidak valid/tidak ditemukan!")
                except Exception as e:
                    messagebox.showerror("Error", f"Gagal menyimpan: {e}")
                finally:
                    conn.close()

        tk.Button(form, text="Tempatkan", command=simpan,
                  bg="#3498db", fg="white").grid(row=0, column=10, padx=10)

        tk.Button(self.main_frame, text="Batalkan Penempatan Terpilih",
                  bg="#e74c3c", fg="white",
                  command=lambda: self.hapus_data(
                      "penempatan_pkl", "id_penempatan", self.tree_pen, self.menu_penempatan)
                  ).pack(anchor="w", pady=5)

        self.tree_pen = buat_treeview(
            self.main_frame,
            [("siswa", "Siswa", 180), ("pt", "Perusahaan", 200),
             ("pem", "Pembimbing", 180), ("mulai", "Mulai", 100),
             ("selesai", "Selesai", 100)])
        self.tree_pen.pack(fill="both", expand=True)

        conn = get_db_connection()
        if conn:
            try:
                cursor = conn.cursor()
                cursor.execute("""
                    SELECT pen.id_penempatan, s.nama_siswa, p.nama_perusahaan,
                           pb.nama_pembimbing, pen.tanggal_mulai, pen.tanggal_selesai
                    FROM penempatan_pkl pen
                    JOIN siswa s ON pen.id_siswa = s.id_siswa
                    JOIN perusahaan p ON pen.id_perusahaan = p.id_perusahaan
                    JOIN pembimbing pb ON pen.id_pembimbing = pb.id_pembimbing
                    ORDER BY pen.id_penempatan
                """)
                isi_treeview(self.tree_pen, cursor.fetchall())
            finally:
                conn.close()

    # ==========================================
    # PRESENSI & JURNAL (DROPDOWN)
    # ==========================================
    def menu_presensi(self):
        self.clear_frame()
        tk.Label(self.main_frame, text="PRESENSI & JURNAL KEGIATAN",
                 font=("Arial", 16, "bold"), bg="white").pack(anchor="w", pady=10)

        tab_control = ttk.Notebook(self.main_frame)
        tab_presensi = ttk.Frame(tab_control)
        tab_jurnal = ttk.Frame(tab_control)
        tab_control.add(tab_presensi, text='Presensi')
        tab_control.add(tab_jurnal, text='Jurnal')
        tab_control.pack(expand=1, fill="both")

        list_penempatan, mapping_id = self.get_data_penempatan()

        # --- TAB PRESENSI ---
        form_pres = tk.Frame(tab_presensi)
        form_pres.pack(pady=10)
        tk.Label(form_pres, text="Pilih Siswa:").grid(row=0, column=0)
        cb_penempatan = ttk.Combobox(form_pres, values=list_penempatan,
                                     width=40, state="readonly")
        cb_penempatan.grid(row=0, column=1, padx=5)
        tk.Label(form_pres, text="Tgl (YYYY-MM-DD):").grid(row=0, column=2)
        e_tgl = tk.Entry(form_pres, width=12); e_tgl.grid(row=0, column=3)
        tk.Label(form_pres, text="Status:").grid(row=0, column=4)
        e_status = ttk.Combobox(form_pres, values=["Hadir", "Izin", "Sakit", "Alpa"],
                                width=10)
        e_status.grid(row=0, column=5)

        def simpan_presensi():
            if not cb_penempatan.get():
                messagebox.showwarning("Peringatan", "Pilih siswa terlebih dahulu!")
                return
            id_penempatan_asli = mapping_id[cb_penempatan.get()]
            conn = get_db_connection()
            if conn:
                try:
                    cursor = conn.cursor()
                    cursor.execute(
                        "INSERT INTO presensi_pkl "
                        "(id_penempatan, tanggal, status, jam_masuk, jam_keluar) "
                        "VALUES (%s, %s, %s, '08:00', '16:00')",
                        (id_penempatan_asli, e_tgl.get(), e_status.get()))
                    conn.commit()
                    messagebox.showinfo("Sukses", "Presensi Dicatat")
                    self.menu_presensi()
                except Exception as e:
                    messagebox.showerror("Error", f"Terjadi kesalahan: {e}")
                finally:
                    conn.close()

        tk.Button(form_pres, text="Simpan Presensi", command=simpan_presensi,
                  bg="#27ae60", fg="white").grid(row=0, column=6, padx=10)

        self.tree_pres = buat_treeview(
            tab_presensi,
            [("siswa", "Siswa", 200), ("tgl", "Tanggal", 120),
             ("status", "Status", 100)])
        self.tree_pres.pack(fill="both", expand=True, pady=10)

        tk.Button(tab_presensi, text="Hapus Presensi Terpilih",
                  bg="#e74c3c", fg="white",
                  command=lambda: self.hapus_data(
                      "presensi_pkl", "id_presensi", self.tree_pres, self.menu_presensi)
                  ).pack(pady=5)

        conn = get_db_connection()
        if conn:
            try:
                cursor = conn.cursor()
                cursor.execute("""
                    SELECT pr.id_presensi, s.nama_siswa, pr.tanggal, pr.status
                    FROM presensi_pkl pr
                    JOIN penempatan_pkl pen ON pr.id_penempatan = pen.id_penempatan
                    JOIN siswa s ON pen.id_siswa = s.id_siswa
                    ORDER BY pr.id_presensi
                """)
                isi_treeview(self.tree_pres, cursor.fetchall())
            finally:
                conn.close()

        # --- TAB JURNAL ---
        form_jur = tk.Frame(tab_jurnal)
        form_jur.pack(pady=10)
        tk.Label(form_jur, text="Pilih Siswa:").grid(row=0, column=0)
        cb_jurnal = ttk.Combobox(form_jur, values=list_penempatan,
                                 width=40, state="readonly")
        cb_jurnal.grid(row=0, column=1, padx=5)
        tk.Label(form_jur, text="Tgl:").grid(row=0, column=2)
        e_tgl_j = tk.Entry(form_jur, width=12); e_tgl_j.grid(row=0, column=3)
        tk.Label(form_jur, text="Kegiatan:").grid(row=0, column=4)
        e_kgt = tk.Entry(form_jur, width=40); e_kgt.grid(row=0, column=5)

        def simpan_jurnal():
            if not cb_jurnal.get():
                messagebox.showwarning("Peringatan", "Pilih siswa terlebih dahulu!")
                return
            id_penempatan_asli = mapping_id[cb_jurnal.get()]
            conn = get_db_connection()
            if conn:
                try:
                    cursor = conn.cursor()
                    cursor.execute(
                        "INSERT INTO jurnal_pkl (id_penempatan, tanggal, kegiatan) "
                        "VALUES (%s, %s, %s)",
                        (id_penempatan_asli, e_tgl_j.get(), e_kgt.get()))
                    conn.commit()
                    messagebox.showinfo("Sukses", "Jurnal Dicatat")
                    self.menu_presensi()
                except Exception as e:
                    messagebox.showerror("Error", f"Terjadi kesalahan: {e}")
                finally:
                    conn.close()

        tk.Button(form_jur, text="Simpan Jurnal", command=simpan_jurnal,
                  bg="#27ae60", fg="white").grid(row=0, column=6, padx=10)

        self.tree_jur = buat_treeview(
            tab_jurnal,
            [("siswa", "Siswa", 180), ("tgl", "Tanggal", 100),
             ("kgt", "Kegiatan", 350)])
        self.tree_jur.pack(fill="both", expand=True, pady=10)

        tk.Button(tab_jurnal, text="Hapus Jurnal Terpilih",
                  bg="#e74c3c", fg="white",
                  command=lambda: self.hapus_data(
                      "jurnal_pkl", "id_jurnal", self.tree_jur, self.menu_presensi)
                  ).pack(pady=5)

        conn = get_db_connection()
        if conn:
            try:
                cursor = conn.cursor()
                cursor.execute("""
                    SELECT j.id_jurnal, s.nama_siswa, j.tanggal, j.kegiatan
                    FROM jurnal_pkl j
                    JOIN penempatan_pkl pen ON j.id_penempatan = pen.id_penempatan
                    JOIN siswa s ON pen.id_siswa = s.id_siswa
                    ORDER BY j.id_jurnal
                """)
                isi_treeview(self.tree_jur, cursor.fetchall())
            finally:
                conn.close()

    # ==========================================
    # PENILAIAN & LAPORAN (DROPDOWN)
    # ==========================================
    def menu_nilai(self):
        self.clear_frame()
        tk.Label(self.main_frame, text="PENILAIAN & LAPORAN PKL",
                 font=("Arial", 16, "bold"), bg="white").pack(anchor="w", pady=10)

        frame_ekspor = tk.Frame(self.main_frame, bg="white")
        frame_ekspor.pack(anchor="w", pady=5)
        tk.Button(frame_ekspor, text="Ekspor ke Excel", command=self.ekspor_excel,
                  bg="#27ae60", fg="white").pack(side="left", padx=5)
        tk.Button(frame_ekspor, text="Cetak Laporan PDF", command=self.ekspor_pdf,
                  bg="#c0392b", fg="white").pack(side="left", padx=5)

        form = tk.Frame(self.main_frame, bg="white")
        form.pack(anchor="w", pady=10)
        list_penempatan, mapping_id = self.get_data_penempatan()

        tk.Label(form, text="Pilih Siswa:", bg="white").grid(row=0, column=0)
        cb_nilai = ttk.Combobox(form, values=list_penempatan,
                                width=40, state="readonly")
        cb_nilai.grid(row=0, column=1, padx=5)
        tk.Label(form, text="Nilai Sikap:", bg="white").grid(row=0, column=2)
        ent_sikap = tk.Entry(form, width=5); ent_sikap.grid(row=0, column=3, padx=5)
        tk.Label(form, text="Nilai Kompetensi:", bg="white").grid(row=0, column=4)
        ent_komp = tk.Entry(form, width=5); ent_komp.grid(row=0, column=5, padx=5)

        def simpan():
            if not cb_nilai.get():
                messagebox.showwarning("Peringatan", "Pilih siswa terlebih dahulu!")
                return
            id_penempatan_asli = mapping_id[cb_nilai.get()]
            conn = get_db_connection()
            if conn:
                try:
                    cursor = conn.cursor()
                    cursor.execute(
                        "INSERT INTO nilai_pkl "
                        "(id_penempatan, nilai_sikap, nilai_kompetensi, catatan) "
                        "VALUES (%s, %s, %s, '-')",
                        (id_penempatan_asli, ent_sikap.get(), ent_komp.get()))
                    conn.commit()
                    messagebox.showinfo("Sukses", "Nilai Berhasil Disimpan")
                    self.menu_nilai()
                except Exception as e:
                    messagebox.showerror("Error", f"Terjadi kesalahan: {e}")
                finally:
                    conn.close()

        tk.Button(form, text="Simpan Nilai", command=simpan,
                  bg="#3498db", fg="white").grid(row=0, column=6, padx=10)

        tk.Button(self.main_frame, text="Hapus Nilai Terpilih",
                  bg="#e74c3c", fg="white",
                  command=lambda: self.hapus_data(
                      "nilai_pkl", "id_nilai", self.tree_nilai, self.menu_nilai)
                  ).pack(anchor="w", pady=5)

        self.tree_nilai = buat_treeview(
            self.main_frame,
            [("siswa", "Nama Siswa", 180), ("pt", "Perusahaan", 180),
             ("sikap", "Sikap", 80), ("komp", "Kompetensi", 100),
             ("rata", "Rata-rata", 90)])
        self.tree_nilai.pack(fill="both", expand=True, pady=10)

        conn = get_db_connection()
        if conn:
            try:
                cursor = conn.cursor()
                cursor.execute("""
                    SELECT n.id_nilai, s.nama_siswa, p.nama_perusahaan,
                           n.nilai_sikap, n.nilai_kompetensi,
                           ROUND((n.nilai_sikap + n.nilai_kompetensi)/2, 1) AS rata
                    FROM nilai_pkl n
                    JOIN penempatan_pkl pen ON n.id_penempatan = pen.id_penempatan
                    JOIN siswa s ON pen.id_siswa = s.id_siswa
                    JOIN perusahaan p ON pen.id_perusahaan = p.id_perusahaan
                    ORDER BY n.id_nilai
                """)
                isi_treeview(self.tree_nilai, cursor.fetchall())
            finally:
                conn.close()

    # ==========================================
    # MENU SISWA (HAK AKSES)
    # ==========================================
    def menu_nilai_siswa(self):
        self.clear_frame()
        tk.Label(self.main_frame,
                 text=f"HALO {self.username.upper()}, INI NILAI PKL ANDA",
                 font=("Arial", 14, "bold"), bg="white").pack(anchor="w", pady=20)
        tk.Label(self.main_frame,
                 text="(Fitur Hak Akses Siswa: Hanya bisa melihat nilai diri sendiri)",
                 fg="gray", bg="white").pack(anchor="w")


# ==========================================
# RUNNER
# ==========================================
def buka_aplikasi_utama(role, username):
    root_utama = tk.Tk()
    app = AplikasiPKL(root_utama, role, username)
    root_utama.mainloop()


if __name__ == "__main__":
    root_login = tk.Tk()
    app_login = LoginWindow(root_login)
    root_login.mainloop()

DB_CONFIG = {
    'host': 'localhost',
    'user': 'root',
    'password': 'PASSWORD_MYSQL_ANDA', # Ubah ini jika ada password
    'database': 'pkl_db2'
}

class LoginWindow:
    def __init__(self, root):
        self.root = root
        self.root.title("Login Sistem PKL")
        self.root.geometry("300x250")
        self.root.configure(bg="#ecf0f1")
        
        tk.Label(root, text="LOGIN APLIKASI PKL", font=("Arial", 14, "bold"), bg="#ecf0f1", fg="#2c3e50").pack(pady=20)
        
        tk.Label(root, text="Username", bg="#ecf0f1").pack()
        self.entry_user = tk.Entry(root)
        self.entry_user.pack(pady=5)
        
        tk.Label(root, text="Password", bg="#ecf0f1").pack()
        self.entry_pass = tk.Entry(root, show="*")
        self.entry_pass.pack(pady=5)
        
        # Tombol login kita simpan ke variabel agar bisa diubah teksnya
        self.btn_login = tk.Button(root, text="Login", command=self.proses_login, bg="#27ae60", fg="white", width=15)
        self.btn_login.pack(pady=15)

    def proses_login(self):
        user = self.entry_user.get()
        pw = self.entry_pass.get()
        
        # 1. Ubah teks tombol jadi loading
        self.btn_login.config(text="Menghubungkan...", state="disabled")
        self.root.update() # Paksa UI untuk update teks tombol

        try:
            # 2. Coba konek ke DB
            conn = get_db_connection()
            
            if conn:
                cursor = conn.cursor()
                cursor.execute("SELECT role FROM users WHERE username=%s AND password=%s", (user, pw))
                result = cursor.fetchone()
                
                if result:
                    role = result[0]
                    self.root.destroy()
                    buka_aplikasi_utama(role, user)
                else:
                    messagebox.showerror("Gagal", "Username atau Password SALAH!\nCek huruf besar/kecilnya.")
            else:
                messagebox.showerror("Koneksi Gagal", "Tidak bisa terhubung ke MySQL.\n\nPastikan XAMPP (MySQL) sudah berwarna HIJAU/Running!")
                
        except mysql.connector.Error as err:
            messagebox.showerror("Error Database", f"Error MySQL:\n{err}")
        except Exception as e:
            messagebox.showerror("Error Sistem", f"Terjadi kesalahan:\n{e}")
        finally:
            # 3. Kembalikan tombol ke normal
            self.btn_login.config(text="Login", state="normal")
            if 'conn' in locals() and conn.is_connected():
                conn.close()