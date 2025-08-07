from flask import Flask, render_template, request, redirect, url_for, session, flash
from flask_socketio import SocketIO, join_room, leave_room, emit
from werkzeug.security import generate_password_hash, check_password_hash
import sqlite3
import os
import re
from datetime import datetime
from functools import wraps

app = Flask(__name__)
app.secret_key = 'your_secret_key_here'
app.config['UPLOAD_FOLDER'] = 'static/images'
socketio = SocketIO(app)

# Регулярное выражение для проверки email
EMAIL_REGEX = re.compile(r'^[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+$')

# Декоратор для проверки админских прав
def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session or not session.get('is_admin'):
            flash('Требуются права администратора', 'error')
            return redirect(url_for('index'))
        return f(*args, **kwargs)
    return decorated_function

# Инициализация БД
def init_db():
    conn = sqlite3.connect('gamehub.db')
    c = conn.cursor()
    
    # Таблица пользователей
    c.execute('''CREATE TABLE IF NOT EXISTS users
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                 username TEXT UNIQUE NOT NULL,
                 email TEXT UNIQUE NOT NULL,
                 password TEXT NOT NULL,
                 is_admin BOOLEAN DEFAULT 0,
                 is_banned BOOLEAN DEFAULT 0,
                 register_date TEXT)''')
    
    # Таблица игр
    c.execute('''CREATE TABLE IF NOT EXISTS games
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                 title TEXT UNIQUE NOT NULL,
                 image TEXT,
                 description TEXT,
                 created_at TEXT)''')
    
    # Таблица сообщений
    c.execute('''CREATE TABLE IF NOT EXISTS messages
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                 user_id INTEGER NOT NULL,
                 game_id INTEGER,
                 message TEXT NOT NULL,
                 timestamp TEXT NOT NULL,
                 is_deleted BOOLEAN DEFAULT 0,
                 FOREIGN KEY(user_id) REFERENCES users(id),
                 FOREIGN KEY(game_id) REFERENCES games(id))''')
    
    # Добавляем администраторов, если их нет
    c.execute("SELECT COUNT(*) FROM users WHERE username IN ('admin1', 'admin2')")
    if c.fetchone()[0] < 2:
        admins = [
            ('admin1', 'admin1@example.com', generate_password_hash('admin1pass'), 1, 0, datetime.now().isoformat()),
            ('admin2', 'admin2@example.com', generate_password_hash('admin2pass'), 1, 0, datetime.now().isoformat())
        ]
        c.executemany("INSERT INTO users (username, email, password, is_admin, is_banned, register_date) VALUES (?, ?, ?, ?, ?, ?)", admins)
    
    # Добавляем тестовые игры, если их нет
    c.execute("SELECT COUNT(*) FROM games")
    if c.fetchone()[0] == 0:
        games = [
            ("Cyberpunk 2077", "cyberpunk.jpg", "Футуристическая RPG в открытом мире", datetime.now().isoformat()),
            ("The Witcher 3", "witcher.jpg", "Эпическая фэнтези-RPG", datetime.now().isoformat()),
            ("Dota 2", "dota2.jpg", "Компьютерная multiplayer-игра в жанре MOBA", datetime.now().isoformat()),
            ("Counter-Strike 2", "cs2.jpg", "Командный сетевой шутер", datetime.now().isoformat()),
            ("Minecraft", "minecraft.jpg", "Компьютерная инди-игра в жанре песочницы", datetime.now().isoformat()),
            ("Grand Theft Auto V", "gta5.jpg", "Компьютерная игра в жанре action-adventure", datetime.now().isoformat()),
            ("Fortnite", "fortnite.jpg", "Многопользовательская онлайн-игра", datetime.now().isoformat()),
            ("League of Legends", "lol.jpg", "Многопользовательская онлайн-игра в жанре MOBA", datetime.now().isoformat()),
            ("Valorant", "valorant.jpg", "Тактический шутер от первого лица", datetime.now().isoformat()),
            ("Apex Legends", "apex.jpg", "Многопользовательская королевская битва", datetime.now().isoformat()),
            ("Overwatch 2", "overwatch.jpg", "Многопользовательский шутер", datetime.now().isoformat()),
            ("Call of Duty: Warzone", "warzone.jpg", "Бесплатная королевская битва", datetime.now().isoformat())
        ]
        c.executemany("INSERT INTO games (title, image, description, created_at) VALUES (?, ?, ?, ?)", games)
    
    conn.commit()
    conn.close()

init_db()

