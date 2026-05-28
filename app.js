const API_BASE = 'http://localhost:8080/api';

let allBooks = [];
let allRequests = [];

function $(id) { return document.getElementById(id); }

function showToast(message, type = 'success') {
    const toast = $('toast');
    toast.textContent = message;
    toast.className = `toast ${type}`;
    toast.classList.remove('hidden');
    setTimeout(() => {
        toast.classList.add('hidden');
    }, 3000);
}

function showModal(content) {
    $('modalBody').innerHTML = content;
    $('modal').classList.remove('hidden');
}

function closeModal() {
    $('modal').classList.add('hidden');
}

function formatDate(dateStr) {
    if (!dateStr) return '-';
    return new Date(dateStr).toLocaleDateString('zh-CN');
}

function getTodayISO() {
    return new Date().toISOString().split('T')[0];
}

function getDefaultReturnDate() {
    const d = new Date();
    d.setDate(d.getDate() + 30);
    return d.toISOString().split('T')[0];
}

function getStatusBadge(status) {
    const colors = {
        '可借阅': 'status-available',
        '已借出': 'status-borrowed',
        '不借了': 'status-unavailable'
    };
    return `<span class="badge ${colors[status] || ''}">${status}</span>`;
}

function getConditionBadge(condition) {
    const colors = {
        '全新': 'condition-new',
        '良好': 'condition-good',
        '一般': 'condition-fair'
    };
    return `<span class="badge ${colors[condition] || ''}">${condition}</span>`;
}

async function apiRequest(url, method = 'GET', data = null) {
    const options = {
        method,
        headers: { 'Content-Type': 'application/json' }
    };
    if (data) options.body = JSON.stringify(data);
    const res = await fetch(API_BASE + url, options);
    const json = await res.json();
    if (!res.ok) throw new Error(json.error || '请求失败');
    return json;
}

async function loadBooks() {
    try {
        allBooks = await apiRequest('/books');
        renderBooks();
        renderBookSelect();
    } catch (e) {
        showToast(e.message, 'error');
    }
}

async function loadRequests() {
    try {
        allRequests = await apiRequest('/borrow-requests');
        renderRequests();
    } catch (e) {
        showToast(e.message, 'error');
    }
}

async function loadBorrowed() {
    try {
        const records = await apiRequest('/borrow-records');
        const unreturned = records.filter(r => !r.is_returned);
        renderBorrowed(unreturned);
    } catch (e) {
        showToast(e.message, 'error');
    }
}

async function loadRanking() {
    try {
        const ranking = await apiRequest('/statistics/top-borrowed');
        renderRanking(ranking);
    } catch (e) {
        showToast(e.message, 'error');
    }
}

function renderBooks() {
    const search = $('bookSearch').value.toLowerCase();
    const statusFilter = $('bookStatusFilter').value;

    const filtered = allBooks.filter(b => {
        const matchSearch = !search || 
            b.title.toLowerCase().includes(search) ||
            b.author.toLowerCase().includes(search) ||
            b.owner_name.toLowerCase().includes(search);
        const matchStatus = !statusFilter || b.status === statusFilter;
        return matchSearch && matchStatus;
    });

    if (filtered.length === 0) {
        $('booksList').innerHTML = '<p class="empty">暂无书籍</p>';
        return;
    }

    $('booksList').innerHTML = filtered.map(book => `
        <div class="book-card">
            <div class="book-header">
                <h3>${escapeHtml(book.title)}</h3>
                ${getStatusBadge(book.status)}
            </div>
            <div class="book-info">
                <p><span class="label">作者：</span>${escapeHtml(book.author)}</p>
                ${book.isbn ? `<p><span class="label">ISBN：</span>${escapeHtml(book.isbn)}</p>` : ''}
                <p><span class="label">所有者：</span>${escapeHtml(book.owner_name)}</p>
                <p><span class="label">书况：</span>${getConditionBadge(book.condition)}</p>
            </div>
            <div class="book-actions">
                ${book.status === '可借阅' ? `<button class="btn-small" onclick="openBorrowModal(${book.id})">申请借阅</button>` : ''}
                <button class="btn-small btn-secondary" onclick="openEditBookModal(${book.id})">编辑</button>
            </div>
        </div>
    `).join('');
}

