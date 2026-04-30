/*
 * 系统通用 JavaScript
 * 目标：减少每个页面重复代码，让小白更容易看懂
 */

function showToast(message, type) {
    const toastType = type || 'success';
    const toastId = 'toast_' + Date.now();
    const colorClass = {
        success: 'text-bg-success',
        danger: 'text-bg-danger',
        warning: 'text-bg-warning',
        info: 'text-bg-info'
    }[toastType] || 'text-bg-success';

    const html = `
        <div id="${toastId}" class="toast align-items-center ${colorClass} border-0" role="alert">
            <div class="d-flex">
                <div class="toast-body">${message}</div>
                <button type="button" class="btn-close btn-close-white me-2 m-auto" data-bs-dismiss="toast"></button>
            </div>
        </div>
    `;

    $('#globalToastContainer').append(html);
    const toastEl = document.getElementById(toastId);
    const toast = new bootstrap.Toast(toastEl, { delay: 2500 });
    toast.show();

    toastEl.addEventListener('hidden.bs.toast', function () {
        $(this).remove();
    });
}

function apiGet(url, params, onSuccess) {
    $.get(url, params, function (res) {
        if (res.success) {
            if (onSuccess) onSuccess(res);
        } else {
            showToast(res.message || '操作失败', 'danger');
        }
    }).fail(function () {
        showToast('请求失败，请检查网络或后端服务状态', 'danger');
    });
}

function apiPost(url, data, onSuccess) {
    $.post(url, data, function (res) {
        if (res.success) {
            showToast(res.message || '操作成功', 'success');
            if (onSuccess) onSuccess(res);
        } else {
            showToast(res.message || '操作失败', 'danger');
        }
    }).fail(function () {
        showToast('请求失败，请检查网络或后端服务状态', 'danger');
    });
}

function fillSelect($select, rows, valueField, textField, placeholderText) {
    const placeholder = placeholderText || '请选择';
    let html = `<option value="">${placeholder}</option>`;
    (rows || []).forEach(function (row) {
        html += `<option value="${row[valueField]}">${row[textField]}</option>`;
    });
    $select.html(html);
}

function resetForm(formSelector) {
    const form = document.querySelector(formSelector);
    if (form) {
        form.reset();
    }
}