# Маршруты
@app.route('/')
def index():
    conn = sqlite3.connect('gamehub.db')
    c = conn.cursor()
    
    # Получаем игры
    c.execute("SELECT id, title, image FROM games ORDER BY id DESC LIMIT 12")
    games = c.fetchall()
    
    # Получаем сообщения глобального чата
    c.execute('''SELECT m.id, u.username, m.message, m.timestamp 
                 FROM messages m JOIN users u ON m.user_id = u.id 
                 WHERE m.game_id IS NULL AND m.is_deleted = 0
                 ORDER BY m.timestamp DESC LIMIT 50''')
    messages = c.fetchall()
    
    # Проверяем права админа
    user_is_admin = False
    if 'user_id' in session:
        c.execute("SELECT is_admin FROM users WHERE id = ?", (session['user_id'],))
        admin_result = c.fetchone()
        user_is_admin = admin_result[0] if admin_result else False
        
        # Проверяем бан
        c.execute("SELECT is_banned FROM users WHERE id = ?", (session['user_id'],))
        ban_result = c.fetchone()
        if ban_result and ban_result[0]:
            session.clear()
            flash('Ваш аккаунт заблокирован', 'error')
            return redirect(url_for('login'))
    
    conn.close()
    
    return render_template('index.html', 
                         games=games,
                         messages=messages,
                         user_is_admin=user_is_admin)

@app.route('/game/<int:game_id>')
def game_page(game_id):
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    conn = sqlite3.connect('gamehub.db')
    c = conn.cursor()
    
    # Проверяем бан
    c.execute("SELECT is_banned FROM users WHERE id = ?", (session['user_id'],))
    ban_result = c.fetchone()
    if ban_result and ban_result[0]:
        session.clear()
        flash('Ваш аккаунт заблокирован', 'error')
        return redirect(url_for('login'))
    
    # Получаем данные игры
    c.execute('''SELECT id, title, image, description 
                 FROM games 
                 WHERE id = ?''', (game_id,))
    game = c.fetchone()
    
    if not game:
        flash('Игра не найдена', 'error')
        return redirect(url_for('index'))
    
    # Получаем сообщения чата игры
    c.execute('''SELECT m.id, u.username, m.message, m.timestamp 
                 FROM messages m JOIN users u ON m.user_id = u.id 
                 WHERE m.game_id = ? AND m.is_deleted = 0
                 ORDER BY m.timestamp DESC LIMIT 50''', (game_id,))
    messages = c.fetchall()
    
    # Проверяем права админа
    c.execute("SELECT is_admin FROM users WHERE id = ?", (session['user_id'],))
    admin_result = c.fetchone()
    user_is_admin = admin_result[0] if admin_result else False
    
    conn.close()
    
    return render_template('game_page.html', 
                         game=game,
                         messages=messages,
                         user_is_admin=user_is_admin)

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form.get('username')
        email = request.form.get('email')
        password = request.form.get('password')
        confirm_password = request.form.get('confirm_password')
        
        # Валидация данных
        errors = []
        
        if not username:
            errors.append('Имя пользователя обязательно')
        if not email:
            errors.append('Email обязателен')
        elif not EMAIL_REGEX.match(email):
            errors.append('Некорректный формат email')
        if not password:
            errors.append('Пароль обязателен')
        elif len(password) < 6:
            errors.append('Пароль должен содержать не менее 6 символов')
        elif password != confirm_password:
            errors.append('Пароли не совпадают')
        
        if errors:
            for error in errors:
                flash(error, 'error')
            return render_template('register.html')
        
        hashed_password = generate_password_hash(password)
        
        try:
            conn = sqlite3.connect('gamehub.db')
            c = conn.cursor()
            c.execute("INSERT INTO users (username, email, password, register_date) VALUES (?, ?, ?, ?)",
                     (username, email, hashed_password, datetime.now().isoformat()))
            conn.commit()
            conn.close()
            flash('Регистрация успешна! Теперь войдите в систему.', 'success')
            return redirect(url_for('login'))
        except sqlite3.IntegrityError as e:
            if 'username' in str(e):
                flash('Пользователь с таким именем уже существует', 'error')
            elif 'email' in str(e):
                flash('Пользователь с таким email уже существует', 'error')
            else:
                flash('Ошибка при регистрации', 'error')
            return render_template('register.html')
    
    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        
        conn = sqlite3.connect('gamehub.db')
        c = conn.cursor()
        c.execute("SELECT id, password, is_banned FROM users WHERE username = ?", (username,))
        user = c.fetchone()
        conn.close()
        
        if user:
            if user[2]:  # Проверка бана
                flash('Ваш аккаунт заблокирован', 'error')
                return redirect(url_for('login'))
            
            if check_password_hash(user[1], password):
                session['user_id'] = user[0]
                
                # Проверяем админские права
                conn = sqlite3.connect('gamehub.db')
                c = conn.cursor()
                c.execute("SELECT is_admin FROM users WHERE id = ?", (user[0],))
                is_admin = c.fetchone()[0]
                conn.close()
                
                session['is_admin'] = bool(is_admin)
                return redirect(url_for('index'))
        
        flash('Неверное имя пользователя или пароль', 'error')
        return redirect(url_for('login'))
    
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('index'))

