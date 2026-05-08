// ==================== 全局工具函数 ====================

function $(sel) { return document.querySelector(sel); }
function $$(sel) { return document.querySelectorAll(sel); }

function showToast(msg, type='success') {
    let container = $('.toast-container');
    if (!container) {
        container = document.createElement('div');
        container.className = 'toast-container';
        document.body.appendChild(container);
    }
    const el = document.createElement('div');
    el.className = `toast ${type}`;
    el.textContent = msg;
    container.appendChild(el);
    setTimeout(() => el.remove(), 3000);
}

function formatDate(iso) {
    if (!iso) return '-';
    const d = new Date(iso);
    return d.toLocaleString('zh-CN', { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' });
}

function escapeHtml(str) {
    if (!str) return '';
    return str.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
}

function simpleMarkdown(text) {
    if (!text) return '';
    let html = escapeHtml(text);
    // 粗体
    html = html.replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>');
    // 代码块
    html = html.replace(/```([\s\S]*?)```/g, '<pre><code>$1</code></pre>');
    // 行内代码
    html = html.replace(/`(.+?)`/g, '<code>$1</code>');
    // 换行
    html = html.replace(/\n/g, '<br>');
    return html;
}

// ==================== API 封装 ====================

async function apiGet(url) {
    const r = await fetch(url);
    return r.json();
}

async function apiPost(url, data, method='POST') {
    const r = await fetch(url, {
        method: method,
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(data)
    });
    return r.json();
}

async function apiDelete(url) {
    const r = await fetch(url, { method: 'DELETE' });
    return r.json();
}

// ==================== 当前页面高亮导航 ====================
async function logout() {
    await apiPost('/api/logout', {});
    location.href = '/login';
}

document.addEventListener('DOMContentLoaded', () => {
    const path = location.pathname;
    $$('.nav-item').forEach(el => {
        const href = el.getAttribute('href');
        if (href === path || (path === '/' && href === '/')) {
            el.classList.add('active');
        } else {
            el.classList.remove('active');
        }
    });
});
