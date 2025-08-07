from flask import Blueprint, render_template, request, redirect, url_for, flash
from . import db, admin_required

admin_bp = Blueprint('admin', __name__, url_prefix='/admin')

@admin_bp.route('/')
@admin_required
def admin_panel():
    conn = db.get_db()
    games = conn.execute('SELECT * FROM games').fetchall()
    users = conn.execute('SELECT id, username, is_banned FROM users').fetchall()
    return render_template('admin_panel.html', games=games, users=users)

@admin_bp.route('/edit_game/<int:game_id>', methods=['GET', 'POST'])
@admin_required
def edit_game(game_id):
    # Реализация редактирования игры
    pass

@admin_bp.route('/ban_user/<int:user_id>')
@admin_required
def ban_user(user_id):
    # Реализация бана пользователя
    pass