function renderBookSelect() {
    const available = allBooks.filter(b => b.status === '可借阅');
    if (available.length === 0) {
        $('bookSelect').innerHTML = '<option value="">暂无可借阅书籍</option>';
        return;
    }
    $('bookSelect').innerHTML = '<option value="">请选择书籍</option>' +
        available.map(b => `<option value="${b.id}">${escapeHtml(b.title)} - ${escapeHtml(b.author)} (${escapeHtml(b.owner_name)})</option>`).join('');
}

function renderRequests() {
    if (allRequests.length === 0) {
        $('requestsList').innerHTML = '<p class="empty">暂无借阅申请</p>';
        return;
    }

    $('requestsList').innerHTML = allRequests.map(req => {
        let actions = '';
        if (req.status === '待确认') {
            actions = `
                <button class="btn-small" onclick="openApproveModal(${req.id})">确认借出</button>
                <button class="btn-small btn-danger" onclick="rejectRequest(${req.id})">拒绝</button>
            `;
        }
        const statusColor = req.status === '待确认' ? 'status-pending' : 
                           req.status === '已同意' ? 'status-available' : 'status-unavailable';
        return `
            <div class="request-card">
                <div class="request-header">
                    <div>
                        <strong>${escapeHtml(req.book_title)}</strong>
                        <span class="muted">by ${escapeHtml(req.book_author)}</span>
                    </div>
                    <span class="badge ${statusColor}">${req.status}</span>
                </div>
                <div class="request-info">
                    <p><span class="label">申请者：</span>${escapeHtml(req.applicant_name)}</p>
                    <p><span class="label">联系方式：</span>${escapeHtml(req.contact)}</p>
                    <p><span class="label">书主：</span>${escapeHtml(req.book_owner)}</p>
                    <p><span class="label">申请时间：</span>${formatDate(req.created_at)}</p>
                </div>
                ${actions ? `<div class="request-actions">${actions}</div>` : ''}
            </div>
        `;
    }).join('');
}

function renderBorrowed(records) {
    if (records.length === 0) {
        $('borrowedList').innerHTML = '<p class="empty">当前没有在外借阅的书籍</p>';
        return;
    }

    $('borrowedList').innerHTML = records.map(r => {
        const overdueClass = r.is_overdue ? 'overdue' : '';
        const overdueBadge = r.is_overdue ? 
            `<span class="badge badge-overdue">超期 ${r.days_overdue} 天</span>` : '';
        return `
            <div class="borrow-card ${overdueClass}">
                <div class="borrow-header">
                    <div>
                        <strong>${escapeHtml(r.book_title)}</strong>
                        <span class="muted">by ${escapeHtml(r.book_author)}</span>
                    </div>
                    ${overdueBadge}
                </div>
                <div class="borrow-info">
                    <p><span class="label">借阅人：</span>${escapeHtml(r.borrower_name)}</p>
                    <p><span class="label">联系方式：</span>${escapeHtml(r.contact)}</p>
                    <p><span class="label">书主：</span>${escapeHtml(r.book_owner)}</p>
                    <p><span class="label">借出日期：</span>${formatDate(r.borrow_date)}</p>
                    <p><span class="label">预计归还：</span>${formatDate(r.expected_return_date)}</p>
                </div>
                <div class="borrow-actions">
                    <button class="btn-small" onclick="returnBook(${r.id})">登记归还</button>
                </div>
            </div>
        `;
    }).join('');
}