@app.route('/admin')
@admin_required
def admin_panel():
    conn = sqlite3.connect('gamehub.db')
    c = conn.cursor()
    
    # Получаем список игр
    c.execute("SELECT id, title, image, description FROM games ORDER BY id DESC")
    games = c.fetchall()
    
    # Получаем список пользователей
    c.execute("SELECT id, username, email, is_banned FROM users ORDER BY id DESC")
    users = c.fetchall()
    
    conn.close()
    
    return render_template('admin_panel.html', games=games, users=users)

@app.route('/admin/ban_user/<int:user_id>')
@admin_required
def ban_user(user_id):
    conn = sqlite3.connect('gamehub.db')
    c = conn.cursor()
    
    # Получаем текущий статус бана
    c.execute("SELECT is_banned FROM users WHERE id = ?", (user_id,))
    is_banned = c.fetchone()[0]
    
    # Меняем статус
    c.execute("UPDATE users SET is_banned = ? WHERE id = ?", (not is_banned, user_id))
    conn.commit()
    
    # Если пользователь онлайн, разрываем соединение
    if not is_banned:  # Только если банят, а не разбанивают
        socketio.emit('force_logout', room=f'user_{user_id}')
    
    conn.close()
    
    flash(f'Пользователь {"забанен" if not is_banned else "разбанен"}', 'success')
    return redirect(url_for('admin_panel'))

@app.route('/admin/delete_game/<int:game_id>')
@admin_required
def delete_game(game_id):
    conn = sqlite3.connect('gamehub.db')
    c = conn.cursor()
    
    try:
        # Удаляем игру
        c.execute("DELETE FROM games WHERE id = ?", (game_id,))
        # Удаляем связанные сообщения
        c.execute("DELETE FROM messages WHERE game_id = ?", (game_id,))
        conn.commit()
        flash('Игра успешно удалена', 'success')
    except Exception as e:
        flash(f'Ошибка при удалении игры: {str(e)}', 'error')
    finally:
        conn.close()
    
    return redirect(url_for('admin_panel'))

@app.route('/admin/add_game', methods=['GET', 'POST'])
@admin_required
def add_game():
    if request.method == 'POST':
        title = request.form.get('title')
        description = request.form.get('description')
        image = request.files.get('image')
        
        if not title:
            flash('Название игры обязательно', 'error')
            return redirect(url_for('add_game'))
        
        conn = sqlite3.connect('gamehub.db')
        c = conn.cursor()
        
        # Обработка изображения
        filename = 'default.jpg'
        if image and image.filename != '':
            filename = f"game_{datetime.now().strftime('%Y%m%d%H%M%S')}_{image.filename}"
            image.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))
        
        try:
            c.execute("INSERT INTO games (title, image, description, created_at) VALUES (?, ?, ?, ?)",
                     (title, filename, description, datetime.now().isoformat()))
            conn.commit()
            flash('Игра успешно добавлена', 'success')
            return redirect(url_for('admin_panel'))
        except sqlite3.IntegrityError:
            flash('Игра с таким названием уже существует', 'error')
        finally:
            conn.close()
    
    return render_template('add_game.html')

@app.route('/admin/edit_game/<int:game_id>', methods=['GET', 'POST'])
@admin_required
def edit_game(game_id):
    conn = sqlite3.connect('gamehub.db')
    c = conn.cursor()
    
    if request.method == 'POST':
        title = request.form.get('title')
        description = request.form.get('description')
        
        # Обработка загрузки изображения
        filename = None
        if 'image' in request.files:
            image_file = request.files['image']
            if image_file.filename != '':
                filename = f"game_{game_id}_{datetime.now().strftime('%Y%m%d%H%M%S')}.jpg"
                image_file.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))
        
        # Обновляем данные игры
        if filename:
            c.execute("UPDATE games SET title = ?, description = ?, image = ? WHERE id = ?", 
                     (title, description, filename, game_id))
        else:
            c.execute("UPDATE games SET title = ?, description = ? WHERE id = ?", 
                     (title, description, game_id))
        
        conn.commit()
        conn.close()
        
        flash('Игра успешно обновлена', 'success')
        return redirect(url_for('admin_panel'))
    
    # Получаем данные игры для редактирования
    c.execute("SELECT id, title, image, description FROM games WHERE id = ?", (game_id,))
    game = c.fetchone()
    conn.close()
    
    if not game:
        flash('Игра не найдена', 'error')
        return redirect(url_for('admin_panel'))
    
    return render_template('edit_game.html', game=game)

