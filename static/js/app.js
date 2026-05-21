/**
 * Serre Tomate Intelligente — Dashboard JavaScript
 * Handles navigation, real-time data polling, API calls, and UI updates.
 */

// ============================================================
// NAVIGATION
// ============================================================

document.querySelectorAll('[data-panel]').forEach(item => {
    item.addEventListener('click', e => {
        e.preventDefault();
        switchPanel(item.getAttribute('data-panel'));
    });
});

function switchPanel(panelId) {
    // Hide all panels
    document.querySelectorAll('.section-panel').forEach(p => p.classList.remove('active'));
    document.querySelectorAll('.nav-item').forEach(n => n.classList.remove('active'));

    // Show target panel
    const panel = document.getElementById('panel-' + panelId);
    if (panel) panel.classList.add('active');

    // Highlight nav
    const navItem = document.querySelector(`.nav-item[data-panel="${panelId}"]`);
    if (navItem) navItem.classList.add('active');

    // Update header title
    const titles = {
        overview: 'Vue d\'ensemble',
        detections: 'Detections IA',
        alerts: 'Alertes',
        fertigations: 'Fertigation Calcium',
        sensors: 'Historique Capteurs',
        controls: 'Commandes'
    };
    document.getElementById('panelTitle').textContent = titles[panelId] || panelId;

    // Load data for the panel
    if (panelId === 'detections') loadDetections('all');
    if (panelId === 'alerts') loadAlerts();
    if (panelId === 'fertigations') loadFertigations();
    if (panelId === 'sensors') loadSensorHistory();
    if (panelId === 'controls') loadSafetyStatus();
}

// ============================================================
// TIME DISPLAY
// ============================================================

function updateTime() {
    const now = new Date();
    const opts = { hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: false };
    const date = now.toLocaleDateString('fr-FR', { day: '2-digit', month: 'short', year: 'numeric' });
    document.getElementById('headerTime').textContent = date + '  ' + now.toLocaleTimeString('fr-FR', opts);
}
setInterval(updateTime, 1000);
updateTime();

// ============================================================
// API HELPERS
// ============================================================

async function api(url, options = {}) {
    try {
        const resp = await fetch(url, {
            headers: { 'Content-Type': 'application/json' },
            ...options
        });
        return await resp.json();
    } catch (e) {
        console.error('API error:', url, e);
        return null;
    }
}

