
from flask import Flask, jsonify, request, send_from_directory, abort
import sqlite3, threading, time, os, uuid
DB = os.path.join(os.path.dirname(__file__), 'database.db')
app = Flask(__name__, static_folder='../frontend', static_url_path='')

def get_db_conn():
    conn = sqlite3.connect(DB, isolation_level=None, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db_conn(); cur = conn.cursor()
    cur.executescript('''
    CREATE TABLE IF NOT EXISTS products (
        id INTEGER PRIMARY KEY,
        name TEXT,
        price REAL,
        stock INTEGER,
        description TEXT,
        image TEXT
    );
    CREATE TABLE IF NOT EXISTS carts (
        session_id TEXT,
        product_id INTEGER,
        quantity INTEGER,
        PRIMARY KEY(session_id, product_id)
    );
    CREATE TABLE IF NOT EXISTS orders (
        id TEXT PRIMARY KEY,
        session_id TEXT,
        status TEXT,
        total REAL
    );
    CREATE TABLE IF NOT EXISTS order_items (
        order_id TEXT,
        product_id INTEGER,
        quantity INTEGER
    );
    ''')
    conn.commit(); conn.close()

def seed_products():
    conn = get_db_conn(); cur = conn.cursor()
    cur.execute('SELECT COUNT(*) as c FROM products')
    if cur.fetchone()[0] == 0:
        products = [
            (1, 'White T-Shirt', 15.99, 10, 'Comfortable cotton t-shirt', '/images/product_1.webp'),
            (2, 'Blue Jeans', 45.50, 5, 'Classic blue denim', '/images/product_2.webp'),
            (3, 'Leather Jacket', 120.00, 3, 'Stylish leather jacket', '/images/product_3.webp'),
            (4, 'Hoodie', 35.00, 8, 'Cozy hoodie', '/images/product_4.webp'),
            (5, 'Sneakers', 60.00, 6, 'Comfortable sneakers', '/images/product_5.webp'),
            (6, 'Summer Dress', 40.00, 4, 'Light summer dress', '/images/product_6.webp')
        ]
        cur.executemany('INSERT INTO products (id,name,price,stock,description,image) VALUES (?,?,?,?,?,?)', products)
        conn.commit()
    conn.close()

init_db()
seed_products()

@app.route('/')
def index():
    return send_from_directory(app.static_folder, 'index.html')

@app.route('/<path:path>')
def static_proxy(path):
    return send_from_directory(app.static_folder, path)

@app.route('/api/products')
def api_products():
    conn = get_db_conn(); cur = conn.cursor()
    cur.execute('SELECT id, name, price, stock, description, image FROM products')
    rows = [dict(r) for r in cur.fetchall()]
    conn.close(); return jsonify(rows)

@app.route('/api/cart/add', methods=['POST'])
def add_to_cart():
    data = request.get_json()
    product_id = int(data.get('product_id'))
    qty = int(data.get('quantity',1))
    session = data.get('session_id') or str(uuid.uuid4())
    conn = get_db_conn(); cur = conn.cursor()
    cur.execute('SELECT quantity FROM carts WHERE session_id=? AND product_id=?', (session, product_id))
    row = cur.fetchone()
    if row:
        newq = row['quantity'] + qty
        cur.execute('UPDATE carts SET quantity=? WHERE session_id=? AND product_id=?', (newq, session, product_id))
    else:
        cur.execute('INSERT INTO carts (session_id, product_id, quantity) VALUES (?,?,?)', (session, product_id, qty))
    conn.commit(); conn.close()
    return jsonify({'session_id': session})

@app.route('/api/cart/<session_id>')
def get_cart(session_id):
    conn = get_db_conn(); cur = conn.cursor()
    cur.execute('''SELECT c.product_id, c.quantity, p.name, p.price, p.image, p.stock 
                   FROM carts c JOIN products p ON c.product_id=p.id WHERE c.session_id=?''', (session_id,))
    items = [dict(r) for r in cur.fetchall()]
    conn.close(); return jsonify(items)

@app.route('/api/checkout', methods=['POST'])
def checkout():
    data = request.get_json()
    session = data.get('session_id')
    if not session:
        return abort(400, 'Missing session_id')
    conn = get_db_conn(); cur = conn.cursor()
    cur.execute('SELECT c.product_id, c.quantity, p.price, p.stock FROM carts c JOIN products p ON c.product_id=p.id WHERE c.session_id=?', (session,))
    items = [dict(r) for r in cur.fetchall()]
    if not items:
        conn.close(); return abort(400, 'Cart empty')
    total = sum(it['price']*it['quantity'] for it in items)
    try:
        cur.execute('BEGIN IMMEDIATE')
        for it in items:
            cur.execute('UPDATE products SET stock = stock - ? WHERE id=? AND stock >= ?', (it['quantity'], it['product_id'], it['quantity']))
            if cur.rowcount == 0:
                conn.rollback()
                conn.close()
                return abort(409, f"Insufficient stock for product {it['product_id']}")
        order_id = str(uuid.uuid4())
        cur.execute('INSERT INTO orders (id, session_id, status, total) VALUES (?,?,?,?)', (order_id, session, 'pending', total))
        for it in items:
            cur.execute('INSERT INTO order_items (order_id, product_id, quantity) VALUES (?,?,?)', (order_id, it['product_id'], it['quantity']))
        cur.execute('DELETE FROM carts WHERE session_id=?', (session,))
        conn.commit()
    finally:
        conn.close()
    # spawn background thread for payment (non-blocking)
    t = threading.Thread(target=process_payment, args=(order_id,), daemon=True)
    t.start()
    return jsonify({'order_id': order_id, 'status': 'processing'})

def process_payment(order_id):
    time.sleep(2.5)
    conn = get_db_conn(); cur = conn.cursor()
    success = int(order_id.replace('-','')[:2], 16) % 3 != 0
    if success:
        cur.execute('UPDATE orders SET status=? WHERE id=?', ('confirmed', order_id))
    else:
        cur.execute('SELECT product_id, quantity FROM order_items WHERE order_id=?', (order_id,))
        items = cur.fetchall()
        for it in items:
            cur.execute('UPDATE products SET stock = stock + ? WHERE id=?', (it[1], it[0]))
        cur.execute('UPDATE orders SET status=? WHERE id=?', ('failed', order_id))
    conn.commit(); conn.close()

@app.route('/api/order/<order_id>')
def get_order(order_id):
    conn = get_db_conn(); cur = conn.cursor()
    cur.execute('SELECT id, session_id, status, total FROM orders WHERE id=?', (order_id,))
    order = cur.fetchone()
    if not order:
        conn.close(); return abort(404, 'Order not found')
    cur.execute('SELECT product_id, quantity FROM order_items WHERE order_id=?', (order_id,))
    items = [dict(row) for row in cur.fetchall()]
    conn.close(); return jsonify({'order': dict(order), 'items': items})

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)