function renderRanking(ranking) {
    if (ranking.length === 0 || ranking[0].borrow_count === 0) {
        $('rankingList').innerHTML = '<p class="empty">暂无借阅数据</p>';
        return;
    }

    const medals = ['🥇', '🥈', '🥉'];
    $('rankingList').innerHTML = ranking.map((r, i) => {
        if (r.borrow_count === 0) return '';
        const medal = medals[i] || `${i + 1}`;
        return `
            <div class="rank-item">
                <div class="rank-num">${medal}</div>
                <div class="rank-info">
                    <strong>${escapeHtml(r.title)}</strong>
                    <span class="muted">by ${escapeHtml(r.author)} · ${escapeHtml(r.owner_name)}</span>
                </div>
                <div class="rank-count">
                    <span class="count">${r.borrow_count}</span>
                    <span class="muted">次借阅</span>
                </div>
            </div>
        `;
    }).filter(x => x).join('');
}

function escapeHtml(str) {
    const div = document.createElement('div');
    div.textContent = str || '';
    return div.innerHTML;
}

function openBorrowModal(bookId) {
    const book = allBooks.find(b => b.id === bookId);
    if (!book) return;
    showModal(`
        <h3>申请借阅：${escapeHtml(book.title)}</h3>
        <form id="quickBorrowForm">
            <input type="hidden" name="book_id" value="${bookId}">
            <div class="form-group">
                <label>申请者姓名 *</label>
                <input type="text" name="applicant_name" required>
            </div>
            <div class="form-group">
                <label>联系方式 *</label>
                <input type="text" name="contact" placeholder="手机号/微信" required>
            </div>
            <div class="modal-actions">
                <button type="button" class="btn-secondary" onclick="closeModal()">取消</button>
                <button type="submit" class="btn-primary">提交申请</button>
            </div>
        </form>
    `);
    $('quickBorrowForm').onsubmit = async (e) => {
        e.preventDefault();
        const formData = new FormData(e.target);
        const data = Object.fromEntries(formData);
        try {
            await apiRequest('/borrow-requests', 'POST', data);
            showToast('申请已提交');
            closeModal();
            loadBooks();
            loadRequests();
        } catch (err) {
            showToast(err.message, 'error');
        }
    };
}

function openEditBookModal(bookId) {
    const book = allBooks.find(b => b.id === bookId);
    if (!book) return;
    showModal(`
        <h3>编辑书籍</h3>
        <form id="editBookForm">
            <div class="form-group">
                <label>书名 *</label>
                <input type="text" name="title" value="${escapeHtml(book.title)}" required>
            </div>
            <div class="form-group">
                <label>作者 *</label>
                <input type="text" name="author" value="${escapeHtml(book.author)}" required>
            </div>
            <div class="form-group">
                <label>ISBN</label>
                <input type="text" name="isbn" value="${escapeHtml(book.isbn || '')}">
            </div>
            <div class="form-group">
                <label>所有者姓名 *</label>
                <input type="text" name="owner_name" value="${escapeHtml(book.owner_name)}" required>
            </div>
            <div class="form-group">
                <label>状态</label>
                <select name="status">
                    <option value="可借阅" ${book.status === '可借阅' ? 'selected' : ''}>可借阅</option>
                    <option value="已借出" ${book.status === '已借出' ? 'selected' : ''}>已借出</option>
                    <option value="不借了" ${book.status === '不借了' ? 'selected' : ''}>不借了</option>
                </select>
            </div>
            <div class="form-group">
                <label>书况 *</label>
                <select name="condition" required>
                    <option value="全新" ${book.condition === '全新' ? 'selected' : ''}>全新</option>
                    <option value="良好" ${book.condition === '良好' ? 'selected' : ''}>良好</option>
                    <option value="一般" ${book.condition === '一般' ? 'selected' : ''}>一般</option>
                </select>
            </div>
            <div class="modal-actions">
                <button type="button" class="btn-secondary" onclick="closeModal()">取消</button>
                <button type="submit" class="btn-primary">保存</button>
            </div>
        </form>
    `);
    $('editBookForm').onsubmit = async (e) => {
        e.preventDefault();
        const formData = new FormData(e.target);
        const data = Object.fromEntries(formData);
        try {
            await apiRequest(`/books/${bookId}`, 'PUT', data);
            showToast('已保存');
            closeModal();
            loadBooks();
        } catch (err) {
            showToast(err.message, 'error');
        }
    };
}

