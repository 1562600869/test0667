#!/usr/bin/env python3
import json
import sqlite3
import os
import urllib.parse
from http.server import HTTPServer, BaseHTTPRequestHandler
from datetime import datetime, date

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'library.db')
STATIC_DIR = os.path.dirname(os.path.abspath(__file__))

STATUS_OPTIONS = ['可借阅', '已借出', '不借了']
CONDITION_OPTIONS = ['全新', '良好', '一般']
REQUEST_STATUS_OPTIONS = ['待确认', '已同意', '已拒绝']


def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()

    c.execute('''
        CREATE TABLE IF NOT EXISTS books (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            author TEXT NOT NULL,
            isbn TEXT,
            owner_name TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT '可借阅',
            condition TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            CHECK (status IN ('可借阅', '已借出', '不借了')),
            CHECK (condition IN ('全新', '良好', '一般'))
        )
    ''')

    c.execute('''
        CREATE TABLE IF NOT EXISTS borrow_requests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            book_id INTEGER NOT NULL,
            applicant_name TEXT NOT NULL,
            contact TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT '待确认',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (book_id) REFERENCES books(id),
            CHECK (status IN ('待确认', '已同意', '已拒绝'))
        )
    ''')

    c.execute('''
        CREATE TABLE IF NOT EXISTS borrow_records (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            book_id INTEGER NOT NULL,
            borrower_name TEXT NOT NULL,
            contact TEXT NOT NULL,
            borrow_date TEXT NOT NULL,
            expected_return_date TEXT NOT NULL,
            actual_return_date TEXT,
            is_returned INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (book_id) REFERENCES books(id)
        )
    ''')

    conn.commit()
    conn.close()


def dict_factory(cursor, row):
    d = {}
    for idx, col in enumerate(cursor.description):
        d[col[0]] = row[idx]
    return d


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = dict_factory
    return conn


