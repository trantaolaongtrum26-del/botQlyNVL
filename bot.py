import logging
import sqlite3
import threading
import os
import datetime
import pandas as pd  # Thư viện xử lý Excel
from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, ContextTypes, MessageHandler, filters
from flask import Flask

# ==============================================================================
# CẤU HÌNH
# ==============================================================================
TOKEN = '8454048705:AAGgGqrqdmmntORx_KgHqYZb2Xk0XCGK3W8' 
MAT_KHAU_CHUNG = 'nvl123654789'
ADMIN_CHAT_ID = None 

# ==============================================================================
# WEB SERVER
# ==============================================================================
app_web = Flask(__name__)

@app_web.route('/')
def home():
    return "<h3>Bot NVL đang chạy (Mode: Excel Backup)</h3>"

def run_web_server():
    port = int(os.environ.get('PORT', 8080))
    app_web.run(host='0.0.0.0', port=port)

# ==============================================================================
# DATABASE
# ==============================================================================
logging.basicConfig(format='%(asctime)s - %(name)s - %(levelname)s - %(message)s', level=logging.INFO)

def init_db():
    conn = sqlite3.connect('nvl_manage.db', check_same_thread=False)
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS users (user_id INTEGER PRIMARY KEY, username TEXT)''')
    c.execute('''CREATE TABLE IF NOT EXISTS materials (id INTEGER PRIMARY KEY AUTOINCREMENT, content TEXT, type TEXT, date_added TEXT, status INTEGER DEFAULT 0, used_by INTEGER, used_date TEXT)''')
    conn.commit()
    conn.close()

def kiem_tra_dang_nhap(user_id):
    conn = sqlite3.connect('nvl_manage.db', check_same_thread=False)
    c = conn.cursor()
    c.execute("SELECT * FROM users WHERE user_id=?", (user_id,))
    result = c.fetchone()
    conn.close()
    return result is not None

# ==============================================================================
# HÀM TẠO FILE EXCEL (MỚI)
# ==============================================================================
def create_excel_file():
    try:
        conn = sqlite3.connect('nvl_manage.db')
        
        # 1. Lấy dữ liệu kho
        df_kho = pd.read_sql_query("SELECT * FROM materials", conn)
        # Đổi tên cột cho đẹp
        df_kho.columns = ['ID', 'Nội dung (Acc)', 'Loại', 'Ngày nhập', 'Trạng thái', 'ID Người dùng', 'Ngày dùng']
        # Thay thế số 0/1 thành chữ
        df_kho['Trạng thái'] = df_kho['Trạng thái'].replace({0: '✅ Chưa dùng', 1: '❌ Đã dùng'})
        
        # 2. Lấy dữ liệu user
        df_user = pd.read_sql_query("SELECT * FROM users", conn)
        df_user.columns = ['ID Telegram', 'Username']

        conn.close()

        # 3. Xuất ra file Excel
        filename = f"Backup_NVL_{datetime.datetime.now().strftime('%d%m_%H%M')}.xlsx"
        
        # Ghi nhiều sheet vào 1 file
        with pd.ExcelWriter(filename, engine='openpyxl') as writer:
            df_kho.to_excel(writer, sheet_name='Kho NVL', index=False)
            df_user.to_excel(writer, sheet_name='Thành viên', index=False)
            
        return filename
    except Exception as e:
        print(f"Lỗi tạo Excel: {e}")
        return None

# ==============================================================================
# CÁC CHỨC NĂNG BOT
# ==============================================================================

async def lenh_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = """
👋 **BOT QUẢN LÝ NVL (EXCEL VERSION)**

1️⃣ Login: `/login mật-khẩu`
2️⃣ Nhập: `/nhap-NộiDung-Loại-Ngày`
3️⃣ Dùng: `/sd-NộiDung`
4️⃣ Check: `/check`
5️⃣ Xóa: `/xoa-NộiDung`
6️⃣ **Tải Excel:** `/backup` (Hoặc đợi tự động mỗi 60p)
    """
    await update.message.reply_text(msg, parse_mode='Markdown')

async def lenh_login(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global ADMIN_CHAT_ID
    user_id = update.effective_user.id
    if not context.args or context.args[0] != MAT_KHAU_CHUNG:
        await update.message.reply_text("❌ Sai pass hoặc chưa nhập pass!")
        return

    ADMIN_CHAT_ID = update.effective_chat.id
    conn = sqlite3.connect('nvl_manage.db', check_same_thread=False)
    c = conn.cursor()
    c.execute("INSERT OR IGNORE INTO users (user_id, username) VALUES (?, ?)", (user_id, update.effective_user.username))
    conn.commit()
    conn.close()
    await update.message.reply_text("🔓 Login thành công! Bot sẽ gửi file Excel backup vào đây mỗi 60 phút.")

async def lenh_nhap(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not kiem_tra_dang_nhap(update.effective_user.id): return
    try:
        parts = update.message.text.split('-')
        if len(parts) < 4: raise Exception
        conn = sqlite3.connect('nvl_manage.db', check_same_thread=False)
        c = conn.cursor()
        c.execute("INSERT INTO materials (content, type, date_added, status) VALUES (?, ?, ?, 0)",
                  (parts[1].strip(), parts[2].strip(), parts[3].strip()))
        conn.commit()
        conn.close()
        await update.message.reply_text(f"✅ Đã thêm: {parts[1].strip()}")
    except: await update.message.reply_text("⚠️ Sai cú pháp: /nhap-acc-loai-ngay")

async def lenh_sd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not kiem_tra_dang_nhap(update.effective_user.id): return
    try:
        content = update.message.text.split('-')[1].strip()
        conn = sqlite3.connect('nvl_manage.db', check_same_thread=False)
        c = conn.cursor()
        c.execute("SELECT id FROM materials WHERE content=? AND status=0", (content,))
        row = c.fetchone()
        if row:
            now = datetime.datetime.now().strftime("%d/%m/%Y %H:%M")
            c.execute("UPDATE materials SET status=1, used_by=?, used_date=? WHERE id=?", (update.effective_user.id, now, row[0]))
            conn.commit()
            await update.message.reply_text(f"🚀 Đã lấy: {content}")
        else: await update.message.reply_text("❌ Không có hoặc đã dùng!")
        conn.close()
    except: pass

async def lenh_check(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not kiem_tra_dang_nhap(update.effective_user.id): return
    conn = sqlite3.connect('nvl_manage.db', check_same_thread=False)
    c = conn.cursor()
    c.execute("SELECT type, content FROM materials WHERE status=0 ORDER BY type")
    rows = c.fetchall()
    c.execute("SELECT COUNT(*) FROM materials WHERE status=1")
    da_dung = c.fetchone()[0]
    conn.close()
    
    msg = "📊 **KHO (Xem full thì tải Excel)**\n"
    current = ""
    for r in rows:
        if r[0] != current: msg += f"\n📂 {r[0]}:\n"; current = r[0]
        msg += f"`{r[1]}`\n"
    msg += f"\n🔴 Đã dùng: {da_dung}"
    try: await update.message.reply_text(msg, parse_mode='Markdown')
    except: await update.message.reply_text("⚠️ List dài quá, hãy gõ /backup để tải Excel!")

async def lenh_xoa(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not kiem_tra_dang_nhap(update.effective_user.id): return
    try:
        content = update.message.text.split('-')[1].strip()
        conn = sqlite3.connect('nvl_manage.db', check_same_thread=False)
        c = conn.cursor()
        c.execute("DELETE FROM materials WHERE content=?", (content,))
        conn.commit()
        conn.close()
        await update.message.reply_text("🗑️ Đã xóa!")
    except: pass

# --- BACKUP EXCEL ---

def create_backup_file():
    try:
        conn = sqlite3.connect('nvl_manage.db')
        
        # 1. Lấy dữ liệu kho
        df_kho = pd.read_sql_query("SELECT * FROM materials", conn)
        df_kho.columns = ['ID', 'Nội dung', 'Loại', 'Ngày nhập', 'Trạng thái', 'ID Người dùng', 'Ngày dùng']
        # Thay thế trạng thái 0/1 thành chữ cho dễ đọc
        df_kho['Trạng thái'] = df_kho['Trạng thái'].replace({0: 'Chưa dùng', 1: 'Đã dùng'})
        
        # 2. Lấy dữ liệu user
        df_user = pd.read_sql_query("SELECT * FROM users", conn)
        df_user.columns = ['ID Telegram', 'Username']
        
        conn.close()

        time_str = datetime.datetime.now().strftime('%d%m_%H%M')
        
        # --- ƯU TIÊN 1: XUẤT EXCEL (.xlsx) ---
        try:
            filename = f"Backup_NVL_{time_str}.xlsx"
            # engine='openpyxl' hỗ trợ tốt unicode
            with pd.ExcelWriter(filename, engine='openpyxl') as writer:
                df_kho.to_excel(writer, sheet_name='Kho NVL', index=False)
                df_user.to_excel(writer, sheet_name='Thành viên', index=False)
            return filename, "✅ File Excel chuẩn (Đã fix font)"
            
        except Exception as e_excel:
            # --- ƯU TIÊN 2: XUẤT CSV (.csv) NẾU EXCEL LỖI ---
            print(f"Lỗi Excel: {e_excel} -> Chuyển sang CSV")
            filename = f"Backup_NVL_{time_str}.csv"
            
            # QUAN TRỌNG: encoding='utf-8-sig' là chìa khóa để hiện tiếng Việt trên Excel
            df_kho.to_csv(filename, index=False, encoding='utf-8-sig') 
            
            return filename, f"⚠️ Lỗi thư viện Excel.\nĐã xuất file CSV (Đã fix font Tiếng Việt)."

    except Exception as e:
        return None, str(e)

# ==============================================================================
# SỬA LẠI CÁC LỆNH GỌI BACKUP
# ==============================================================================

async def lenh_backup(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not kiem_tra_dang_nhap(update.effective_user.id): return
    
    file_path, message = create_backup_file()
    
    if file_path:
        await context.bot.send_document(
            chat_id=update.effective_chat.id,
            document=open(file_path, 'rb'),
            caption=f"📂 **BACKUP DỮ LIỆU**\n{message}"
        )
        os.remove(file_path) # Xóa file sau khi gửi
    else:
        # In lỗi cụ thể ra để bạn biết đường sửa
        await update.message.reply_text(f"❌ Lỗi nghiêm trọng: {message}")

async def auto_backup_job(context: ContextTypes.DEFAULT_TYPE):
    global ADMIN_CHAT_ID
    if ADMIN_CHAT_ID:
        file_path, message = create_backup_file()
        if file_path:
            try:
                await context.bot.send_document(
                    chat_id=ADMIN_CHAT_ID,
                    document=open(file_path, 'rb'),
                    caption=f"⏰ **AUTO-BACKUP 60p**\n{message}"
                )
                os.remove(file_path)
            except Exception as e:
                print(f"Lỗi gửi backup: {e}")
# ==============================================================================
# MAIN
# ==============================================================================
if __name__ == '__main__':
    init_db()
    t = threading.Thread(target=run_web_server)
    t.start()
    
    app = ApplicationBuilder().token(TOKEN).build()
    
    app.add_handler(CommandHandler("start", lenh_start))
    app.add_handler(CommandHandler("login", lenh_login))
    app.add_handler(CommandHandler("check", lenh_check))
    app.add_handler(CommandHandler("backup", lenh_backup))
    
    app.add_handler(MessageHandler(filters.Regex(r'^/nhap'), lenh_nhap))
    app.add_handler(MessageHandler(filters.Regex(r'^/sd'), lenh_sd))
    app.add_handler(MessageHandler(filters.Regex(r'^/xoa'), lenh_xoa))
    
    if app.job_queue:
        app.job_queue.run_repeating(auto_backup_job, interval=3600, first=300)
    
    print("Bot Excel đang chạy...")
    app.run_polling()