# Маршрут для удаления сообщений
@app.route('/admin/delete_message/<int:message_id>', methods=['POST'])
@admin_required
def delete_message(message_id):
    conn = sqlite3.connect('gamehub.db')
    c = conn.cursor()
    
    try:
        # Получаем информацию о сообщении
        c.execute("SELECT game_id FROM messages WHERE id = ?", (message_id,))
        message = c.fetchone()
        
        if not message:
            flash('Сообщение не найдено', 'error')
            return redirect(url_for('admin_panel'))
        
        # Помечаем сообщение как удаленное
        c.execute("UPDATE messages SET is_deleted = 1 WHERE id = ?", (message_id,))
        conn.commit()
        
        flash('Сообщение успешно удалено', 'success')
        
        # Перенаправляем в зависимости от типа сообщения
        game_id = message[0]
        if game_id:
            return redirect(url_for('game_page', game_id=game_id))
        else:
            return redirect(url_for('index'))
            
    except Exception as e:
        flash(f'Ошибка при удалении сообщения: {str(e)}', 'error')
        return redirect(url_for('admin_panel'))
    finally:
        conn.close()

# WebSocket обработчики
@socketio.on('connect')
def handle_connect():
    if 'user_id' in session:
        join_room(f'user_{session["user_id"]}')

@socketio.on('send_global_message')
def handle_global_message(data):
    if 'user_id' not in session:
        return
    
    message = data['message'].strip()
    if not message:
        return
    
    conn = sqlite3.connect('gamehub.db')
    c = conn.cursor()
    
    # Проверяем бан
    c.execute("SELECT is_banned FROM users WHERE id = ?", (session['user_id'],))
    if c.fetchone()[0]:
        disconnect()
        return
    
    # Сохраняем сообщение
    timestamp = datetime.now().isoformat()
    c.execute("INSERT INTO messages (user_id, game_id, message, timestamp) VALUES (?, NULL, ?, ?)",
             (session['user_id'], message, timestamp))
    conn.commit()
    message_id = c.lastrowid
    
    # Получаем имя пользователя
    c.execute("SELECT username FROM users WHERE id = ?", (session['user_id'],))
    username = c.fetchone()[0]
    conn.close()
    
    # Отправляем сообщение всем
    emit('new_global_message', {
        'id': message_id,
        'username': username,
        'message': message,
        'timestamp': datetime.now().strftime('%H:%M')
    }, broadcast=True)

@socketio.on('send_game_message')
def handle_game_message(data):
    if 'user_id' not in session:
        return
    
    game_id = int(data['game_id'])
    message = data['message'].strip()
    if not message:
        return
    
    conn = sqlite3.connect('gamehub.db')
    c = conn.cursor()
    
    # Проверяем бан
    c.execute("SELECT is_banned FROM users WHERE id = ?", (session['user_id'],))
    if c.fetchone()[0]:
        disconnect()
        return
    
    # Сохраняем сообщение
    timestamp = datetime.now().isoformat()
    c.execute("INSERT INTO messages (user_id, game_id, message, timestamp) VALUES (?, ?, ?, ?)",
             (session['user_id'], game_id, message, timestamp))
    conn.commit()
    message_id = c.lastrowid
    
    # Получаем имя пользователя
    c.execute("SELECT username FROM users WHERE id = ?", (session['user_id'],))
    username = c.fetchone()[0]
    conn.close()
    
    # Отправляем сообщение в комнату игры
    emit('new_game_message', {
        'id': message_id,
        'username': username,
        'message': message,
        'timestamp': datetime.now().strftime('%H:%M')
    }, room=f'game_{game_id}')

@socketio.on('join_game_room')
def handle_join_game_room(data):
    if 'user_id' not in session:
        return
    game_id = int(data['game_id'])
    join_room(f'game_{game_id}')

@socketio.on('force_logout')
def handle_force_logout():
    if 'user_id' in session:
        session.clear()
        disconnect()

if __name__ == '__main__':
    os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
    socketio.run(app, debug=True)