function formatDate(isoStr) {
    if (!isoStr) return '--';
    const d = new Date(isoStr);
    if (isNaN(d.getTime())) return isoStr;
    return d.toLocaleDateString('fr-FR', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' });
}

function formatTime(isoStr) {
    if (!isoStr) return '--';
    const d = new Date(isoStr);
    if (isNaN(d.getTime())) return isoStr;
    return d.toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' });
}

function confidenceBadge(val) {
    const pct = (val * 100).toFixed(1);
    if (val >= 0.85) return `<span class="badge badge-green">${pct}%</span>`;
    if (val >= 0.70) return `<span class="badge badge-orange">${pct}%</span>`;
    return `<span class="badge badge-red">${pct}%</span>`;
}

function typeBadge(type) {
    if (type === 'ber') return '<span class="badge badge-red">BER</span>';
    return '<span class="badge badge-cyan">Feuille</span>';
}

function statusBadge(statut) {
    const map = {
        termine: ['badge-green', 'Termine'],
        en_cours: ['badge-blue', 'En cours'],
        echoue: ['badge-red', 'Echoue'],
        bloque: ['badge-orange', 'Bloque']
    };
    const [cls, label] = map[statut] || ['badge-blue', statut];
    return `<span class="badge ${cls}">${label}</span>`;
}

function triggerBadge(trigger) {
    if (trigger === 'auto_ber') return '<span class="badge badge-red">Auto BER</span>';
    return '<span class="badge badge-blue">Manuel</span>';
}

// ============================================================
// LIVE DATA POLLING (overview metrics)
// ============================================================

async function refreshLiveData() {
    const data = await api('/api/sensors/live');
    const stats = await api('/api/stats');
    const status = await api('/api/status');

    if (data) {
        updateMetric('valTemp', 'statusTemp', data.temperature, '\u00B0C', 10, 35, 40);
        updateMetric('valHumAir', 'statusHumAir', data.humidite_air, '%', 30, 80, 90);
        updateMetric('valHumSol', 'statusHumSol', data.humidite_sol, '%', 20, 70, 80);
        updateReservoir(data.niveau_reservoir);

        // Sidebar status
        setStatus('dotMqtt', 'statusMqtt', data.mqtt_connected ? 'online' : 'offline', data.mqtt_connected ? 'Connecte' : 'Deconnecte');
        setStatus('dotEsp', 'statusEsp', data.esp32_connected ? 'online' : 'offline', data.esp32_connected ? 'Connecte' : 'Hors ligne');
    }

    if (stats) {
        setText('valDetections', stats.total_detections != null ? stats.total_detections : '--');
        setText('valFertig24', stats.fertigations_24h != null ? stats.fertigations_24h : '--');
        const detSub = `${stats.total_ber || 0} BER / ${stats.total_maladies || 0} maladies`;
        setTextAndClass('statusDetections', detSub, 'metric-status normal');

        const fLeft = 3 - (stats.fertigations_24h || 0);
        const fClass = fLeft > 0 ? 'normal' : 'warning';
        setTextAndClass('statusFertig', `${fLeft} restante(s) aujourd'hui`, `metric-status ${fClass}`);

        // Alert badge
        const badge = document.getElementById('alertBadge');
        if (stats.alertes_non_lues > 0) {
            badge.textContent = stats.alertes_non_lues;
            badge.style.display = 'inline-block';
        } else {
            badge.style.display = 'none';
        }
    }

    if (status) {
        const sysActive = status.system_active && !status.emergency_stop;
        setStatus('dotSystem', 'statusSystem',
            status.emergency_stop ? 'offline' : (sysActive ? 'online' : 'warning'),
            status.emergency_stop ? 'Urgence' : (sysActive ? 'Actif' : 'Pause')
        );

        const banner = document.getElementById('emergencyBanner');
        if (status.emergency_stop) {
            banner.classList.add('active');
        } else {
            banner.classList.remove('active');
        }
    }

    // Load overview mini-lists
    loadOverviewDetections();
    loadOverviewAlerts();
}

function updateMetric(valId, statusId, value, unit, warnLow, warnHigh, critHigh) {
    const el = document.getElementById(valId);
    if (value != null) {
        el.innerHTML = parseFloat(value).toFixed(1) + `<span class="metric-unit">${unit}</span>`;
        const s = document.getElementById(statusId);
        if (value < warnLow || value > critHigh) {
            s.textContent = 'Critique';
            s.className = 'metric-status critical';
        } else if (value > warnHigh) {
            s.textContent = 'Attention';
            s.className = 'metric-status warning';
        } else {
            s.textContent = 'Normal';
            s.className = 'metric-status normal';
        }
    } else {
        el.innerHTML = `--<span class="metric-unit">${unit}</span>`;
    }
}

function updateReservoir(value) {
    const el = document.getElementById('valReservoir');
    const s = document.getElementById('statusReservoir');
    if (value != null) {
        el.innerHTML = parseFloat(value).toFixed(0) + '<span class="metric-unit">%</span>';
        if (value < 20) { s.textContent = 'Critique — Bas'; s.className = 'metric-status critical'; }
        else if (value < 40) { s.textContent = 'Attention'; s.className = 'metric-status warning'; }
        else { s.textContent = 'Suffisant'; s.className = 'metric-status normal'; }
    } else {
        el.innerHTML = '--<span class="metric-unit">%</span>';
    }
}

function setStatus(dotId, textId, state, text) {
    const dot = document.getElementById(dotId);
    dot.className = 'status-dot ' + state;
    document.getElementById(textId).textContent = text;
}

function setText(id, text) {
    const el = document.getElementById(id);
    if (el) el.textContent = text;
}

function setTextAndClass(id, text, cls) {
    const el = document.getElementById(id);
    if (el) { el.textContent = text; el.className = cls; }
}

// ============================================================
// OVERVIEW MINI-LISTS
// ============================================================

async function loadOverviewDetections() {
    const data = await api('/api/detections?limit=5');
    const container = document.getElementById('overviewDetections');
    if (!data || data.length === 0) {
        container.innerHTML = '<div class="empty-state"><p>Aucune detection enregistree</p></div>';
        return;
    }
    let html = '<table class="data-table"><thead><tr><th>Date</th><th>Type</th><th>Classe</th><th>Confiance</th></tr></thead><tbody>';
    data.forEach(d => {
        html += `<tr><td>${formatDate(d.timestamp)}</td><td>${typeBadge(d.type)}</td><td>${d.classe}</td><td>${confidenceBadge(d.confiance)}</td></tr>`;
    });
    html += '</tbody></table>';
    container.innerHTML = html;
}

async function loadOverviewAlerts() {
    const data = await api('/api/alerts?limit=4&unread=true');
    const container = document.getElementById('overviewAlerts');
    if (!data || data.length === 0) {
        container.innerHTML = '<div class="empty-state"><p>Aucune alerte non lue</p></div>';
        return;
    }
    container.innerHTML = data.map(a => alertItemHTML(a)).join('');
}

// ============================================================
// DETECTIONS PAGE
// ============================================================

async function loadDetections(type) {
    const url = type === 'all' ? '/api/detections?limit=50' : `/api/detections?limit=50&type=${type}`;
    const data = await api(url);
    const tbody = document.getElementById('detectionsTableBody');
    if (!data || data.length === 0) {
        tbody.innerHTML = '<tr><td colspan="5" class="empty-state">Aucune detection</td></tr>';
        return;
    }
    tbody.innerHTML = data.map(d => `
        <tr>
            <td>${formatDate(d.timestamp)}</td>
            <td>${typeBadge(d.type)}</td>
            <td>${d.classe}</td>
            <td>${confidenceBadge(d.confiance)}</td>
            <td>${d.action_declenchee ? '<span class="badge badge-orange">Oui</span>' : '<span class="badge badge-blue">Non</span>'}</td>
        </tr>
    `).join('');
}

// ============================================================
// ALERTS PAGE
// ============================================================

function alertItemHTML(a) {
    const iconMap = { critique: 'X', avertissement: '!', info: 'i' };
    return `
        <div class="alert-item ${a.lue ? '' : 'unread'}">
            <div class="alert-icon ${a.severite}">${iconMap[a.severite] || 'i'}</div>
            <div class="alert-content">
                <div class="alert-title">${a.type.replace(/_/g, ' ')}</div>
                <div class="alert-msg">${a.message}</div>
                <div class="alert-time">${formatDate(a.timestamp)}</div>
            </div>
        </div>
    `;
}

async function loadAlerts() {
    const data = await api('/api/alerts?limit=50');
    const container = document.getElementById('alertsList');
    if (!data || data.length === 0) {
        container.innerHTML = '<div class="empty-state"><p>Aucune alerte</p></div>';
        return;
    }
    container.innerHTML = data.map(a => alertItemHTML(a)).join('');
}

async function markAllRead() {
    await api('/api/alerts/read-all', { method: 'POST' });
    loadAlerts();
    refreshLiveData();
}

// ============================================================
// FERTIGATIONS PAGE
// ============================================================

async function loadFertigations() {
    const data = await api('/api/fertigations?limit=50');
    const tbody = document.getElementById('fertigTableBody');
    if (!data || data.length === 0) {
        tbody.innerHTML = '<tr><td colspan="4" class="empty-state">Aucune fertigation</td></tr>';
        return;
    }
    tbody.innerHTML = data.map(f => `
        <tr>
            <td>${formatDate(f.timestamp)}</td>
            <td>${f.duree_sec}s</td>
            <td>${triggerBadge(f.declencheur)}</td>
            <td>${statusBadge(f.statut)}</td>
        </tr>
    `).join('');
}

// ============================================================
// SENSOR HISTORY PAGE
// ============================================================

async function loadSensorHistory() {
    const data = await api('/api/sensors/history?hours=24');
    const tbody = document.getElementById('sensorsTableBody');
    if (!data || data.length === 0) {
        tbody.innerHTML = '<tr><td colspan="5" class="empty-state">Aucune donnee capteur</td></tr>';
        return;
    }
    // Show last 50 entries (most recent first)
    const entries = data.slice(-50).reverse();
    tbody.innerHTML = entries.map(s => `
        <tr>
            <td style="font-family:var(--font-mono);font-size:0.75rem">${formatDate(s.timestamp)}</td>
            <td>${s.temperature != null ? s.temperature.toFixed(1) + ' \u00B0C' : '--'}</td>
            <td>${s.humidite_air != null ? s.humidite_air.toFixed(1) + ' %' : '--'}</td>
            <td>${s.humidite_sol != null ? s.humidite_sol.toFixed(1) + ' %' : '--'}</td>
            <td>${s.niveau_reservoir != null ? s.niveau_reservoir.toFixed(0) + ' %' : '--'}</td>
        </tr>
    `).join('');
}

// ============================================================
// CONTROLS
// ============================================================

async function manualFertigation() {
    const btn = document.getElementById('btnManualCa');
    btn.disabled = true;
    btn.textContent = 'En cours...';
    const result = await api('/api/fertigation/manual', {
        method: 'POST', body: JSON.stringify({ duree_sec: 60 })
    });
    if (result) {
        const el = document.getElementById('safetyResult');
        el.style.color = result.success ? 'var(--accent-green)' : 'var(--accent-red)';
        el.textContent = result.message;
    }
    btn.disabled = false;
    btn.textContent = 'Injecter Ca';
    refreshLiveData();
}

async function checkSafety() {
    const result = await api('/api/safety/check');
    const el = document.getElementById('safetyResult');
    if (result) {
        el.style.color = result.passed ? 'var(--accent-green)' : 'var(--accent-red)';
        el.textContent = result.passed ? 'Toutes les conditions sont remplies.' : result.reason;
    }
}

async function toggleEmergency(activate) {
    await api('/api/emergency', {
        method: 'POST', body: JSON.stringify({ activate })
    });
    refreshLiveData();
    loadSafetyStatus();
}

async function toggleIrrigation(activate) {
    await api('/api/irrigation', {
        method: 'POST', body: JSON.stringify({ activate })
    });
}

async function loadSafetyStatus() {
    const result = await api('/api/safety/check');
    const status = await api('/api/status');
    const el = document.getElementById('safetyStatus');
    if (result) {
        el.style.color = result.passed ? 'var(--accent-green)' : 'var(--accent-orange)';
        el.textContent = result.passed ? 'Toutes les conditions de securite sont remplies. Injection autorisee.' : result.reason;
    }
    if (status) {
        document.getElementById('btnEmergencyOn').style.display = status.emergency_stop ? 'none' : 'inline-flex';
        document.getElementById('btnEmergencyOff').style.display = status.emergency_stop ? 'inline-flex' : 'none';
    }
}

// ============================================================
// POLLING — refresh every 3 seconds
// ============================================================

refreshLiveData();
setInterval(refreshLiveData, 3000);