class Handler(BaseHTTPRequestHandler):
    def send_json(self, data, status=200):
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Access-Control-Allow-Origin', '*')
        self.end_headers()
        self.wfile.write(json.dumps(data, ensure_ascii=False).encode('utf-8'))

    def send_error_json(self, message, status=400):
        self.send_json({'error': message}, status)

    def read_body(self):
        content_length = int(self.headers.get('Content-Length', 0))
        if content_length == 0:
            return {}
        body = self.rfile.read(content_length)
        return json.loads(body.decode('utf-8'))

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path

        if path == '/' or path == '/index.html':
            self.serve_static('/index.html')
        elif path.startswith('/static/') or path in ('/app.js', '/style.css'):
            self.serve_static(path)
        elif path == '/api/books':
            self.list_books()
        elif path == '/api/borrow-requests':
            self.list_borrow_requests()
        elif path == '/api/borrow-records':
            self.list_borrow_records()
        elif path == '/api/statistics/top-borrowed':
            self.get_top_borrowed()
        elif path == '/api/statistics/overdue':
            self.get_overdue()
        else:
            self.send_error_json('Not Found', 404)

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path

        if path == '/api/books':
            self.add_book()
        elif path == '/api/borrow-requests':
            self.add_borrow_request()
        else:
            self.send_error_json('Not Found', 404)

    def do_PUT(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path

        if path.startswith('/api/books/'):
            book_id = path.split('/')[-1]
            self.update_book(book_id)
        elif path.startswith('/api/borrow-requests/') and path.endswith('/approve'):
            request_id = path.split('/')[-2]
            self.approve_request(request_id)
        elif path.startswith('/api/borrow-requests/') and path.endswith('/reject'):
            request_id = path.split('/')[-2]
            self.reject_request(request_id)
        elif path.startswith('/api/borrow-records/') and path.endswith('/return'):
            record_id = path.split('/')[-2]
            self.return_book(record_id)
        else:
            self.send_error_json('Not Found', 404)

    def do_OPTIONS(self):
        self.send_response(200)
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, PUT, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')
        self.end_headers()

    def serve_static(self, path):
        if path == '/':
            path = '/index.html'
        file_path = os.path.join(STATIC_DIR, path.lstrip('/'))
        if not os.path.exists(file_path) or not os.path.isfile(file_path):
            self.send_error_json('Not Found', 404)
            return

        ext = os.path.splitext(file_path)[1]
        content_types = {
            '.html': 'text/html; charset=utf-8',
            '.js': 'application/javascript; charset=utf-8',
            '.css': 'text/css; charset=utf-8',
            '.json': 'application/json; charset=utf-8',
        }

        with open(file_path, 'rb') as f:
            content = f.read()

        self.send_response(200)
        self.send_header('Content-Type', content_types.get(ext, 'application/octet-stream'))
        self.end_headers()
        self.wfile.write(content)

    def list_books(self):
        conn = get_db()
        c = conn.cursor()
        c.execute('SELECT * FROM books ORDER BY created_at DESC')
        books = c.fetchall()
        conn.close()
        self.send_json(books)

    def add_book(self):
        data = self.read_body()
        required = ['title', 'author', 'owner_name', 'condition']
        for field in required:
            if not data.get(field, '').strip():
                return self.send_error_json(f'缺少必填字段: {field}')

        condition = data.get('condition', '')
        if condition not in CONDITION_OPTIONS:
            return self.send_error_json(f'书况必须是: {", ".join(CONDITION_OPTIONS)}')

        status = data.get('status', '可借阅')
        if status not in STATUS_OPTIONS:
            return self.send_error_json(f'状态必须是: {", ".join(STATUS_OPTIONS)}')

        conn = get_db()
        c = conn.cursor()
        c.execute('''
            INSERT INTO books (title, author, isbn, owner_name, status, condition)
            VALUES (?, ?, ?, ?, ?, ?)
        ''', (
            data['title'].strip(),
            data['author'].strip(),
            data.get('isbn', '').strip(),
            data['owner_name'].strip(),
            status,
            condition
        ))
        book_id = c.lastrowid
        conn.commit()
        conn.close()

        conn = get_db()
        c = conn.cursor()
        c.execute('SELECT * FROM books WHERE id = ?', (book_id,))
        book = c.fetchone()
        conn.close()
        self.send_json(book, 201)

    def update_book(self, book_id):
        data = self.read_body()

        conn = get_db()
        c = conn.cursor()
        c.execute('SELECT * FROM books WHERE id = ?', (book_id,))
        book = c.fetchone()
        if not book:
            conn.close()
            return self.send_error_json('书籍不存在', 404)

        condition = data.get('condition', book['condition'])
        if not condition or condition not in CONDITION_OPTIONS:
            conn.close()
            return self.send_error_json(f'书况必须是: {", ".join(CONDITION_OPTIONS)}')

        status = data.get('status', book['status'])
        if not status or status not in STATUS_OPTIONS:
            conn.close()
            return self.send_error_json(f'状态必须是: {", ".join(STATUS_OPTIONS)}')

        title = data.get('title', book['title'])
        author = data.get('author', book['author'])
        isbn = data.get('isbn', book['isbn'])
        owner_name = data.get('owner_name', book['owner_name'])

        c.execute('''
            UPDATE books SET title=?, author=?, isbn=?, owner_name=?, status=?, condition=?
            WHERE id=?
        ''', (title, author, isbn, owner_name, status, condition, book_id))
        conn.commit()

        c.execute('SELECT * FROM books WHERE id = ?', (book_id,))
        updated = c.fetchone()
        conn.close()
        self.send_json(updated)

    def list_borrow_requests(self):
        conn = get_db()
        c = conn.cursor()
        c.execute('''
            SELECT br.*, b.title as book_title, b.author as book_author, b.owner_name as book_owner
            FROM borrow_requests br
            JOIN books b ON br.book_id = b.id
            ORDER BY br.created_at DESC
        ''')
        requests = c.fetchall()
        conn.close()
        self.send_json(requests)

    def add_borrow_request(self):
        data = self.read_body()
        required = ['book_id', 'applicant_name', 'contact']
        for field in required:
            if not data.get(field):
                return self.send_error_json(f'缺少必填字段: {field}')

        conn = get_db()
        c = conn.cursor()
        c.execute('SELECT * FROM books WHERE id = ?', (data['book_id'],))
        book = c.fetchone()
        if not book:
            conn.close()
            return self.send_error_json('书籍不存在', 404)
        if book['status'] != '可借阅':
            conn.close()
            return self.send_error_json('该书当前不可借阅')

        c.execute('''
            INSERT INTO borrow_requests (book_id, applicant_name, contact)
            VALUES (?, ?, ?)
        ''', (data['book_id'], data['applicant_name'], data['contact']))
        request_id = c.lastrowid
        conn.commit()

        c.execute('''
            SELECT br.*, b.title as book_title, b.author as book_author, b.owner_name as book_owner
            FROM borrow_requests br
            JOIN books b ON br.book_id = b.id
            WHERE br.id = ?
        ''', (request_id,))
        request = c.fetchone()
        conn.close()
        self.send_json(request, 201)

    def approve_request(self, request_id):
        data = self.read_body()
        if not data.get('expected_return_date'):
            return self.send_error_json('缺少预计归还日期')

        conn = get_db()
        c = conn.cursor()
        c.execute('SELECT * FROM borrow_requests WHERE id = ?', (request_id,))
        request = c.fetchone()
        if not request:
            conn.close()
            return self.send_error_json('申请不存在', 404)
        if request['status'] != '待确认':
            conn.close()
            return self.send_error_json('该申请已处理')

        borrow_date = data.get('borrow_date', date.today().isoformat())
        expected_return_date = data['expected_return_date']

        try:
            c.execute('BEGIN')
            c.execute('''
                INSERT INTO borrow_records (book_id, borrower_name, contact, borrow_date, expected_return_date)
                VALUES (?, ?, ?, ?, ?)
            ''', (
                request['book_id'],
                request['applicant_name'],
                request['contact'],
                borrow_date,
                expected_return_date
            ))
            c.execute("UPDATE borrow_requests SET status='已同意' WHERE id=?", (request_id,))
            c.execute("UPDATE books SET status='已借出' WHERE id=?", (request['book_id'],))
            conn.commit()
        except Exception as e:
            conn.rollback()
            conn.close()
            return self.send_error_json(f'确认借出失败: {str(e)}')
        conn.close()
        self.send_json({'message': '已确认借出'})

    def reject_request(self, request_id):
        conn = get_db()
        c = conn.cursor()
        c.execute('SELECT * FROM borrow_requests WHERE id = ?', (request_id,))
        request = c.fetchone()
        if not request:
            conn.close()
            return self.send_error_json('申请不存在', 404)
        if request['status'] != '待确认':
            conn.close()
            return self.send_error_json('该申请已处理')

        c.execute("UPDATE borrow_requests SET status='已拒绝' WHERE id=?", (request_id,))
        conn.commit()
        conn.close()
        self.send_json({'message': '已拒绝申请'})

    def list_borrow_records(self):
        conn = get_db()
        c = conn.cursor()
        c.execute('''
            SELECT br.*, b.title as book_title, b.author as book_author, b.owner_name as book_owner
            FROM borrow_records br
            JOIN books b ON br.book_id = b.id
            ORDER BY br.created_at DESC
        ''')
        records = c.fetchall()
        conn.close()

        today = date.today()
        for r in records:
            if not r['is_returned'] and r['expected_return_date']:
                expected = datetime.strptime(r['expected_return_date'], '%Y-%m-%d').date()
                r['is_overdue'] = expected < today
                r['days_overdue'] = (today - expected).days if expected < today else 0
            else:
                r['is_overdue'] = False
                r['days_overdue'] = 0

        self.send_json(records)

    def return_book(self, record_id):
        data = self.read_body()
        actual_return_date = data.get('actual_return_date', date.today().isoformat())

        conn = get_db()
        c = conn.cursor()
        c.execute('SELECT * FROM borrow_records WHERE id = ?', (record_id,))
        record = c.fetchone()
        if not record:
            conn.close()
            return self.send_error_json('借阅记录不存在', 404)
        if record['is_returned']:
            conn.close()
            return self.send_error_json('该书已归还')

        c.execute('''
            UPDATE borrow_records
            SET actual_return_date=?, is_returned=1
            WHERE id=?
        ''', (actual_return_date, record_id))

        c.execute('''
            UPDATE books SET status='可借阅'
            WHERE id=? AND status='已借出'
        ''', (record['book_id'],))
        conn.commit()
        conn.close()
        self.send_json({'message': '归还登记成功'})

    def get_top_borrowed(self):
        conn = get_db()
        c = conn.cursor()
        c.execute('''
            SELECT b.id, b.title, b.author, b.owner_name, COUNT(br.id) as borrow_count
            FROM books b
            LEFT JOIN borrow_records br ON b.id = br.book_id
            GROUP BY b.id, b.title, b.author, b.owner_name
            ORDER BY borrow_count DESC, b.created_at DESC
            LIMIT 10
        ''')
        top = c.fetchall()
        conn.close()
        self.send_json(top)

    def get_overdue(self):
        conn = get_db()
        c = conn.cursor()
        c.execute('''
            SELECT br.*, b.title as book_title, b.author as book_author, b.owner_name as book_owner
            FROM borrow_records br
            JOIN books b ON br.book_id = b.id
            WHERE br.is_returned = 0
            ORDER BY br.expected_return_date ASC
        ''')
        records = c.fetchall()
        conn.close()

        today = date.today()
        for r in records:
            expected = datetime.strptime(r['expected_return_date'], '%Y-%m-%d').date()
            r['is_overdue'] = expected < today
            r['days_overdue'] = (today - expected).days if expected < today else 0

        self.send_json(records)

    def log_message(self, format, *args):
        pass


def main():
    init_db()
    server = HTTPServer(('127.0.0.1', 8080), Handler)
    print('书籍交换管理工具已启动')
    print('访问: http://localhost:8080')
    print('按 Ctrl+C 停止')
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print('\n已停止')
        server.server_close()


if __name__ == '__main__':
    main()