function openApproveModal(requestId) {
    const req = allRequests.find(r => r.id === requestId);
    if (!req) return;
    showModal(`
        <h3>确认借出：${escapeHtml(req.book_title)}</h3>
        <p>借阅人：${escapeHtml(req.applicant_name)}</p>
        <form id="approveForm">
            <div class="form-group">
                <label>借出日期</label>
                <input type="date" name="borrow_date" value="${getTodayISO()}" required>
            </div>
            <div class="form-group">
                <label>预计归还日期 *</label>
                <input type="date" name="expected_return_date" value="${getDefaultReturnDate()}" required>
            </div>
            <div class="modal-actions">
                <button type="button" class="btn-secondary" onclick="closeModal()">取消</button>
                <button type="submit" class="btn-primary">确认借出</button>
            </div>
        </form>
    `);
    $('approveForm').onsubmit = async (e) => {
        e.preventDefault();
        const formData = new FormData(e.target);
        const data = Object.fromEntries(formData);
        try {
            await apiRequest(`/borrow-requests/${requestId}/approve`, 'PUT', data);
            showToast('已确认借出');
            closeModal();
            loadBooks();
            loadRequests();
            loadBorrowed();
        } catch (err) {
            showToast(err.message, 'error');
        }
    };
}

async function rejectRequest(requestId) {
    if (!confirm('确定要拒绝这个申请吗？')) return;
    try {
        await apiRequest(`/borrow-requests/${requestId}/reject`, 'PUT');
        showToast('已拒绝');
        loadRequests();
    } catch (err) {
        showToast(err.message, 'error');
    }
}

async function returnBook(recordId) {
    if (!confirm('确定要登记归还吗？')) return;
    try {
        await apiRequest(`/borrow-records/${recordId}/return`, 'PUT', {
            actual_return_date: getTodayISO()
        });
        showToast('归还登记成功');
        loadBooks();
        loadBorrowed();
    } catch (err) {
        showToast(err.message, 'error');
    }
}

function initTabs() {
    document.querySelectorAll('.tab-btn').forEach(btn => {
        btn.onclick = () => {
            const tab = btn.dataset.tab;
            document.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
            document.querySelectorAll('.tab-content').forEach(c => c.classList.remove('active'));
            btn.classList.add('active');
            $(tab).classList.add('active');
            
            if (tab === 'requests') loadRequests();
            if (tab === 'borrowed') loadBorrowed();
            if (tab === 'ranking') loadRanking();
        };
    });
}

function initForms() {
    $('addBookForm').onsubmit = async (e) => {
        e.preventDefault();
        const formData = new FormData(e.target);
        const data = Object.fromEntries(formData);
        try {
            await apiRequest('/books', 'POST', data);
            showToast('书籍登记成功');
            e.target.reset();
            loadBooks();
        } catch (err) {
            showToast(err.message, 'error');
        }
    };

    $('borrowRequestForm').onsubmit = async (e) => {
        e.preventDefault();
        const formData = new FormData(e.target);
        const data = Object.fromEntries(formData);
        try {
            await apiRequest('/borrow-requests', 'POST', data);
            showToast('申请已提交');
            e.target.reset();
            loadBooks();
            loadRequests();
        } catch (err) {
            showToast(err.message, 'error');
        }
    };

    $('bookSearch').oninput = renderBooks;
    $('bookStatusFilter').onchange = renderBooks;

    document.querySelector('.close').onclick = closeModal;
    $('modal').onclick = (e) => {
        if (e.target.id === 'modal') closeModal();
    };
}

document.addEventListener('DOMContentLoaded', () => {
    initTabs();
    initForms();
    loadBooks();
});
